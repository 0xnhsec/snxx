# java-tron / TVM harness — build, drive a precompile, prove or kill a finding

Use when a finding lives in the JVM node (precompiles, TVM opcodes, PBFT/p2p handlers) and
the deliverable is executed evidence rather than a reading of the source. Adapt class names
to the branch you are on; the shape is what matters.

## 1. Toolchain (x86_64)

The root `build.gradle` refuses anything but Java 1.8 on x86_64:

    # JDK 8 without touching the system JDK
    curl -sL https://api.adoptium.net/v3/assets/latest/8/hotspot?architecture=x64\
    &image_type=jdk&os=linux&vendor=eclipse    # pick the package link, then
    curl -sL -o jdk8.tar.gz <link> && tar xzf jdk8.tar.gz
    export JAVA_HOME=$PWD/jdk8u<build>; export PATH=$JAVA_HOME/bin:$PATH
    ./gradlew -v          # boots the wrapper (7.x) and prints JVM 1.8

Module-level test runs use the wrapper; `:framework:test` is the usual target because the
Spring `BaseTest`/`Manager` wiring lives there.

## 2. Running one test class, deterministically

    ./gradlew cleanTest :framework:test \
        --tests "org.tron.common.runtime.vm.SnxxF01EvidenceTest" --console=plain \
        > evidence/logs/run.log 2>&1

- `cleanTest` is required: an unchanged class reports `UP-TO-DATE` and silently skips the run.
- `framework/build/test-results/test/TEST-<class>.xml` is the machine-readable result —
  parse `tests/failures/errors` there, not the console text.
- The framework applies `org.gradle.test-retry` (`maxRetries = 5`). `N tests completed`
  counts *attempts*, so 10 cases plus one retry prints 11. A green build can therefore hide a
  flake: require no retry and compare `tests=` with the number of `@Test` methods.
- Detached worktree: `:framework:generateGitProperties` fails with a jgit
  `RepositoryNotFoundException`; add `-x :framework:generateGitProperties`.

## 3. Test base and fixture wiring

- Extend `org.tron.common.BaseTest` (Spring context, `dbManager`, `chainBaseManager`).
  Subclasses must call `Args.setParam(new String[]{"--output-directory", dbPath(), "--debug"},
  TestConstants.TEST_CONF)` in a static block or the context fails to load.
- `lombok.config` sets `lombok.log.fieldName=logger`, so the generated field is `logger`,
  not `log`.
- The precompile reads state through `RepositoryImpl.createRoot(StoreFactory.getInstance())`.
  Write the fixture into that view as well as `dbManager`'s store
  (`StoreFactory.getInstance().getChainBaseManager().getAccountStore().put(...)`) and assert
  visibility with `repository.getAccount(addr)` before the exploit assertion — test-order
  dependent reads otherwise make the first case in a JVM fail and a later retry pass.
- `VMConfig` is JVM-global. Every `initAllow...(1)` a test sets must be reset in `@Before`
  **and** in a `finally` inside the test that sets it. A suite that only passes because of
  JUnit's method order is not evidence: the next test inherits the leak and the next author
  inherits a false green.

## 4. Driving a precompile directly

    ValidateMultiSign c = new PrecompiledContracts.ValidateMultiSign();
    c.setRepository(RepositoryImpl.createRoot(StoreFactory.getInstance()));
    byte[] input = Hex.decode(AbiUtil.parseParameters(METHOD_SIG, params));
    Pair<Boolean, byte[]> r = c.execute(input);   // assert on r.getValue()

Assert on the returned 32-byte word (`DataWord.ZERO/ONE().getData()`), and keep one positive
control (the honest path returns true) plus one negative control in the same class.

## 5. `bytes[]` calldata layout (when hand-building)

For `f(address,uint256,bytes32,bytes[])`, standard ABI with N elements:

- head is **4** words: address (right-aligned), uint, bytes32, offset `0x80`;
- word 4 = array length N; words 5..4+N = element offsets **based at `N*32`**;
- each element = length word + payload padded to a 32-byte multiple, so a 65- or 66-byte
  element occupies 4 words (`0x80` stride after the first).

Decoders differ by fork: the legacy `extractBytesArray` honours the declared length (a 66-byte
"signature" reaches recovery and still parses as the first 65 bytes), while `extractSigArray`
truncates every element to 65. Getting the offset base or stride wrong produces a false
negative that looks exactly like a patched target.

## 6. ECDSA malleation in a harness

`(r, s, v)` and `(r, n-s, v^1)` recover the same key. `ECDSASignature.toByteArray()` writes the
recovery header as `v-27` (0/1), so a harness that re-parses those bytes and flips 27<->28
literally mints a twin that recovers a *different* address about half the time. Normalise
`raw < 27 ? raw + 27 : raw` first, or build the twin from the `ECDSASignature` object.
Higher-level signature validators commonly accept high-S (they check `1 <= s < n` only), which
is what makes the twin usable — verify that on the branch under test, do not assume it.

Count the encodings before quoting a multiplier. A mirrored signature yields **exactly two**
byte strings per key, so a "same key counted N times" claim needs a second, independent channel
(attacker-declared element length, a decoder that truncates instead of rejecting, several
recovery ids). Name the channel and its gate: when the decoder normalises lengths, the N-times
variant is dead even though the 2x variant still works.

## 7. Activating a fork gate inside a test

    ForkController.instance().init(chainBaseManager);
    byte[] stats = new byte[27]; Arrays.fill(stats, (byte) 1);
    chainBaseManager.getDynamicPropertiesStore().statsByVersion(VERSION_x.getValue(), stats);
    chainBaseManager.getDynamicPropertiesStore()
        .saveLatestBlockHeaderTimestamp(hardForkTime + 1);   // hardForkTime = ceil(v/interval)*interval

Deactivate by writing zeroed stats and timestamp `0`. Always assert both directions: gate off
-> bug reproduces, gate on -> exception or no-impact path. Without the gate-off case you cannot
show the branch is real; without the gate-on case you cannot show it is dead.

A "mainnet profile" case must **re-execute the decision point**, not compose flags. Call the
guard itself (`MUtil.checkCPUTime()`, the handler's `allowPBFT()` early return) and assert the
observed behaviour. `!forkPass && featureOn` is a derivation that keeps passing after the real
test is deleted, and it lets a report print "DEAD" for a case it never ran.

## 8. Deployed activation state

Code-level reachability is not network reachability. A read-only
`GET https://api.trongrid.io/wallet/getchainparameters` lists every proposal key; **keys with
no `value` field are 0**, so an absent value means the feature is not active on that chain.
Snapshot the JSON into the evidence dir with a UTC timestamp — it dates the reachability claim.

A missing `value` is not a missing key, and the difference decides the mechanism. The store
constructor seeds defaults from config (`try { getX(); } catch (IllegalArgumentException e) {
this.saveX(CommonParameter.getInstance().getX()); }`, default in `reference.conf`), so on every
node that has started the key is present with its config value: a disabled flag returns quietly
and never reaches `orElseThrow`. Grep the constructor for the key before you write "the property
is absent, so it throws". Corroborating check that needs no store access: a getter called
unguarded by an RPC response builder (the chain-parameter endpoint) cannot be missing on a node
that answered that RPC, or the call would have errored — the successful response is itself
evidence the key exists. The `orElseThrow` path is real code, but it fires only against a store
assembled without running the constructor, which is a test fixture, not a network state.

## 9. Evidence shape

- one runnable script whose exit code is the verdict (parse the XML, exit non-zero on any
  failure or unexpected test count);
- the suite source copied next to the log, plus `sha256sum` of every artefact. Build the
  manifest **outside** the tree with the manifest excluded (`find . -type f ! -name 'SHA256SUMS*'
  ...`): redirecting `sha256sum` into a file matched by its own glob hashes the empty file the
  shell just truncated (`e3b0c442…` is SHA256 of empty), which later fails `sha256sum -c` and
  reads as tampering. Verify the finished manifest with
  `grep -v '^#' SHA256SUMS | sha256sum -c`;
- the vendor/triage claim encoded as its own test (for example "fork active aborts the path"),
  so a retraction is backed by an executed assertion rather than prose;
- write the retraction into the same evidence file, at the top, instead of leaving the old
  "confirmed" verdict in place;
- flip the verdict string inside the runner script in the same pass — a doc that says RETRACTED
  while the script still prints CONFIRMED is a contradiction a reviewer finds first.
