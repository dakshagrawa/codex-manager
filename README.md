# Local profile manager (working name: codex-manager)

Unofficial, terminal-first manager for authorized, separate Codex CLI accounts. Private development release. Python 3, Git for updates, Bash, and official Codex CLI. Linux/Chromebook tested in a simulated environment; real account authentication is not tested.

## Baseline v0.1.0

The original v3 source is recoverable from the historical prototype commit (tag `prototype-v3.0.0`). v0.1.0 adds a consent-gated tag updater and rollback. Existing `~/.codex` and `~/.codex-secondary` are retained in place. Installation does not launch Codex or change either profile.

```sh
python3 install-codex-manager.py --install
exec bash
codex-manager --version
codex-manager
```

`codex1` and `codex2` remain available. Never run login or logout simply to test the installation. Check your existing account through native status if desired, without assuming that status identifies a workspace.

## Update

The updater checks tags in the fixed repository `https://github.com/dakshagrawa/codex-manager.git`, fetches the newest higher version, checks that the tag object matches the advertised object, parses the candidate without executing it, prints the commit and SHA-256, and requires a typed confirmation. This is **not cryptographic publisher verification**; trust depends on GitHub HTTPS, your Git configuration and repository write permissions. Review the candidate source before approving. Private repository access requires your existing Git credentials. No account credentials are used by the updater.

```sh
codex-manager update
codex-manager rollback
```

Rollback changes the manager program only. It does not restore or revoke account tokens, project files, or settings. The original v3 backup has no update command; reinstall v0.1.0 if you choose that rollback.

## Privacy and intended use

No manager telemetry, no credential copying, no session database merging, no automatic quota rotation. Native Codex communicates with its provider and may refresh credentials. Checkpoint handoffs are manually reviewed, may contain confidential data, and must be authorized; they are new conversations, not exact resumption. Do not use account switching to circumvent usage limits. Work and personal data must stay separated according to your organization's policies. See NOTICE.md and SECURITY.md.

## v0.2.0 features

```sh
codex-manager doctor
codex-manager profiles
codex-manager adopt client /absolute/path/to/existing/codex-home
codex-manager bind secondary    # from the intended project
codex-manager run --bound       # still confirms the launch
codex-manager run primary -- resume
codex-manager run secondary -- resume --last
```

Default profiles retain their original names/paths. Additional named profiles adopt existing directories without moving or copying anything. Workspace binding is private manager metadata, never repository configuration; it only applies when explicitly requested with `run --bound` or shown as a hint in the interactive picker. A managed login/logout requires typing the profile name. The raw `codex` command is unchanged. Primary retains its native credential-store setting, additional profiles use file storage. Refusal due to missing/unreadable auth, unsafe symlink, or profile overlap is deliberate: do not change permissions or sign in again without checking with the account owner.

Existing checkpoint history is preserved, with optional source profile provenance on new captures. Checkpoints still use a user-reviewed new conversation, not cross-account resume. The adapter registry contains Codex only; future providers require dedicated, tested authentication and session boundaries.

Run regression tests with `python3 -m unittest discover -s tests -v`. The tests use a fake Codex CLI and temporary homes and never connect to provider accounts.

## v0.3.0: Offline local conversation recovery

From the intended project directory, run `codex-manager recover primary` (or choose menu option 17 and then a profile). Review the session ID and timestamp, select a session, and approve the private archive. No Codex process, AI request, sign-in, or model quota is required for recovery. The original logs and credentials are never written by this operation.

The reader supports regular uncompressed `rollout-*.jsonl` logs under `sessions` and `archived_sessions`. It filters by recorded initial working directory and current Git workspace, skips nested independent repositories, and rejects unsafe symlinks and hardlinks. It extracts visible user and assistant message events only, excluding tool records, reasoning, account metadata, and attachments. It creates a unique 0600 Markdown file under `~/.local/state/codex-manager/recovery/PROFILE/PROJECT_HASH/`. The file is not added to the checkpoint transfer menu or sent to any provider. It is a local historical transcript, not a verified summary or a portable session.

Limitations: the scan covers at most 5,000 candidate logs; metadata is read from the first 1 MiB; records above 2 MiB are skipped; each selected log is read up to 128 MiB and exported text is limited to 2 MiB, with omission indicators. The most recent messages may be omitted by these bounds. Active writes, damaged files, compressed logs, database-only history, and newer event formats may prevent complete recovery. The current project path may differ from the original session after a rename or move; no cross-project search is performed. The redaction of recognizable credential patterns is best-effort and does not guarantee that confidential data is absent. Keep Business and personal data separate. Do not use recovery or account switching to avoid usage restrictions. Resume through the original authorized account when its allowance is available.

The offline reader is tested with synthetic fixtures based on Codex's public rollout event schema; it has not been tested against your actual local history.

## Quick installation (private repository)

Authenticate GitHub CLI separately, if not already signed in. Configure its Git credential helper if necessary:

```sh
gh auth setup-git
```

Download the bootstrap and inspect it before executing:

```sh
gh api -H 'Accept: application/vnd.github.raw+json' 'repos/dakshagrawa/codex-manager/contents/install.sh?ref=main' > /tmp/codex-manager-install.sh
bash /tmp/codex-manager-install.sh
```

The bootstrap fetches the pinned v0.3.0 tag through your existing Git credentials, verifies its commit and the Python installer's SHA-256, and asks for native installer consent. This is not independent signature verification. A private repository requires authentication; do not paste secret tokens into a curl command. No Codex login is performed. Subsequent updates use `codex-manager update`.

## Historical versions

All six implementations are recorded in the linear commit history. The original Bash prototypes are recoverable at commits `9914876` and `87ed8d5`; v3 is tagged `prototype-v3.0.0`. Development releases are tagged `v0.1.0`, `v0.2.0`, and `v0.3.0`. The current source tree has no duplicate legacy installer directory.
