# Changelog

## 0.3.0 (candidate)
- Add read-only, offline recovery of visible local conversation messages scoped to an explicit profile and project.
- Save consent-gated private archives separately from handoff checkpoints; no provider invocation or automatic account switching.
- Bound parsing and storage, reject unsafe rollout links, redact common credential patterns on a best-effort basis, and report incomplete reads.
- Extend regression tests for recovery, isolation, malformed logs, cancellation and the exact v0.2.0 upgrade/rollback.

## 0.2.0 (candidate)
- Add named existing-home adoption and read-only profile diagnostics.
- Add private, explicit workspace binding and a small Codex adapter interface.
- Require named confirmation for authentication changes and refuse common profile/config overrides in managed launches.
- Keep primary native credential-store semantics and preserve default profile directories.
- Keep checkpoint history and record optional source profile provenance.
- Preserve the earlier installer/upgrade path, with code-only rollback and documented unsigned tag trust boundary.

## 0.1.0
- Preserve the exact original v3 prototype in version history.
- Bootstrap consent-gated Git tag updates and rollback without profile migration.
