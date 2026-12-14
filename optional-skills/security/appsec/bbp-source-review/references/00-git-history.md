# Git History Evidence

All commands are read-only. Run against the checkout, not a copy of a chat excerpt.

## 1. Pin the object

```bash
git -C "$REPO" rev-parse HEAD
git -C "$REPO" rev-parse --verify "<tag-or-sha>^{commit}"
git -C "$REPO" describe --tags --always --dirty
git -C "$REPO" branch --show-current
git -C "$REPO" status --porcelain
git -C "$REPO" remote get-url origin
```

Record the full 40-character commit, the requested ref, `describe`, and dirty state.
Redact userinfo from HTTPS remotes.

## 2. Prove the line

```bash
git -C "$REPO" show "<commit>:<path>" | nl -ba | sed -n '<line-8>,<line+8>p'
git -C "$REPO" rev-parse "<commit>:<path>"
git -C "$REPO" show "<commit>:<path>" | sha256sum
git -C "$REPO" blame -L "<line>,<line>" -- "<path>"
```

`rev-parse <commit>:<path>` is the blob object id; the SHA-256 is the bytes actually
shown. Keep both. A line number without the pinned commit is not reproducible.

## 3. Walk the path

```bash
git -C "$REPO" log --follow --format='%H %aI %an %s' -- "<path>"
git -C "$REPO" log --follow -p -- "<path>"
git -C "$REPO" log -S'<identifier>' --all -- "<path>"
```

`--follow` survives renames. `-S` finds additions/removals of the identifier. Use both
when a finding depends on a helper, a constant, or an auth check that moved.

## 4. Inspect a release

```bash
git -C "$REPO" tag --contains "<commit>" --sort=version:refname
git -C "$REPO" show "<tag>:<path>" | sha256sum
git -C "$REPO" diff "<tag>^" "<tag>" -- "<path>"
git -C "$REPO" describe --contains "<commit>"
```

`tag --contains` is ancestry; `show <tag>:<path>` is content. A report needs both.

## 5. Fix, revert, and cherry-pick

```bash
git -C "$REPO" show --stat "<fix-commit>"
git -C "$REPO" diff "<fix-commit>^" "<fix-commit>" -- "<path>"
git -C "$REPO" log --all --grep='<CVE-or-issue>' --oneline
git -C "$REPO" branch -a --contains "<fix-commit>"
```

A commit named "fix" can introduce a guard for one path while leaving a sibling path
open. Read the diff, not the subject. Check whether a later revert or cherry-pick
changed the release content.

## 6. Submodules and generated code

```bash
git -C "$REPO" ls-tree <commit> <submodule-path>
git -C "$REPO" submodule status --recursive
git -C "$SUBMODULE" rev-parse HEAD
```

Use the submodule commit, not the parent commit, for the vulnerable bytes. Generated
files need the generator command and the source template/version; do not treat a
generated file as hand-written source.

## 7. Evidence ledger

`git_evidence.py` captures this matrix in JSON:

- `repo.commit`, `repo.describe`, `repo.dirty`;
- `file.path`, `file.blob`, `file.sha256`, `file.excerpt`;
- `blame` raw command/output/hash;
- `history` raw command/output/hash;
- `tags_containing`;
- `explicit_tags[tag].file_sha256`;
- `fix.diff` and before/after hashes.

Attach the JSON to the finding. Never paste only a trimmed quote into the report.
