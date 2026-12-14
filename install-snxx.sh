#!/usr/bin/env bash
# snxx installer — user-level, script-only. No package manager, no sudo.
#
#   ./install-snxx.sh                 install from this checkout
#   ./install-snxx.sh --migrate       copy state from an existing ~/.hermes
#   ./install-snxx.sh --uninstall     remove launchers + shell integration
#
# What it does:
#   1. ensures uv + CPython 3.14 (uv can fetch both)
#   2. creates .venv and syncs the locked dependency set (uv sync --frozen --extra all)
#   3. publishes `snxx`, `snxx-agent`, `snxx-acp` into ~/.local/bin
#   4. writes an idempotent PATH block + completions into bash / fish / zsh
#   5. seeds ~/.snxx (or $SNXX_HOME) with .env symlink (keys stay local-only, outside the checkout) + directory skeleton
#   6. optionally builds the TUI bundle when node is available
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SNXX_HOME="${SNXX_HOME:-$HOME/.snxx}"
BIN_DIR="${SNXX_BIN_DIR:-$HOME/.local/bin}"
MARK_BEGIN="# >>> snxx shell integration >>>"
MARK_END="# <<< snxx shell integration <<<"
SKIP_RC=0
SKIP_TUI=0
MIGRATE=0
UNINSTALL=0
PURGE_HOME=0
ASSUME_YES=0
DEV=0
PYTHON_BIN=""

say()  { printf '\033[1;36m▸\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m✓\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

usage() { sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0; }

while [ $# -gt 0 ]; do
    case "$1" in
        --home) SNXX_HOME="$2"; shift 2 ;;
        --bin-dir) BIN_DIR="$2"; shift 2 ;;
        --python) PYTHON_BIN="$2"; shift 2 ;;
        --no-rc) SKIP_RC=1; shift ;;
        --no-tui) SKIP_TUI=1; shift ;;
        --migrate) MIGRATE=1; shift ;;
        --dev) DEV=1; shift ;;
        --uninstall) UNINSTALL=1; shift ;;
        --purge-home) PURGE_HOME=1; shift ;;
        -y|--yes) ASSUME_YES=1; shift ;;
        -h|--help) usage ;;
        *) die "unknown flag: $1 (try --help)" ;;
    esac
done

have() { command -v "$1" >/dev/null 2>&1; }

# ── shell rc helpers ────────────────────────────────────────────────────────
rc_paths() {
    # Print existing rc files we should wire, one per line.
    [ -f "$HOME/.bashrc" ] && printf '%s\n' "$HOME/.bashrc"
    if [ -f "$HOME/.config/fish/config.fish" ] || [ -d "$HOME/.config/fish" ]; then
        printf '%s\n' "$HOME/.config/fish/config.fish"
    fi
    [ -f "$HOME/.zshrc" ] && printf '%s\n' "$HOME/.zshrc"
    return 0
}

write_block() {  # write_block <rc file> <shell>
    local rc="$1" shell="$2"
    mkdir -p "$(dirname "$rc")"
    touch "$rc"
    # strip any previous block (idempotent re-install)
    if grep -qF "$MARK_BEGIN" "$rc" 2>/dev/null; then
        tmp="$(mktemp)"
        awk -v b="$MARK_BEGIN" -v e="$MARK_END" '
            $0 == b {skip = 1; next}
            $0 == e {skip = 0; next}
            !skip {print}
        ' "$rc" > "$tmp" && mv "$tmp" "$rc"
    fi
    {
        printf '\n%s\n' "$MARK_BEGIN"
        if [ "$shell" = fish ]; then
            printf 'fish_add_path "%s"\n' "$BIN_DIR"
            if [ "$SNXX_HOME" != "$HOME/.snxx" ]; then
                printf 'set -gx SNXX_HOME "%s"\n' "$SNXX_HOME"
            fi
            printf '# completions: %s\n' "$HOME/.config/fish/completions/snxx.fish"
        else
            printf '# snxx: agent command + completions\n'
            printf 'case ":$PATH:" in *":%s:"*) ;; *) export PATH="%s:$PATH" ;; esac\n' "$BIN_DIR" "$BIN_DIR"
            if [ "$SNXX_HOME" != "$HOME/.snxx" ]; then
                printf 'export SNXX_HOME="%s"\n' "$SNXX_HOME"
            fi
            if [ "$shell" = bash ]; then
                printf '[ -f "%s/completions/snxx.bash" ] && . "%s/completions/snxx.bash"\n' "$SNXX_HOME" "$SNXX_HOME"
            else
                printf 'fpath=("%s/completions" $fpath)\n' "$SNXX_HOME"
                printf 'autoload -Uz compinit && compinit -C\n'
            fi
        fi
        printf '%s\n' "$MARK_END"
    } >> "$rc"
    ok "shell integration: $rc"
}

remove_blocks() {
    local rc
    while IFS= read -r rc; do
        [ -f "$rc" ] || continue
        grep -qF "$MARK_BEGIN" "$rc" || continue
        local tmp
        tmp="$(mktemp)"
        awk -v b="$MARK_BEGIN" -v e="$MARK_END" '
            $0 == b {skip = 1; next}
            $0 == e {skip = 0; next}
            !skip {print}
        ' "$rc" > "$tmp" && mv "$tmp" "$rc"
        ok "removed shell integration from $rc"
    done < <(rc_paths)
}

# ── uninstall ───────────────────────────────────────────────────────────────
if [ "$UNINSTALL" = 1 ]; then
    say "uninstalling snxx launchers"
    for cmd in snxx snxx-agent snxx-acp; do
        if [ -e "$BIN_DIR/$cmd" ] || [ -L "$BIN_DIR/$cmd" ]; then
            rm -f "$BIN_DIR/$cmd" && ok "removed $BIN_DIR/$cmd"
        fi
    done
    rm -f "$HOME/.config/fish/completions/snxx.fish"
    if [ "$SKIP_RC" = 0 ]; then remove_blocks; fi
    if [ "$PURGE_HOME" = 1 ]; then
        if [ -d "$SNXX_HOME" ]; then rm -rf "$SNXX_HOME" && ok "removed $SNXX_HOME"; fi
    else
        say "kept $SNXX_HOME (use --purge-home to delete state)"
    fi
    exit 0
fi

# ── prerequisites ───────────────────────────────────────────────────────────
[ -f "$REPO_ROOT/pyproject.toml" ] || die "run this from the snxx checkout (no pyproject.toml in $REPO_ROOT)"

if ! have uv; then
    if have curl; then
        die "uv not found. Install it first:
    curl -LsSf https://astral.sh/uv/install.sh | sh
  then re-run ./install-snxx.sh"
    fi
    die "uv not found and curl unavailable; install uv manually and re-run"
fi

if [ -n "$PYTHON_BIN" ]; then
    PY="$PYTHON_BIN"
elif PY="$(uv python find 3.14 2>/dev/null)"; then
    :
elif have python3.14; then
    PY="$(command -v python3.14)"
else
    say "fetching CPython 3.14 with uv"
    uv python install 3.14 >/dev/null || die "failed to install Python 3.14"
    PY="$(uv python find 3.14)"
fi
ok "python: $PY"

# ── dependency environment ──────────────────────────────────────────────────
say "syncing locked dependencies into $REPO_ROOT/.venv"
SYNC_ARGS=(sync --frozen --extra all --python "$PY")
if [ "$DEV" = 1 ]; then SYNC_ARGS+=(--group dev --group test); fi
uv "${SYNC_ARGS[@]}" || die "uv sync failed"
ok "venv ready: $REPO_ROOT/.venv"

SNXX_BIN="$REPO_ROOT/.venv/bin/snxx"
[ -x "$SNXX_BIN" ] || die "snxx entry point missing after sync"

# ── launchers ───────────────────────────────────────────────────────────────
say "publishing launchers to $BIN_DIR"
mkdir -p "$BIN_DIR"
for cmd in snxx snxx-agent snxx-acp; do
    src="$REPO_ROOT/.venv/bin/$cmd"
    [ -x "$src" ] || continue
    ln -sfn "$src" "$BIN_DIR/$cmd"
    ok "$BIN_DIR/$cmd -> $src"
done

# ── home skeleton ───────────────────────────────────────────────────────────
say "seeding state home: $SNXX_HOME"
mkdir -p "$SNXX_HOME"/{logs,skills,sessions,cache}
# Local-only secrets: ~/.snxx/.env is a symlink to a file at OS/user level,
# never inside the checkout, so keys cannot travel with a repo copy or push.
LOCAL_ENV_TARGET="${SNXX_LOCAL_ENV:-$HOME/.local/share/snxx/local.env}"
case "$LOCAL_ENV_TARGET" in
    "$REPO_ROOT"/*) die "SNXX_LOCAL_ENV must live outside the checkout: $LOCAL_ENV_TARGET" ;;
esac
if [ -L "$SNXX_HOME/.env" ]; then
    ok "$SNXX_HOME/.env already symlinked to local-only secrets"
elif [ -e "$SNXX_HOME/.env" ]; then
    warn "$SNXX_HOME/.env is a regular file; move it to $LOCAL_ENV_TARGET and replace it with a symlink to keep keys out of repo copies"
else
    mkdir -p "$(dirname "$LOCAL_ENV_TARGET")"
    if [ ! -e "$LOCAL_ENV_TARGET" ] && [ -f "$REPO_ROOT/.env.example" ]; then
        cp "$REPO_ROOT/.env.example" "$LOCAL_ENV_TARGET"
    fi
    [ -e "$LOCAL_ENV_TARGET" ] || touch "$LOCAL_ENV_TARGET"
    chmod 600 "$LOCAL_ENV_TARGET"
    ln -s "$LOCAL_ENV_TARGET" "$SNXX_HOME/.env"
    ok "linked $SNXX_HOME/.env -> $LOCAL_ENV_TARGET (0600, outside checkout; add your API keys there)"
fi
if [ ! -f "$SNXX_HOME/config.yaml" ] && [ -f "$REPO_ROOT/cli-config.yaml.example" ]; then
    cp "$REPO_ROOT/cli-config.yaml.example" "$SNXX_HOME/config.yaml"
    ok "created $SNXX_HOME/config.yaml"
fi

if [ "$MIGRATE" = 1 ]; then
    SRC_HOME="${SNXX_MIGRATE_FROM:-$HOME/.hermes}"
    if [ -d "$SRC_HOME" ]; then
        say "migrating state from $SRC_HOME"
        for item in .env config.yaml auth.json state.db memory skills cron kanban; do
            [ -e "$SRC_HOME/$item" ] || continue
            if [ -e "$SNXX_HOME/$item" ]; then
                warn "skip $item (already present)"
                continue
            fi
            cp -R "$SRC_HOME/$item" "$SNXX_HOME/" && ok "imported $item"
        done
    else
        warn "no $SRC_HOME to migrate from"
    fi
fi

# ── completions ─────────────────────────────────────────────────────────────
say "generating shell completions"
mkdir -p "$SNXX_HOME/completions"
"$SNXX_BIN" completion bash > "$SNXX_HOME/completions/snxx.bash" 2>/dev/null && ok "bash completion"
if [ -d "$HOME/.config/fish" ] || have fish; then
    mkdir -p "$HOME/.config/fish/completions"
    "$SNXX_BIN" completion fish > "$HOME/.config/fish/completions/snxx.fish" 2>/dev/null && ok "fish completion"
fi
"$SNXX_BIN" completion zsh > "$SNXX_HOME/completions/_snxx" 2>/dev/null && ok "zsh completion"

# ── shell rc wiring ─────────────────────────────────────────────────────────
if [ "$SKIP_RC" = 0 ]; then
    while IFS= read -r rc; do
        case "$rc" in
            *fish*) write_block "$rc" fish ;;
            *zshrc) write_block "$rc" zsh ;;
            *) write_block "$rc" bash ;;
        esac
    done < <(rc_paths)
else
    warn "skipped shell rc edits (--no-rc); add $BIN_DIR to PATH yourself"
fi

# ── optional TUI build ──────────────────────────────────────────────────────
if [ "$SKIP_TUI" = 0 ] && have node; then
    NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
    if [ "${NODE_MAJOR:-0}" -ge 22 ]; then
        say "building the TUI bundle (npm install + esbuild)"
        if (cd "$REPO_ROOT" && npm install --workspace ui-tui --no-audit --no-fund >/dev/null 2>&1 &&
                node "$REPO_ROOT/scripts/build/tui.mjs" >/dev/null 2>&1); then
            ok "TUI bundle: $REPO_ROOT/ui-tui/dist/entry.js"
        else
            warn "TUI build failed — \`snxx --tui\` will retry at launch (or run: npm install --workspace ui-tui && node scripts/build/tui.mjs)"
        fi
    else
        warn "node >= 22 required for the TUI (found $(node --version)); skipping"
    fi
elif [ "$SKIP_TUI" = 0 ]; then
    warn "node not found — skipping TUI build (\`snxx --cli\` works now, \`snxx --tui\` needs node)"
fi

# ── verify ──────────────────────────────────────────────────────────────────
say "verifying"
VERSION="$(SNXX_HOME="$SNXX_HOME" "$SNXX_BIN" --version 2>&1 | head -1)" || true
ok "installed: $VERSION"

cat <<EOF

  snxx is installed.

    command     $BIN_DIR/snxx
    state home  $SNXX_HOME
    checkout    $REPO_ROOT

  Next:
    exec \$SHELL          # or open a new terminal to load PATH + completions
    snxx setup           # provider + API keys
    snxx                 # chat (TUI if node is available, else CLI)
    snxx --tui           # force the TUI
    snxx --cli           # force the classic CLI
    snxx --help          # everything else

EOF
