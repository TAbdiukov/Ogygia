# Host AT interfaces

**Interface** discovers the selected device's implemented AT channels. Choose
**Console**, **Command line (stdin/stdout)**, **TCP socket**, or **Off** for a channel, and use **Socket settings…**
to change its numeric bind address and port. The marked owner and listening
address reflect the running manager, including endpoints opened from the CLI.
Failed new endpoints leave the channel Off and display the reason. Conflicting
ownership requests retain the existing endpoint. Opening a console again focuses
its existing window. Closing that window releases only its channel;
the phone continues running.

| Device | Channel ID | Firmware path | Endpoints |
| --- | --- | --- | --- |
| LG W5200 | `native` | Original task-29 RX messages and observed task-28 TX | Console, command line, TCP socket |
| Alcatel OT-715 | `wired` | Explicit virtual cable and original UART0/FIFO/IRQ/AT parser | Console, command line, TCP socket |

Each channel has one endpoint owner and a TCP listener accepts one client. A
second client is rejected. Independent channels may run concurrently; a contract
can declare an exclusive hardware group when channels share a peripheral. The
current devices each expose one implemented AT channel. OT's UART1/SIR feeds its
original IrDA/IrCOMM stack, whose host negotiation is not implemented. It is not
an additional decoded-byte AT channel and is omitted from this menu.

OT's cable is a boot-time accessory input. In a normal GUI run, select
**Interface → Wired AT → Attach cable and reset…**, then choose an endpoint.
That action retains phone storage and starts the native accessory detection
again. When attached, that first row becomes **Detach cable and reset…**; it
retains committed NOR and card state, resets with the cable absent, and leaves
endpoints Off. Launch-time AT requests are not replayed. Detach remains available
even if the compatibility guards are unavailable; attach retains those guards.
A failed reset retains the live guest and its endpoint. Original firmware prevents
Infrared activation while the cable is attached. Strict factory mode disables wired AT with an explanation. No cable
hotplug, IrDA negotiation, parser success, UART timing or hardware guard is
invented by the endpoint manager.

## CLI

Discovery exits without constructing a phone, opening a window or binding a
listener. Supply an external image to detect its device or select a model:

```powershell
.\w5200emu-release.exe --machine lg-w5200 --at-list-channels
.\w5200emu-release.exe --machine alcatel-ot715 --at-list-channels
.\w5200emu-release.exe C:\firmware\phone.bif --at-console native
.\w5200emu-release.exe C:\firmware\ot715.dat --at-console wired
.\w5200emu-release.exe C:\firmware\phone.bif --at-stdio native
.\w5200emu-release.exe C:\firmware\ot715.dat --sim --at-stdio wired
.\w5200emu-release.exe C:\firmware\phone.bif --headless --max-quanta 0 --at-socket native=127.0.0.1:5200
.\w5200emu-release.exe C:\firmware\ot715.dat --headless --max-quanta 0 --at-socket wired=127.0.0.1:7150
```

Source launches use `.venv\Scripts\python.exe run.py` with the same arguments.
Repeat `--at-console CHANNEL` or `--at-socket CHANNEL=HOST:PORT` for independent
channels. Unknown IDs, unsupported endpoints, duplicate owners and exclusive
hardware conflicts are errors. Headless consoles report the missing graphical
display; they never fall back to stdin. Explicit `--at-stdio CHANNEL` works with
or without a graphical window and permits one stdin/stdout owner per process.
It uses the process terminal or redirected pipes, without creating a separate
console window. Missing or incompatible handles report an error; launch from cmd,
PowerShell or Python if no terminal is available. LG `--at-script` remains a diagnostic
script path and cannot share its channel with a live endpoint.

LG's retired `at.enabled` model setting and `--set at.enabled=...` override
are no longer accepted. Select `--at-console native`, `--at-stdio native` or
`--at-socket native=HOST:PORT` instead. The narrow compatibility allowance for
historical [LG save states](save-states.md) does not restore this model setting
or start an endpoint.

`--at-socket CHANNEL` uses saved bind/port preferences; `CHANNEL=PORT` uses
the remembered address (loopback by default) with an explicit port. An optional
byte-only client is `python examples/at-client.py PORT`. Port `0` allocates a free port;
the actual listening address and port are printed and shown in the menu.
IPv6 uses `CHANNEL=[::1]:PORT`. Addresses must be numeric, avoiding name lookup
on the emulation thread. Loopback `127.0.0.1` is the default. A non-loopback bind
requires explicitly providing that address through CLI, settings or the editor.
The manager never chooses an all-interface bind automatically.

## Bytes, settings and lifecycle

Sockets carry only guest stream bytes, including command terminators and
unsolicited output, in order. They carry no emulator notices or synthetic AT
responses. The dedicated SDL terminal is shared by all devices, works without an
attached Python console, and runs inside source and frozen applications. Enter
adds CR at the editor boundary. History, cursor editing, scrolling and display
escaping do not change the byte transport; Up/Down recalls history and Ctrl+L
clears the displayed scrollback. Firmware still owns command syntax, echo and
responses. Identification commands demonstrate emulation rather than live radio
service. Wait for OT's original driver initialization before sending commands;
its native initialization may discard early input.

For command-line access, launch from cmd, PowerShell or Python with `--at-stdio`,
wait for boot, then type `AT` and press Enter. Enter/LF/CRLF become CR at the input
boundary; native TX bytes are written unchanged. With that launch option all
emulator diagnostics (including the detection banner and shutdown summary) go
to stderr, leaving stdout available to a Python client's binary pipe. Selecting
**Command line** in an existing GUI uses its process terminal and routes diagnostics
to stderr while active; Off restores the original output stream. Ctrl+C stops the emulator normally.
Input/output are bounded and polled without a blocked reader thread. EOF stops
new input but allows the guest to finish processing accepted bytes and emit replies.

The Windows backend polls console input events or available pipe bytes, and
temporarily uses nonblocking pipe writes, restoring the previous mode on close.
It retries smaller bounded writes when an oversized anonymous-pipe write makes
no progress; it never waits for a client to drain output. This is synchronous
polling rather than overlapped I/O. The applicable platform contracts are
[SetNamedPipeHandleState](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-setnamedpipehandlestate)
and [pipe wait modes](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-type-read-and-wait-modes).
POSIX uses nonblocking descriptor duplicates and restores their flags. User-owned
stdio streams are never closed. Host handles and staged input remain outside save states.

`at_socket_host` (default `"127.0.0.1"`) and `at_socket_port` (default `0`) are
shared host preferences in `--host-config` or `--host-set`. They select initial
settings for each channel. The live editor retains per-channel settings for
the current process. As with existing host menu preferences, it does not rewrite
the input file. Remembered settings never enable endpoints. Only explicit CLI
requests or menu choices start them; all channels otherwise start Off.

Network I/O is bounded and nonblocking on the existing emulation thread. Each
socket has at most 64 KiB of staged input and output, and processes at most
16 KiB per operation per poll. Backpressure retains ordering. A stalled client
that exhausts output buffering is disconnected with an explicit host error;
an overflowing unconnected endpoint is disabled. A disconnect discards host
staging and permits reconnecting to its listener. Bytes already accepted by
guest hardware remain guest state. Disabling closes the listener and connections.
Failure to bind a port leaves no live endpoint; failed multi-channel CLI startup
rolls back endpoints opened by that request.

Successful reset, cable attach/detach, SIM-triggered OT restart and state loading
close all AT endpoints and leave them Off. Their numeric settings remain available; explicitly
open them again after the transition. Host commands and terminal input are not
replayed into the replacement guest. A failed state load retains the live guest
and its endpoints. A refused reset likewise retains them. Save states contain
guest UART FIFOs, timing, IRQ and active
native message work, but exclude the manager, sockets, windows and host staging.
Saving alone leaves the endpoint running. Device handoff and shutdown close
endpoints before retiring the current process. Phone NVRAM is separate.

## Adding a channel

Add an `at_channels` entry to the bundled device definition with a stable `id`,
readable `label`, supported `endpoints` (`console`, `stdio`, `socket`), and an `adapter`
constructor (`module:Class`). Optional `exclusive_group` declares shared
hardware. The Windows builder includes these adapter modules alongside the
device entrypoints, including modules outside the current model packages.
An empty/absent array produces no Interface menu. The model adapter
implements `receive(bytes) → accepted_count`, `drain_tx(max_bytes) → bytes`,
and `unavailable_reason() → reason or None` on the emulation thread. It connects
to existing firmware/peripheral paths and owns hardware guards. Optional
`reset_host_buffers()` discards host staging without touching guest hardware.
An optional `preparation_action()` plus contract `activation_label` can request
an existing model session action, such as OT's guarded cable reset. Optional
`preparation_label()` supplies a current attach/detach label; otherwise the
contract label is used. Hardware availability and preparation are independent.

`phoneemu.at_interfaces.ATInterfaceManager` loads those capabilities and is
shared by CLI and UI. Machines poll it once per quantum. Session adapters close
or rebind it after committed guest replacement; state adapters explicitly
exclude it. Tests use a separate fake two-channel device to cover independence,
unavailability and exclusivity without adding model branches to presentation.
Real-device evidence remains in [LG AT](../devices/lg-w5200/at-console.md) and
[OT wired/infrared evidence](../devices/alcatel-ot715/ot715-infrared-at.md).

## Initial channel implementation validation, 2026-10-06

This section and the follow-up below retain the original implementation
checkpoints. Their package/module counts and test results refer to that source
and those builds; they do not establish a current full-suite pass.

The final capability, CLI, manager, menu and configuration selection passed
327 tests. Four external-input symlink cases skipped because this Windows host
cannot create symlinks; hardlink and normalized-path guards passed. Focused
ownership, reconnect, bounded-stream and terminal tests passed 55 checks without
skips. Tests also cover fake devices with no channels, independent channels,
exclusive hardware and temporary unavailability.

With both external firmware paths supplied, the two-device endpoint test passed
both cases: `AT` plus `ATI` (LG) or `AT+CGMI` (OT), first through TCP and then the
shared SDL terminal. Replies matched original task-28 TX bytes or observed native
UART RX/line/parser/TX execution. The source GUI selection passed 211 checks
without skips. Source window validators exercised both phone menus, console
ownership, OT cable/reset availability, socket settings, port conflicts and
actual allocated ports. Their menu and console screenshots were inspected;
dummy SDL event captures are distinguished from desktop input.

The established Debug and Release `scripts/build.ps1 -NoInstall` workflows
completed with a native helper built from this checkout's emulator sources.
Both frozen runtime self-tests passed. Recursive code-object audits matched all
143 project modules and the launcher to this source (Debug optimization 0,
Release optimization 2). External firmware is never bundled or compiled from
reference C. Build output and validation captures remain ignored local artifacts.
The packaging selection passed 35 checks without skips, including dynamic
adapter discovery from an additional device contract outside the current packages.

The broader external-firmware run completed with 6,123 passes, 27 skips and
five failures in 2,566.19 seconds. Twenty-three skips requested native-only
pending-group/sparse exports from the Python backend; four required unavailable
Windows symlink privileges. Four failures used menu expectations collected
before their update. Composer's original readiness wall budget expired under
concurrent validation load. After collection finished, the final-source rerun
of all five failed cases passed in 55.99 seconds with unchanged timeouts. The
complete broad suite was not repeated after those focused corrections; its
recorded result remains distinct from the successful final reruns.

`scripts/validate_at_package.py` passed all eight final packaged cases: both
phones through TCP and then a dedicated SDL console in Debug and Release.
Launches used Windows `CREATE_NO_WINDOW`, with input sent only to windows owned
by the launched process. Console screenshots were inspected and showed original
`OK` and manufacturer replies. Closing each console preserved the phone; closing
the phone exited normally. Socket bytes matched native TX traces. OT consumed
all 11 command bytes and transmitted 34 original UART bytes with no RX overrun
or TX drop. External firmware and executable hashes stayed unchanged. Bounded
headless runs ended with the established budget-exhaustion status; graphical
phone closure ended with status 0. Private final reports are under
`artifacts/shared/unified-at/package-debug-collector-final-at` and
`artifacts/shared/unified-at/package-release-collector-final-at`.

## Command-line and cable-detach follow-up, 2026-10-06

The final targeted source run passed **483 checks**, with four existing Windows
symlink-privilege skips. It covered shared endpoint/UI/CLI/registry behavior,
OT attach/detach storage preservation, failed replacement rollback and no
reapplication of startup endpoint requests. Both external images were supplied:
the native TCP/SDL cases and the new inherited-stdio-pipe cases all passed.
The full boot/game/persistence suite was not repeated for this host interface change.

The pipe worker starts a fresh phone, waits for native OT UART readiness,
sends `AT` with LF and the identification query with CRLF, then closes stdin.
LG returns 118 exact original task-28 TX bytes for `AT`/`ATI`; OT returns 34
exact original UART TX bytes for `AT`/`AT+CGMI`. OT native RX/line/parser/TX
observations establish response provenance. Both finish the pending response
after input EOF. External images and OT protected NOR are unchanged.

Real Windows anonymous-pipe checks cover empty input, bounded full-output
backpressure, smaller-write progress, ordering and mode/handle restoration.
Console event tests cover the Windows INPUT_RECORD layout and deterministic
event queues; they do not claim a manual cmd keyboard trial. POSIX is implemented
but unverified on this Windows host. Both scale-1 phone menu layouts were rendered
and inspected. Source logs are under
`artifacts/shared/interface-commandline-20261006/`; phone captures remain in
`artifacts/devices/<machine-id>/interface-commandline-20261006/` and
`artifacts/devices/<machine-id>/at-stdio-native-20261006/`.

A subsequent stdio-only run passed 31 checks, including the console event case;
this is a separate targeted rerun, not an aggregated suite total. Debug and Release
were rebuilt and installed through `scripts/build.ps1`; staged and installed
runtime self-tests passed. All four installed command-line native exchanges
(two phones × two builds) passed, including identification after stdin EOF and
stdout free of emulator messages. Package audits matched all 148 source modules,
the launcher, bundled contracts and 218 support files in staged and installed
copies. Seven protected firmware/storage/save-state files remained unchanged.
These packaged runs are headless pipe tests, not desktop keyboard trials.
