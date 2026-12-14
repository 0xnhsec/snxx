# Evidence-package integrity (proof that survives an adversarial reviewer)

Use when the deliverable is a finding/retraction backed by executed tests, hashes and an audit
trail — especially when a second reviewer (another agent or a human with no shell access) will
re-derive every claim.

## 1. Executed is not the same as re-executed

- Build systems cache test results. Gradle replays them as `:module:test FROM-CACHE` and the
  JUnit XML is the **old** file — a parser reading the XML reports "all pass" with zero tests
  run. Force real execution:

      ./gradlew cleanTest :module:test --no-build-cache --tests "pkg.Class"

- Validate a run by the log, not the verdict line: the task must not carry `UP-TO-DATE` or
  `FROM-CACHE`, and the number of `PASSED` lines must equal the number of test methods. Zero
  PASSED lines means nothing executed.
- Record the rule in the runner so the next person cannot repeat the mistake: "a valid run
  prints N PASSED lines; `FROM-CACHE` is not evidence".

## 2. Archived artefacts must belong to the run they claim

- Copy test reports into the evidence dir **inside the runner**, every run, with the run id in
  the log line (`== junit: refreshed *_latest.xml from run <id>`). Hand-copying once and then
  re-running produces a manifest that is internally consistent and factually stale — the worst
  kind of wrong.
- If a stale copy is discovered, delete it rather than silently overwriting; two files claiming
  to be the current snapshot is a reviewer trap.

## 3. Hash manifest hygiene

- A manifest cannot contain its own hash: the shell truncates the file before `sha256sum` reads
  it, leaving `e3b0c442…b855` (SHA256 of the empty string) — the classic self-reference tell.
  Exclude the manifest file itself and say so in a comment line.
- Exclude volatile artefacts (per-run logs, `*_latest` copies that change every run) or state
  explicitly that they are excluded; otherwise every run invalidates the manifest.
- Verify the way a reader will:

      grep -v '^#' logs/SHA256SUMS.txt | sha256sum -c --quiet   # 0 = all match

- Label **whole-file hash** vs excerpt. `git show <commit>:<path> | sha256sum` hashes the file;
  `git show <commit>:<path> | sed -n 'A,Bp' | sha256sum` hashes the snippet and will differ by
  design. Saying "hash of the exact artefact, then the content" invites the reviewer to recompute
  the snippet and find a mismatch.

## 4. Non-deterministic artefacts

- Signatures with a random nonce (no RFC 6979), timestamps, durations and paths make dumps and
  JUnit XML differ between identical runs. Say so in the package, and put stability on the
  assertions (`pass/fail`, counts) rather than on byte-identical artefacts.
- Corollary: a file whose hash is unchanged across runs while its sibling changed is a signal to
  check whether it was actually regenerated.

## 5. Provenance of the claim, not just of the file

- Cross-artefact consistency is not independent verification when both artefacts come from the
  same source (e.g. a cached XML replayed through a parser). Hash-verify the files, then verify
  the command that produced them actually ran.
- Cite authoritative sources verbatim (vendor triage text, fix commit, config default) in the
  record, with a precedence rule: if the record disagrees with the quote, the quote wins.

## 6. Hand-off to a reviewer without shell access

- Paste the content inline; a path alone is unverifiable to them. For each block give: hash,
  path, the paste, and one line "what this proves".
- Give the exact command that re-derives each hash so the check is mechanical, not trusting.
- When the reviewer raises a defect, fix it in the artefact and re-emit the affected hashes in
  the same turn; never answer a hash mismatch with a narrative.
