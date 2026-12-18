# Security model

The manager is a local launcher, not an operating-system security boundary. Native Codex, configured plugins, other processes under your user account, and OS keyrings are outside its control. It does not recover an already overwritten/revoked login or verify subscription ownership. Do not assume a local auth file proves the identity or validity of an account.

No automatic login, logout, token copying, or session migration. Existing credential and configuration files are not modified by installation or update. Primary native settings are preserved; extra profiles use explicit file storage in managed launches. Local checks refuse obvious overlapping profile directories, direct symlinks, unsafe credential modes and shared file identities, but cannot prove isolation of every nested file, native keychain, or concurrent external operation. Do not run third-party tools that alter profiles in parallel. Use a separate OS account for strong work/personal isolation.

Checkpoints are stored locally with restrictive permissions, and the user reviews exact text before sending it to a selected account. The current native launch supplies the prompt in an argument, which can be visible to local processes; do not include sensitive data. Staleness checks cannot cover ignored files, unsaved conversations, or external systems. Imported checkpoint provenance is unverified.

Git tag updates are not signature-verified. Review the printed commit/hash and repository ownership; protect release tags and enable 2FA. Update only from trusted network and Git configuration. Private GitHub access must already work via your Git credential helper. No automatic update installation. Rollback is code-only.

Report security issues privately to the repository maintainer; never include credentials or confidential checkpoints in reports.
