---
name: backup-desktop-inventory
description: Inventory user-installed desktop software, plug-ins, browser extensions and selected preferences on Linux, macOS or Windows, with source coverage and validation. Use when backing up or auditing a machine's software setup in a repository.
---

# Back up the desktop inventory

Produce a reviewable software inventory for the **current machine and user**. Detect the OS and installation methods; do not assume a distribution, desktop, package manager or repository location. Omarchy is one optional baseline adapter.

Use Python 3.11+ for the bundled collector. Run from the destination repository; use `python3` on Linux/macOS or `py -3.11` (or a newer installed interpreter) on Windows. If that interpreter is unavailable, report it instead of installing software as part of a backup.

## Discover before collecting

Read [platforms.md](references/platforms.md) for the detected platform and [validation.md](references/validation.md) for the output contract and failure rules. Consult the linked primary sources when the installed command/version differs from the documented format.

Inspect available package managers, their registries, user and machine install scopes, application folders, portable roots, browser channels/profiles, editor profiles and app-specific plug-in managers. PATH alone is insufficient: a manager can be missing while its installed apps remain. Run under the intended user's account without elevation. WSL, containers, VMs, other accounts and remote editors are separate environments; record their exclusion or collect them separately when requested.

Default paths are a starting point. Check browser profile paths through the browser's version/support page when custom launch options are in use. Treat launchers, downloaded installers, orphan extension folders and unpacked binaries as evidence of files, not proof of an installed/active application. Do not execute discovered programs to identify them; queries to already-established package managers/runtimes are permitted.

## Separate user installations from defaults

Keep source-specific IDs, versions and scopes. Explicit/manual marks exclude many dependencies but **do not establish who installed a package**. OEM images, installer groups and provisioning can mark packages explicit too. Do not use publisher, age, package name or `brew leaves` as a substitute for evidence.

Use an original installation manifest, provisioning records or a reviewed baseline for the same OS/image. Retain ambiguous records as `candidate`/`unknown`; exclude only established defaults and record the exclusion. A reviewed explicit user choice may override a default. Never build a "clean baseline" from all currently installed packages: that would erase the user's actual additions. Baseline file format and precedence are in [validation.md](references/validation.md).

## Generate and review

From the repository root (replace `python3` appropriately on Windows):

```sh
python3 -B .agents/skills/backup-desktop-inventory/scripts/collect.py --output desktop-inventory-candidate/inventory.json
```

Use the same options for collection and verification:

- `--baseline PATH`: reviewed default/user package IDs with evidence.
- Repeat `--browser-root PATH` for a browser data root or direct profile.
- Repeat `--appimage-root PATH`, `--portable-root PATH` or `--application-root PATH` for additional AppImage files, portable executables or macOS application bundles.
- `--exclude-root PATH`: an explicitly reviewed exclusion from recursive filesystem scans; it is recorded in the snapshot scope. It does not bypass package/browser registry errors. Do not add exclusions simply to silence a relevant failure.
- `--online-metadata`: optional WinGet source matching. Baseline collection is local; do not auto-accept source agreements or export configured repository URLs.

Review every source's status and notes, not just exit code or total count. `ok` with zero records differs from `absent`, `unsupported` and `failed`. Resolve detected unsupported managers with a tested read-only adapter, or a dated, reviewed supplemental inventory alongside the snapshot that states its source, scope, count and remaining gaps. A manual supplement does not make the automated probe pass. When discovery finds additional plug-ins/settings not supported by the collector, extend the appropriate adapter and regression fixtures or explicitly report the omission; never claim universal completeness.

Compare the candidate to the previous backup and independent installed-items queries. Investigate missing applications, missing profiles, defaults mistakenly included, changed IDs and every failed source. See the platform-specific cross-checks in the reference. The collector does not automatically deduplicate overlapping package-manager/application-folder records: matching names are not sufficient evidence of identity.

## Validate and publish locally

```sh
python3 -B -m unittest discover -s .agents/skills/backup-desktop-inventory/tests -v
python3 -B .agents/skills/backup-desktop-inventory/scripts/collect.py --check --output desktop-inventory-candidate/inventory.json
```

Use `--strict` when all detected methods must have a successful adapter; it fails for detected unsupported or failed probes. It does not prove that unobserved paths or applications do not exist.

Once reviewed, collect to the chosen final `--output`. The default is `desktop-inventory/inventory.json`. A failed source must not overwrite the previous backup. `--allow-partial` is for diagnostics in a **new** output directory only. A format migration, changed scope, disappeared source or count decrease over 20% requires reviewing a candidate before using `--accept-removals`; the flag is an agent workflow safeguard, not a demand to ask the user for routine permission.

Every successful write updates the output directory's README with backup date, timezone-aware completion time, snapshot SHA-256 and source status/count table. Existing prose outside the generated report is preserved. Verify with `--check` after writing; it must leave both files unchanged. Retain clearly labeled limitations, custom-root/exclusion options and any manual supplements needed to reproduce the scope.

Browser preferences use a strict allowlist. Do not copy whole profiles, Local State, arbitrary extension storage, cookies, passwords, accounts, history, sessions or private URLs. Additional settings require a documented export/parser and a reviewed non-secret field list. Source errors and diagnostic files must not leak raw private content. See [browsers-and-plugins.md](references/browsers-and-plugins.md).

Report counts by source, ambiguous/default classifications, omitted sources, backup date and the checks actually performed. Do not claim native Windows/macOS validation from fixtures run on Linux. Commit or push only when requested.
