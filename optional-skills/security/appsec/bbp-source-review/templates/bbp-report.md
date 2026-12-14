# [PROGRAM] — [Vulnerability class] in `[repo/path]`

**Status:** hypothesis / proven / dormant / duplicate / retracted  
**Reporter:**  
**Date:**  
**Program / asset:**  
**Authorization / RoE:**  
**Audited commit:**  
**Release / tag:**  
**Deployed build (if known):**  

## Summary

What is wrong, where, and under which version/state? One paragraph.

## Affected versions

| Version/tag | Present? | Evidence |
|---|---|---|
| `<tag>` | yes/no | `git show <tag>:<path>` → `sha256:...` |

Introduced in:  
Fixed in:  
Deployed build evidence:  

## Source location

```text
File:     <repo-relative path>
Line:     <line>
Function: <function>
Commit:   <full sha>
Blob:     <git blob sha>
SHA-256:  <content hash>
```

```c
// exact excerpt at the pinned commit
```

## Git history

```bash
git -C "$REPO" blame -L "<line>,<line>" -- "<path>"
git -C "$REPO" log --follow --format='%H %aI %s' -- "<path>"
git -C "$REPO" show "<tag>:<path>" | sha256sum
git -C "$REPO" diff "<fix>^" "<fix>" -- "<path>"
```

| Question | Result | Evidence |
|---|---|---|
| Introduced in | | |
| Present in release | | |
| Fix commit | | |
| Duplicate/advisory | | |
| Negative control | | |

## Root cause

Data flow from the attacker-controlled input to the affected sink. Name every
precondition (configuration, privilege, build flag, state writer).

## Reproduction

Commands, fixture, or harness. State whether this is local/source-level or on-target.
If a PowerShell/MSVC script was not runnable on the evidence host, write `UNTESTED` and
name the required host.

## Impact

Boundary crossed, affected accounts/data, and minimum proof. Do not claim RCE or remote
impact without demonstrating it.

## Detection

Telemetry or log event a defender can use. Mark `N/A` if not applicable.

## Fix / remediation

Point to the fix commit or suggested change. Do not fabricate a vendor fix.

## Negative control

Command and observed result that rules out the alternative explanation.

## Limitations

- read vs executed:
- local vs release vs live:
- untested harnesses:
- evidence expiry/commit scope:

## Evidence index

| ID | Kind | Path/commit | SHA-256 |
|---|---|---|---|
| E1 | git JSON | | |
| E2 | command log | | |
| E3 | traffic | | |
