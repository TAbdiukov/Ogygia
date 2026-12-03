# OT-756 startup and regression evidence index

The startup capture series establishes several bounded firmware interactions.
The accepted Home, SIM and durable-language results have their own records.
[Compatibility status](OT756_STATUS.md)

<a id="latest-native-limit"></a>

## Native startup interactions

<a id="selected-validation-with-separate-closures"></a>

The selected continuations establish native queued and deadline timer
programming, caller-owned task fields, mailbox publication, the bounded
task1008 ReceiveError tail, and public logger output. The native timestamp
at the old mode80 boundary belonged to the task1008 error logger. A later
run records matching primary and ring counter pairs at frame 406.
[Timer and IRQ proof](queued-timer.md#mixed-timer-ack-provenance) · [Task fields](startup-task-config.md) · [Mailbox publication](dsp-mailbox.md) · [Serial tail](serial-evidence.md#task1008-finite-e0-tail-extension) · [Logger proof](error-log-timestamp.md)

The native CP14 observations establish the guarded marker writes and finite
task5001 stream. They distinguish a coprocessor transfer trap from a native
RTOS task error. [CP14 evidence](debug-channel.md)

## Diagnostic persistence procedure and limits

Complete diagnostic states preserve their captured profile and original
reset lineage. The ordinary loader validates an archive before adoption.
Durable settings require their own NOR-only reset. [Saved boot evidence](saved-boot-progress.md) · [Language cold restart](settings-evidence.md)

<a id="one-requested-full-suite-gate"></a>

## Regression and rerun scope

The earlier repository gate had failures and incomplete full-suite attempts.
The isolated Composer rerun passed with its own result. The Composer evidence
records the deterministic budget and watchdog verification. The complete
OT-756 regression at source revision `c0f97ec` has its own final record.
[LG Composer validation](../lg-w5200/composer-audio.md) · [OT-756 firmware regression](validation.md)
