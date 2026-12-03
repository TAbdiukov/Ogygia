# Persisted cold Home and SIM fence validation

## Checked group, 2026-11-04

The persisted-file run consumes the native filesystem and protected-record
state and reaches native no-SIM Home. The checkpoint retains the background
receive job. The verified first cold Star key has its own native player and
audio-request receipts. [Cold Home](persistent-cold-boot-evidence.md#confirmed-native-cold-home) · [Persisted cold Star](persisted-cold-star-archive.md)

## Acceptance boundaries

The post-shutdown container independently boots to the native Home checkpoint.
The language-selection container also survives a fresh boot and renders the
English Home screen. [Post-shutdown cold boot](post-shutdown-cold-home.md) · [Changed setting durability](native-menu-settings.md#confirmed-changed-setting-cold-reboot)

The V46 pending-card IRQ fence establishes the discarded native read after a
real CTIRQ1 wake while the TEST SIM reply is still pending. Response publication
has separate native ownership. [Pending-card fence](pending-sim-dma-irq-fence.md) · [TEST SIM standby](sim-native-standby.md)

The [OT-208 regression result](locked-unlocked-boot-report.md#regression-evidence)
records the combined firmware-backed test outcome.
