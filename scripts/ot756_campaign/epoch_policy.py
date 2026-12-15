"""Host scheduler choices shared by the OT-756 receive audits."""

from dataclasses import replace

from ot756.profile import RUNTIME_DEFAULTS


EPOCH_POLICIES = ("checkpoint", "runtime-default")
CHECKPOINT_WORK = (10_000, 32)


def lineage(epoch_policy, work, fast_nor):
    if epoch_policy == "legacy-yields" and work == CHECKPOINT_WORK:
        return "L2" if fast_nor else "L1"
    if epoch_policy == "instruction-budget" and work == (2_000, 4) and not fast_nor:
        return "L3"
    return "outside L1–L3"


def select_epoch_policy(profile, selection):
    """Return the continuation profile and its instruction/tick allowances."""
    if selection == "checkpoint":
        return profile, CHECKPOINT_WORK
    if selection != "runtime-default":
        raise ValueError(f"Unknown receive epoch policy {selection}")
    runtime = replace(
        profile, virtual_epoch_policy=RUNTIME_DEFAULTS["virtual_epoch_policy"],
        quantum=RUNTIME_DEFAULTS["quantum"],
        counter_ticks_per_opportunity=RUNTIME_DEFAULTS["counter_ticks_per_opportunity"],
    )
    # Keep the checkpoint's clock grid, existing deadlines and peripheral policies.
    return runtime, (runtime.quantum, runtime.counter_ticks_per_opportunity)
