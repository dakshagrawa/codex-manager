#!/usr/bin/env bash
# Bootstrap the reviewed manager release, not an account login.
set -euo pipefail
umask 077
REPO='https://github.com/dakshagrawa/codex-manager.git'
VERSION='v0.3.0'
COMMIT='a4db17ae032ae619b42535ac48bb8e8e8993e742'
CHECKSUM='135e5ab9db2f5136748f6b6e444f1fac01e0cfbd91a7b2c214af4ca9ec8ecae5'
for cmd in git python3 sha256sum; do
    command -v "$cmd" >/dev/null || { printf 'Required command missing: %s\n' "$cmd" >&2; exit 1; }
done
if ! command -v codex >/dev/null; then
    printf 'Install the official Codex CLI first.\n' >&2; exit 1
fi
# A pipe must not consume the installer's input. Require a real terminal.
if ! ( : </dev/tty ) 2>/dev/null; then
    printf 'Run this installer from an interactive terminal.\n' >&2; exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
printf 'Fetching pinned release %s from your private repository.\n' "$VERSION"
git -c core.hooksPath=/dev/null -c protocol.ext.allow=never -c protocol.file.allow=never clone --quiet --bare --depth 1 --branch "$VERSION" "$REPO" "$tmp/repo" || {
    printf 'Check your GitHub access. If using gh, run gh auth setup-git first.\n' >&2; exit 1;
}
actual=$(git --git-dir="$tmp/repo" rev-parse "refs/tags/$VERSION^{commit}")
[[ "$actual" == "$COMMIT" ]] || { printf 'Release commit does not match the pinned commit.\n' >&2; exit 1; }
git --git-dir="$tmp/repo" show "refs/tags/$VERSION:install-codex-manager.py" > "$tmp/install-codex-manager.py"
printf '%s  %s\n' "$CHECKSUM" "$tmp/install-codex-manager.py" | sha256sum -c -
printf 'The native installer will ask for permission. Your existing Codex profiles remain in place.\n'
python3 "$tmp/install-codex-manager.py" --install </dev/tty
