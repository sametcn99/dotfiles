# Desktop inventory

[Inventory](<inventory.json>) records user-installed applications, plug-ins, and portable browser preferences. Use the [backup skill](../.agents/skills/backup-desktop-inventory/SKILL.md) to refresh it.

## Refresh scope

This snapshot describes the current Linux desktop. The [collector skill](../.agents/skills/backup-desktop-inventory/SKILL.md) also supports macOS and Windows; their native probes have been fixture-tested here, not run on those operating systems.

The recursive file scan explicitly excludes `/opt/containerd`, a protected container-runtime directory outside the desktop application scope. The exclusion is also recorded in the JSON. It does not bypass package or browser registry reads.

Reproduce this machine's reviewed scope from the repository root:

```sh
python3 -B .agents/skills/backup-desktop-inventory/scripts/collect.py --exclude-root /opt/containerd --strict
python3 -B .agents/skills/backup-desktop-inventory/scripts/collect.py --exclude-root /opt/containerd --strict --check
```

Package origin can remain `candidate` or `unknown` when no definitive user-install evidence exists. Browser settings cover the documented allowlist; extension enablement is omitted when the registry does not establish it. See the JSON's source notes and limitations before using this inventory to plan a restore.

<!-- inventory-report:start -->
Last backup date — **2026-12-09**

Backup completed at: `2026-12-09T20:04:14+03:00`

Snapshot: [inventory.json](<inventory.json>)
SHA-256: `3fb64acdde04731dfe419c568318f7f5f874852953acd1b73330e980dbe78508`

Coverage: **configured probes completed** (see scope and limitations).

| Source | Status | Records |
| --- | --- | ---: |
| agent-shell-plugins | ok | 22 |
| apk | absent | 0 |
| appimage | ok | 3 |
| apt | absent | 0 |
| asdf | absent | 0 |
| browsers | ok | 9 |
| bun | ok | 1 |
| cargo | ok | 0 |
| chocolatey | not_applicable | 0 |
| conda | absent | 0 |
| desktop-launchers | ok | 6 |
| dnf | absent | 0 |
| dotnet | ok | 0 |
| editor-extensions | ok | 195 |
| flatpak | ok | 1 |
| freebsd-pkg | absent | 0 |
| gentoo | absent | 0 |
| go | ok | 0 |
| guix | absent | 0 |
| homebrew | absent | 0 |
| local-commands | ok | 4 |
| mac-applications | not_applicable | 0 |
| macports | absent | 0 |
| mas | not_applicable | 0 |
| mise | ok | 4 |
| nix | absent | 0 |
| npm | ok | 1 |
| pacman | ok | 17 |
| pipx | absent | 0 |
| pnpm | ok | 0 |
| portable-files | absent | 0 |
| python-user | ok | 0 |
| rpm | absent | 0 |
| rpm-ostree | absent | 0 |
| ruby-gems | ok | 0 |
| safari-extensions | absent | 0 |
| scoop | not_applicable | 0 |
| snap | absent | 0 |
| standalone | ok | 3 |
| uv | ok | 0 |
| windows-appx | not_applicable | 0 |
| windows-registry | not_applicable | 0 |
| winget | not_applicable | 0 |
| xbps | absent | 0 |
| yarn | absent | 0 |
| zypper | absent | 0 |

Counts describe source records; overlapping sources are not unique application totals.
Unknown installation origin is retained; this is an inventory, not a full data restore.
<!-- inventory-report:end -->
