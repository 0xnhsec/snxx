# Version, Release, and Duplicate Evidence

## 1. Three different questions

| Question | Evidence |
|---|---|
| Is the code present at the audited commit? | `git show <commit>:<path>`, blob hash |
| Did a release ship it? | `git show <tag>:<path>`, tag content hash |
| Is the target running that release? | build/deploy record, version endpoint, package digest, operator confirmation |

Never collapse these into "it is on GitHub". The report must say which one it proved.

## 2. Release checklist

- [ ] Release tag and annotated/lightweight type.
- [ ] Tag commit and `describe --tags`.
- [ ] Vulnerable file content at the tag.
- [ ] Fix commit first contained in a later tag.
- [ ] Pre-fix and post-fix content hashes.
- [ ] Deployment mapping: image/package digest, build metadata, or operator statement.
- [ ] If no release contains the bug, say `not released`; it is not a production finding.

## 3. Duplicate and prior art

Before submission:

- search Git log for the CVE, issue, advisory, function, and fix keywords;
- search the program's disclosed reports and the vendor's advisories;
- check whether the finding is a sibling path of an already-fixed issue;
- check whether the patch left a second call site or variant;
- record a negative result as `duplicate`/`retracted`, not as a new finding.

The ESP32 and similar hardware cases often fail because the "new" bug is a variant of a
previously disclosed CVE or a patch that already covers the tested configuration. The
Git log and patch diff are the first duplicate filter, not the last.

## 4. Configuration and reachability

A source line is not a vulnerability until the target state reaches it. Record:

- build flags/Kconfig, runtime feature flags, and defaults;
- whether the value is written by genesis, constructor, migration, or operator;
- whether the input is attacker-controlled, authenticated, or privileged;
- whether a release/deployment has that state.

Use `git grep`/`git log -S` to find every writer, then prove the relevant writer exists in
the release. A path that is compiled out is `dormant`, not `proven`.

## 5. Report mapping

Use these fields consistently:

```text
Audited commit:
Release/tag:
Deployed build (if known):
File:
Line/function:
Introduced in:
Present in releases:
Fixed in:
Fix commit:
Duplicate/prior art:
Negative control:
```

If a field is unknown, write `unknown` and say why. Do not invent a version range.
