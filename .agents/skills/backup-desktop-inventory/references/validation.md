# Output contract and acceptance checks

## Version 2 snapshot

`inventory.json` is deterministic UTF-8 JSON with sorted mapping keys and source records. The timestamp belongs to the directory README, so a repeat collection of unchanged state produces no inventory diff.

Top-level fields:

- `format`: `2`. Format 1 is intentionally not silently migrated.
- `platform`: detected OS family and architecture. Use separate directories for separate machines/environments.
- `scope`: current-user boundary, explicit extra roots, filesystem exclusions, online metadata flag and optional baseline hash/evidence. Home paths use `~/`; review custom paths before sharing.
- `sources`: map of stable adapter names to `status`, `data`, `count`, `notes`, `commands` (command names and availability only).
- `limitations`: explicit coverage, attribution and restore boundaries.

Source states:

| State | Meaning | Acceptance |
| --- | --- | --- |
| `ok` | Configured read/parser completed; zero is a valid result | Review scope and actual records; this does not prove every possible source was discovered |
| `absent` | Documented command/path was not found | Verify against discovered registries; installation data may outlive a CLI |
| `not_applicable` | Platform or opt-in feature not selected | Explain relevant omissions such as WinGet online enrichment being disabled |
| `unsupported` | A method/data registry was detected without a complete automated adapter | Record a gap; strict mode fails; investigate/manual supplement or implement an adapter |
| `failed` | Query, access, parse, timeout or consistency failure | Never replace a previous backup; inspect local source without leaking its contents |

Native package records are wrapped in `items` and `excluded_defaults`. `user` requires explicit reviewed evidence; `candidate` denotes a plausible user addition (manual mark/third-party manager); `unknown` denotes installed software without evidence of origin. Per-source `count` excludes filtered defaults and preference fields. Other inventories preserve their natural shape (e.g. editor/profile maps). Counts from different sources must not be summed as unique applications.

Extensions are per profile, and the same extension can legitimately appear in multiple profiles. Package IDs can legitimately recur across versions, architectures and scopes. Never collapse records just by display name. Exact duplicate records indicate an adapter error; source identity must include enough scope to distinguish legitimate copies.

## Baseline format

Supply a reviewed JSON file with `--baseline`:

```json
{
  "format": 1,
  "system": "Linux",
  "evidence": "Original installer package manifest for this machine and image, reviewed 2026-12-09",
  "defaults": {"apt": ["example-stock-package"]},
  "user": {"apt": ["example-explicit-user-choice"]}
}
```

`system` is the exact Python OS family (`Linux`, `Darwin`, `Windows`). The collector rejects mismatched systems, malformed mappings, duplicate baseline IDs and unknown/unclassified source keys. The agent must also verify matching distribution, image/version, architecture and provisioning history: OS family alone is insufficient. Source keys match native package probes (e.g. `pacman`, `apt`, `dnf`, `rpm`, `flatpak`, `snap`, `homebrew`, `mac-applications`, `mas`, `windows-registry`, `windows-appx`, `winget`, `scoop`, `chocolatey`, `ruby-gems`). Baselines use source IDs and apply across that source's scopes; use only when the evidence supports all affected scopes. Narrower per-installation exclusions need an adapter change instead of a broad baseline ID.

Explicit `user` entries take precedence over `defaults`. Unknown packages remain in the inventory. An original installation baseline can be incomplete or stale after upgrades; do not manufacture missing history. The optional Omarchy adapter retains previous behavior using available stock manifest and installer cutoff, with evidence flags; later user reinstalls need reviewed overrides. Record the evidence and hash without storing raw logs or private provisioning files.

## Data integrity and publication

The collector validates the envelope, source states, counts, identities, exact duplicates and potential secret/private URL fields. Adapters select fields; a regex scan is a backstop, not proof that arbitrary raw config is safe. Prefer excluding fields to heuristic redaction. Do not weaken the allowlist to make a private value pass validation.

Commands use argument arrays without shell interpolation, a timeout, noninteractive stdin and disabled auto-update/analytics environment flags. Optional online matching must be explicit. Source failures expose exception classes instead of raw stdout/stderr/config snippets. File discovery uses a strict glob implementation because recent Python `Path.glob()` can suppress permission errors. JSON reads check size/mtime/inode before and after; a changing browser can still change between separate file reads, so compare a second run and investigate instability. Do not stop running browsers automatically.

Before replacing output, compare the previous snapshot:

- A format change, platform/scope change, previously successful source becoming unreadable/absent, or record-count decrease over 20% blocks replacement until reviewed with `--accept-removals`.
- The threshold is a regression signal, not a completeness guarantee. Review smaller removals and replaced IDs in the diff too.
- Failed probes always prevent overwriting an existing snapshot, even with the removal flag. `--allow-partial` writes only to an otherwise empty output directory; its README clearly marks incomplete coverage. Keep diagnostics separate from the accepted backup.
- Exclusive lock creation prevents simultaneous publication. A stale lock after a process crash is left for inspection; confirm no collector is running before removing it.
- Each file is staged in the destination directory, flushed and replaced. Ordinary second-file failures roll back both files. Two separate files cannot be crash-atomic as a pair; README's SHA-256 and `--check` detect an interrupted mismatch. Never claim transactional multi-file storage.

`--check` reruns the same probes, validates data and compares deterministic JSON plus README checksum/date without writing. Use the same scope/baseline options. `--strict` adds failure for detected unsupported sources. Neither checks whether software is actually restorable or that binaries/private app data were backed up.

## Required review before calling a backup sound

1. Compare discovered methods and profiles against the source report. No known manager, browser channel or profile may vanish silently.
2. Reconcile native package IDs with the independent platform queries in `platforms.md`; inspect both included and excluded default examples. Validate user/machine installation scopes.
3. For browsers/editors, spot-check every discovered profile's extension IDs, version and enabled state when known. Unregistered directories remain candidates; do not infer enabled from files alone.
4. Inspect new JSON/README/supplements for private URLs, credentials, account IDs and full home paths. Do not print raw sensitive values into logs.
5. Run the fixture suite, generate a candidate, inspect its diff, publish the accepted output, then run `--check` with matching flags. Repeat a live run only when a changed source or unresolved instability warrants it.
6. Report OSes tested natively versus fixture-only. The fixtures simulate Linux/macOS/Windows source formats; running them on Linux is not a native Windows/macOS integration test.

Fixture suite covers failure-vs-empty distinctions, invalid input, JSON races, source loss, baseline filtering, secrets, protected backups, rollback, exclusive locks, checksums/dates, browser paths, policy extensions, macOS bundle copies, package parsing and runtime-only .NET.
