# Task2001 native frame fields

The model-owned [task-frame field reader](../../../src/ot756/task_frame_fields.py)
supplies only the original task2001 halfword query at15538/1553A/1553C/1553E,
LR1D303. It uses the existing opted-in source1 frame grid; it creates no time,
packet, cause, task wake or guest RAM write. Native H38 retry, stores and
formatting execute. Policy is
`ot756-task2001-native-frame-fields-from-existing-clock-v1`.

**CONFIRMED — binary and bounded contract:** native entryCC6E75 declares
stack0314FA78/3E8h. The query SP is end−50h; R10, current TCB/pool, sparse
original callers, current code/image and Thumb/SVC/gate0 must agree. The
separate queued counter/source0 owner must be idle. An old cache-mode byte is
not reopened after the native branch has selected the hardware query.

**TENTATIVE — virtual data:** for `FN=frame_clock.frames % 0x297000`, H30 is
`FN//1326`, H38 is `(FN%13)|(((FN//13)&1)<<4)|(((FN//13)&7)<<8)` and H40 is
`FN%51`. Each actual read samples the existing grid; original H38 repetition
handles a changed frame. These fields are coherent virtual inputs, not RF
reception or recovered physical phase/frequency.

`m4-task-frame-fields-focused-001` passes **12/0FAIL/0SKIP** in7.264 JUnit
seconds/8.2563425 host seconds, unchanged fingerprint
`46623c774ce241d1ce241c9cf2c25d6f7c9f13bc5e8b3d9672a00163ac74b086`:
7 new [field checks](../../../tests/test_ot756_task_frame_fields.py) and5
selected existing source0 checks. This is a selected result, not a full suite.

Restored original-reset continuation006 preserves whole FAIL1 at15538 before
this new contract. Restored007 proceeds past the native getter and then
FAILS at the separate source1 CONFIG604C read17698/LR1765F/SP3C2C8 in frame405.
Its summary SHA-256 is
`7f303f968c907648dccf05890850294569304c193204fb1826eddfff98c18a49`.
Both are diagnostic checkpoint continuations, not fresh cold boots. No new
GUI/text/LCD surface, Home, No-SIM or SIM-insertion acceptance is established.
