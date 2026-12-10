# Native UI key observation

`UIKeyObserver` passively observes `03DF0E86`, immediately after original
firmware translates a received logical key and stores it at `030AB0B0`.
It never injects a packet, changes a register or queue, or replaces a handler.
The OT compatibility profile installs it; LG has no dependency on it.

**CONFIRMED from the external binary:** matrix select decodes to logical18,
which the UI translates to13; matrix down decodes to logical13, translated
to17. These values are decimal. Native `03C32028` first filters subscribers
and sends a20-byte press packet with event1680, the logical key at+10 and
type8 at+11. The UI receive loop calls `03DF0DFE` at `03DC391C`; original
`03DF0E78..03DF0E84` reads, translates and commits the key.

Before recording `MILESTONE_FIRST_UI_KEY_EVENT`, the observer requires:

- The supported external image's reported and computed SHA256, and unchanged
  live consumer, translation code/tables and UI receiver bytes.
- Thumb/SVC execution at the verified instruction boundary, the recorded UI
  task entry `03DF07DD`/handle7, matching current TCB and stack metadata,
  and native saved caller return `03DC3921`.
- A bounded RAM packet of length20, event1680/type8, select or down, and
  matching native event kind, translated register and committed key cache.

Other keys, releases, changed code and unmatched contexts continue without
a milestone or trap. The optional `keypad` trace records `ui_key_consumed`
and the first occurrence of each unmatched reason. Snapshot counters record
validated observations. `close()` removes the observer's owned hook.

The first-key milestone appears in the diagnostic trace and summary file.

This milestone proves that original UI firmware consumed a key. It does not
prove a menu response: native input policy can still suppress an action.
Actual callback return at `03DF10A0`, view changes and subsequent frames are
separate evidence for navigation. No physical threshold, input timing or
keypad behavior is inferred by this observer.

`tests/test_ot715_ui_keys.py` executes the original consumer and translation
for both keys under Python and automatic backend hooks, and covers negative
contexts, unknown keys/releases, unsupported images, passive guest-state
behavior and hook cleanup. Firmware-dependent cases skip unless
`OT715_FIRMWARE` points to the external image. The focused external run passed
63 tests; this is not a full-boot or interactive-menu claim.
