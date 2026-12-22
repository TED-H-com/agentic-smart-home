# HAOS project checkpoint — 2026-12-22

Project work stopped at the maintainer's request. This branch preserves the state of `main` at `aff5f2f4143ed8ea3c4bb495c38606116f5aeca5` plus this handoff. The two unmerged PR heads are pinned on separate backup branches. This is not a release.

| Work | Frozen revision | Status |
| --- | --- | --- |
| [Mainline](https://github.com/TED-H-com/agentic-smart-home/commit/aff5f2f4143ed8ea3c4bb495c38606116f5aeca5) | `aff5f2f4143ed8ea3c4bb495c38606116f5aeca5` | Includes [#179](https://github.com/TED-H-com/agentic-smart-home/pull/179), the two-tab browser receipt for removal through Core's authenticated API. |
| [#180](https://github.com/TED-H-com/agentic-smart-home/pull/180) | `1863ff133550786187d391e9953b78f733108a9f` | Stock browser and regular CI passed. Independent final review not completed; left open and unmerged. |
| [#175](https://github.com/TED-H-com/agentic-smart-home/pull/175) | `ffdaf63c0f19dd07cde8d35ff2d8c7e7f756eb08` | Draft, paused. The Repairs restart recovered the same browser session and existing selection, but returning to settings timed out; the new version was not read in that tab. |

## Verified behavior

- The HAOS App remains the experimental, static 0.1.0 preview: no connected devices or AI provider, no external VM required. Clean amd64 HAOS App install and removal were verified; the separate ARM64 test covered branch lifecycle, not stable-channel update.
- The unpublished Home Assistant Core integration candidate uses native administrator setup and an explicit, read-only temperature check from one selected synthetic source. [#178](https://github.com/TED-H-com/agentic-smart-home/pull/178) separately verifies zero accessor calls after removal in pinned Core.
- [#180's exact stock job](https://github.com/TED-H-com/agentic-smart-home/actions/runs/50930920675/job/157222768656) covered HAOS 18.4 amd64, Core 2026.12.3, frontend 20261125.7 and a 390 px Traditional Chinese browser. Cancel kept the original entry, open prompt, and package files; confirm sent one successful DELETE. The original tab showed the localized no-value notice and closed without a reload.
- Earlier synthetic offline Core fixtures cover the package transport and lifecycle separately. These do not establish public Marketplace availability or a public install.

## Still unverified

Native Marketplace browser install and resume, the separate optional package-uninstall dialog, the full same-tab post-restart update journey, and an approved stable publishing path. No production Home Assistant, physical devices, credentials, or household data were used. No release was created.

## Backup refs

- `backup/haos-handoff-2026-12-22` (this checkpoint)
- `backup/haos-handoff-2026-12-22-pr175`
- `backup/haos-handoff-2026-12-22-pr180`

Original branches and pull requests were preserved. This checkpoint does not schedule any follow-up.
