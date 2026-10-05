# OT715 executable NOR bus integration

`FlashBus` exposes one committed NOR array through the physical image and its
executable aliases. Original guest loads and stores still execute. A mapped
Unicorn store cannot be cancelled from its write callback, so command bytes can
briefly enter the mapped backing. Status reads likewise need a temporary data
overlay. Neither kind of temporary byte becomes a persistent NOR change.

The adapter installs an OT715-only instruction observer before guest execution.
When a transaction has queued a repair, this observer restores committed bytes
at the next actual instruction and invalidates affected executable views. It
does not predict that instruction from `PC + 2` or `PC + 4`: an ARM load can write
PC directly. Installing the observer ahead of translation also avoids adding a
hook partway through an already translated block. With no repair pending, the
observer only checks the empty list. This adds one callback per OT715 instruction;
LG W5200 does not instantiate this adapter and gains no such observer.

The machine also calls `restore()` in its run-loop `finally` block. This handles
a command or status load that ends exactly at a quantum boundary, as well as
rejected commands and stopped runs. In a standalone poll-budget harness, NOR
completion during a data-read callback updates backing bytes but defers
translated-code invalidation until the instruction boundary; invalidating
within the memory transaction can interfere with the loaded value. The actual
OT machine retains its bounded-read fallback by default until physical latency
and native startup audio are established. The explicit `nor_deadline_clock=true`
profile experiment selects deadline-only completion. Its guarded observer
yields only after a proved original busy load commits,
letting independent board time advance the pending operation. The full
start/wait/state contract is in [NOR lifecycle](ot715-flash.md#autonomous-completion-and-original-post-load-waits).

Synthetic original-instruction regressions cover halfword commands through both
aliases, status poll count and widths, completion visibility, rejected stores,
quantum-boundary repair, ARM7 unaligned reads, executable ROM following a data
overlay, and persistence containing only committed changes. A direct
`LDR pc,[r0]` status load checks that both views have already been restored at its
nonsequential target. This is a backend integration policy, not evidence for an
electrical flash controller or an additional firmware HLE path.
