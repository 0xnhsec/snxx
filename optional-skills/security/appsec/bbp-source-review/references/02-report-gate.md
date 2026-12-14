# Report Gate

A finding moves through one status only. Do not use "probably" as a status.

| Status | Required evidence | Submission |
|---|---|---|
| `hypothesis` | source shape, possible sink | no |
| `proven` | source + version/reachability + negative control | ready |
| `dormant` | defect exists, required state absent on target | no |
| `retracted` | vendor fix/negative control disproves it | no |
| `duplicate` | prior report/advisory/CVE found | no |
| `submitted` | accepted into the program flow | yes |

## Gate

- [ ] Authorization/scope recorded.
- [ ] Repository, pinned commit, and release tag/UUID recorded.
- [ ] File content and SHA-256 at the pinned commit.
- [ ] Blame/log history captured.
- [ ] Release content checked with `git show <tag>:<path>`.
- [ ] Fix/duplicate/prior-art checked.
- [ ] Negative control executed or explicitly `N/A` with reason.
- [ ] Input control/privilege stated.
- [ ] Local, source, and live evidence separated.
- [ ] Untested scripts are labelled `UNTESTED`, not `FAILED`.
- [ ] Report contains limitations and no unverified impact inflation.
- [ ] `report_lint.py` exits zero (no filler, hedged status, emoji, or finding without evidence).

## Severity discipline

Severity is assigned from demonstrated impact, not from the class name. Required:

- boundary crossed (auth, tenant, process, network, data);
- precondition that unlocks it;
- smallest proof;
- blast radius and required privilege;
- fix/duplicate status.

A critical label with no boundary and no proof is a lead, not a finding.

## Report language

Use:

- "present in tag X, content hash Y";
- "fix commit Z changes A to B";
- "local harness: observed; external host: not tested".

Avoid:

- "latest is vulnerable" without a tag/commit;
- "main is affected" as a release claim;
- "RCE" without execution/impact proof;
- "blocked by EDR" as a substitute for a failed exploit test.

## Handoff

If the report is not ready, write the next experiment as one intent with one expected
observation. Do not send a "maybe" report to the program to preserve a placeholder.
