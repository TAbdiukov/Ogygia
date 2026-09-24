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

The contact is released at `03C25802`, after original key initialization
`A570` returned. That initializer has scanned and cached held state and code
`19`, and scheduled its own repeat processing. Release produces an ordinary
keypad cause and original IRQ handling. Timing the host action to firmware
readiness is an explicit HLE convenience, not a claimed electrical duration.
It is one-shot, leaves other host keys held, and validates live original code,
Thumb/SVC state and native held-key cache before releasing.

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
