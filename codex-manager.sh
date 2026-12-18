#!/usr/bin/env bash
set -u
umask 077

# Manual profile manager. Use only accounts you are authorized to use.
# Does not rotate accounts in response to usage limits.
primary="$HOME/.codex"
secondary="$HOME/.codex-secondary"

if ! command -v codex >/dev/null 2>&1; then
  printf 'Codex CLI was not found in PATH. Install Codex first.\n' >&2
  exit 1
fi

confirm() {
  local answer
  read -r -p "$1 [y/N] " answer || return 1
  [[ "$answer" == y || "$answer" == Y || "$answer" == yes || "$answer" == YES ]]
}

run_codex() {
  local profile="$1"; shift
  if [[ "$profile" == secondary ]]; then
    # Force independent file-backed authentication, not the shared keyring.
    env -u OPENAI_API_KEY -u CODEX_API_KEY -u CODEX_ACCESS_TOKEN \
      CODEX_HOME="$secondary" codex -c 'cli_auth_credentials_store="file"' "$@"
  else
    # Preserve the primary profile's existing configuration and auth storage.
    env -u OPENAI_API_KEY -u CODEX_API_KEY -u CODEX_ACCESS_TOKEN \
      CODEX_HOME="$primary" codex "$@"
  fi
}

choose_profile() {
  local option
  printf '\n1) Primary   (%s)\n2) Secondary (%s)\n0) Back\n' "$primary" "$secondary"
  read -r -p 'Account: ' option || return 1
  case "$option" in
    1) profile=primary; profile_dir="$primary" ;;
    2) profile=secondary; profile_dir="$secondary" ;;
    *) return 1 ;;
  esac
}

prepare_profile() {
  if [[ ! -d "$profile_dir" ]]; then
    confirm "Create private directory $profile_dir?" || return 1
    mkdir -m 700 -p -- "$profile_dir" || return 1
  fi
  if [[ "$profile" == secondary && -L "$profile_dir" ]]; then
    printf 'Secondary directory is a symlink; refusing to use it.\n' >&2
    return 1
  fi
  if [[ "$profile" == secondary && "$primary" -ef "$secondary" ]]; then
    printf 'Both profiles refer to the same directory; refusing.\n' >&2
    return 1
  fi
  return 0
}

while true; do
  printf '\n========== CODEX ACCOUNT MANAGER ==========\n'
  printf 'Project: %s\n\n' "$PWD"
  printf '%s\n' '1) Sign in / change login' '2) Check login status' \
    '3) Launch Codex' '4) Resume a conversation' \
    '5) Resume latest conversation' '6) Sign out of an account' '0) Exit'
  read -r -p 'Select: ' action || exit 0
  case "$action" in
    0) exit 0 ;;
    1|2|3|4|5|6) ;;
    *) printf 'Invalid option.\n'; continue ;;
  esac
  choose_profile || continue
  case "$action" in
    1) args=(login); label='Start login' ;;
    2) args=(login status); label='Check login status' ;;
    3) args=(); label='Launch Codex' ;;
    4) args=(resume); label='Open saved conversations' ;;
    5) args=(resume --last); label='Resume latest conversation' ;;
    6) args=(logout); label='Sign out' ;;
  esac
  if [[ ! -d "$profile_dir" && ( "$action" == 2 || "$action" == 6 ) ]]; then
    printf 'Profile directory does not exist. Sign in first.\n'
    continue
  fi
  confirm "$label using the $profile profile?" || continue
  prepare_profile || continue
  run_codex "$profile" "${args[@]}"
  result=$?
  if (( result != 0 )); then
    printf 'Codex returned exit code %d. No automatic retry or account switch.\n' "$result"
  fi
done
