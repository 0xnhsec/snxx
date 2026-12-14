#!/usr/bin/env bash
# link-local-env.sh — keep real API keys out of the checkout.
#
# SNXX reads secrets from $SNXX_HOME/.env (default ~/.snxx/.env). This script
# turns that path into a symlink to a local-only file that lives at OS/user
# level (default ~/.local/share/snxx/local.env), never inside this repo:
# copying, committing, or pushing the checkout can never carry the keys with
# it. The target file is created 0600; a pre-existing regular .env is never
# clobbered (see --replace-regular).
#
# Usage:
#   scripts/link-local-env.sh                    # link ~/.snxx/.env -> local target
#   scripts/link-local-env.sh --replace-regular  # move a regular .env aside first
#   SNXX_LOCAL_ENV=/path/to.env scripts/link-local-env.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SNXX_HOME_DIR="${SNXX_HOME:-$HOME/.snxx}"
TARGET="${SNXX_LOCAL_ENV:-$HOME/.local/share/snxx/local.env}"
LINK="$SNXX_HOME_DIR/.env"
REPLACE_REGULAR=0

case "${1:-}" in
  --replace-regular) REPLACE_REGULAR=1 ;;
  "") ;;
  *) echo "usage: $0 [--replace-regular]" >&2; exit 2 ;;
esac

# The whole point is that the target can never live inside the checkout.
case "$TARGET" in
  "$REPO_ROOT"/*)
    echo "refusing: target '$TARGET' is inside the repo checkout" >&2
    echo "pick a local-only path outside $REPO_ROOT (SNXX_LOCAL_ENV=...)" >&2
    exit 1
    ;;
esac

mkdir -p "$(dirname "$TARGET")" "$SNXX_HOME_DIR"
if [ ! -e "$TARGET" ]; then
  (umask 077 && touch "$TARGET")
fi
chmod 600 "$TARGET"

if [ -L "$LINK" ]; then
  ln -sfn "$TARGET" "$LINK"
elif [ -e "$LINK" ]; then
  if [ "$REPLACE_REGULAR" -ne 1 ]; then
    echo "refusing to replace regular file: $LINK" >&2
    echo "it probably holds your real keys. Move them out first, e.g.:" >&2
    echo "  mv \"$LINK\" \"$TARGET\" && $0" >&2
    echo "or rerun with --replace-regular to back it up next to itself." >&2
    exit 1
  fi
  BACKUP="$LINK.pre-symlink.bak"
  [ ! -e "$BACKUP" ] || BACKUP="$LINK.pre-symlink.$(date +%s).bak"
  mv "$LINK" "$BACKUP"
  echo "moved existing .env aside: $BACKUP"
  ln -s "$TARGET" "$LINK"
else
  ln -s "$TARGET" "$LINK"
fi

# Portable resolve-check (readlink -f is GNU-only).
RESOLVED="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$LINK")"
WANTED="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$TARGET")"
if [ "$RESOLVED" != "$WANTED" ]; then
  echo "verification failed: $LINK resolves to $RESOLVED, expected $WANTED" >&2
  exit 1
fi

echo "ok: $LINK -> $TARGET (0600, outside checkout)"
echo "put real API keys in $TARGET — never in files inside $REPO_ROOT"
