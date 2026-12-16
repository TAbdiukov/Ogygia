# OT-715 virtual power-key startup

The default compatibility board starts with a power-key action. Disable that
action with `--no-auto-power-on` or profile `auto_power_on: false`. Strict
`--no-factory-resource-fallback` disables it regardless of this setting.
LG uses neither this profile nor these devices.

## Evidence and cause

Original `03C211DC` reads retained halfword `03000580`, or, when zero, reads
`0600080C` at `03C21204`. Original `21240` filters that source using factory
resources `1301` and `1302`. Raw `21282..8C` clears source bit `0010` unless
`1301` bit zero is set. It then checks the actual `130D` keypad contact.
`1CBA0` checks that contact again and derives final flag one at `030808EE`.

`37C54` copies these flags into the local structure that `03D42A20` examines.
Flag one is accepted there without additional capability filtering. With the
old defaults, no startup source survived and original `03D42B36` selected
shutdown reason `40`. This was legitimate firmware behavior for those inputs.

The required masks, loads, scans and branches are **CONFIRMED** by the raw
image. The selected logical code `19` maps to drive4/sense0 in the original
matrix table. Calling it the physical power/startup key is a **STRONG
INFERENCE**; the contact and logical code are confirmed.

## Deliberate compatibility policy

The **PROVISIONAL** virtual board supplies `1301 = 01`, representing support
for that source, independently of whether automatic startup is enabled.
Automatic startup ORs `0010` into the configured `cold_memory_flags` latch and
holds the real matrix contact before reset. Early bootstrap tests only latch
bits `0002/0004` for the cold data copy; adding `0010` preserves that copy.
Reset cause `06000818` remains a separate register.

The contact remains held through both low-level initialization and the later
UI startup check. Original `03C0A570` scans and caches held state and code `19`,
and schedules its own repeat processing. Original UI handler `03DB4C5E` later
calls `03C0A5D6`, which resets the retry counter and returns zero while that
native held state remains set. Its actual conditional branch at `03DB4C7C`
accepts startup and reaches `03DB4C92`; only then does the adapter release the
physical contact and publish the ordinary keypad cause.

The former release at `03C25802` was too early: a full reset showed timer10
selecting this UI check after the key was already released. The original
nonzero return, context bytes and service query selected `03DB4D42`, then UI
context2/state2 and entry action `03D8BF40`. That action enabled a close request
which ultimately selected native shutdown reason46 and DSP packet0129.
Completing that packet would merely advance shutdown.

The release boundary requires the native zero result, reset counter,
held-key state, Thumb/SVC mode, original code, and the real UI task/callback
stack. Repeated Down presses during cold boot can leave logical key
`0D` cached at `0308001D` while the synthetic contact at drive4/sense0
remains held. The original UI check still returns zero and reaches
`03DB4C92`. The adapter accepts the startup code or a supported host
keycode once it verifies the native check and the synthetic contact.
Other native startup causes converge on the same PC with nonzero R0.
Timing the host action to firmware readiness is a virtual-board policy.
The one-shot release drops only the synthetic power contact.

No final startup flag, guest instruction, function return, shutdown condition
or scheduler state is patched. The factory adapter still requires the exact
supported image. Unknown source bits are not assigned invented meanings.

## Validation and limits

`test_ot715_startup_source.py` executes the original source producer, filter
and final conversion for all eight prerequisite combinations: source latch,
capability and physical contact. Each missing prerequisite rejects flag one.
It also checks the second scan and retained-state precedence. Existing fixture
mutex stand-ins are confined to isolated resource tests; reset integrations
execute the actual kernel.

A real-reset run accepted final flag one at `03D42A20` and delivered a native
keypad IRQ. Before the clock and DSP devices were completed, both held-key and
released-key controls later failed the separate startup self-tests; this ruled
out key release as their cause. With the virtual clock and bounded DSP mailbox,
those original checks now pass. The startup action itself suppresses no test
and does not constitute a recognizable GUI boot.

The late-release timing probe accepts startup and releases the contact at
tick7299, then reaches an unconfigured NOR identification read at tick7319.
Its captured native UI task, stack and zero result satisfy the new release
boundary. The original shutdown handler is not entered. This continuation
does not yet establish a recognizable frame.

`test_ot715_ui_startup_key.py` executes the original key check, inactive-timer
helper and UI branches for held, released and all three alternative acceptance
conditions. The nonzero released return is `10003C00`, loaded from literal
`03C0A5FC`; it is not the neighboring cached-key pointer. `test_ot715_auto_power.py`
also executes the original check through the real release hook under both
backends, verifies that the old release site leaves the contact held, and
checks unchanged CPU/RAM, strict mode, one-shot release and unrelated contacts.
The cold-reset regression taps Down ahead of the original UI check and
verifies that the power contact is released after the last tap, with Down
still reported in the native cache.
