# Runtime artifacts

Runtime output is grouped by the implementation that produced it:

| Folder | Contents |
| --- | --- |
| `artifacts/devices/alcatel-ot715/` | OT-715 traces, captures, profiles and device validation |
| `artifacts/devices/alcatel-ot756/` | OT-756 traces, captures, profiles and device validation |
| `artifacts/devices/lg-w5200/` | W5200 traces, captures, profiles and device validation |
| `artifacts/shared/` | Shared components, cross-device tests and package audits |

Launchers default to `artifacts/devices/<machine-id>/latest`. Paths are
relative to the working directory. Use `--output` to retain a named run or write
elsewhere; choose a new directory when comparing results so earlier evidence
is preserved. Development probes follow the same device folders. Future phones
use their own stable machine ID under `artifacts/devices/`.

For example:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot715.dat --sim --output artifacts/devices/alcatel-ot715/startup-check
.\.venv\Scripts\python.exe run.py C:\firmware\w5200.bif --headless --max-quanta 400 --output artifacts/devices/lg-w5200/boot-check
```

Reports can include summaries, traces, framebuffer captures, synthesized
`audio.wav`, profiles and diagnostic snapshots. Firmware and reference inputs
remain external. Generated artifacts, phone storage, save states and builds
remain outside Git and are excluded from clean packages.

Persistent phone storage and [resumable save states](save-states.md) have
independent settings. Historical traces, summaries and save-state metadata keep
their recorded paths verbatim when captures move. The local migration manifest
under `artifacts/shared/artifact-migration-20261004/` maps old locations to their
canonical locations and records file hashes; no redirect files or alias
folders are created. Moving captures does not change a running emulator's
selected storage. Keep an explicit `--nvram` path when phone data should outlive
disposable runs.

## Migration validation history, 2026-10-04

The following results belong to the output-folder migration checkpoint; they
are not a new validation of the current tree or its device behavior.

Artifact-default and isolation validation passed 165 focused checks, with seven
unrelated cases deselected. Mixed package reports remain shared while their
per-phone runtime captures belong to the corresponding device folder.
The local migration preserved all 7,788 existing files, verified by SHA-256,
including the release directory's earlier captures and saved phone data.
