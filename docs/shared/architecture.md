# Shared emulator components and phone models

The W5200 runtime now uses the same reusable ARM/image/memory components that
can support another phone port. `phoneemu` contains no imports of `w5200`.
`w5200.models.lg_w5200.machine.LGW5200Machine` owns the known phone behavior and remains
the machine started by the existing CLI/session. Legacy `w5200.*` imports,
command-line options, profiles, saved data and capture names continue to work.

The LG W5200 model supports its original UI; `ot715` is a separate Alcatel OT-715
bring-up model executing native RTOS, graphics and input paths. It owns its hardware,
raw loader selection, boot contract and peripheral bindings. Samsung and Pantech
remain unimplemented. Brand names do not select a CPU, memory map or ABI.
The shared host window owns presentation and common controls. Each model supplies
its phone bindings, supported options, SIM/AT adapters and reset lifecycle.
LG device behavior is not inherited by another model through that shared shell.

Bundled `devices/<machine-id>/definition.json` files index trusted model
entrypoints, implementation authorities and evidence. The launcher reads this
versioned registry; editable host files can override only the common preference
allowlist. Memory maps and MMIO protocols remain model-owned code with focused
tests. See [device contracts](device-contracts.md) for both configuration layers
and the process for adding another phone.

## Responsibilities

| Responsibility | Shared implementation | W5200-owned selection or behavior |
|---|---|---|
| ARM/Thumb execution | `phoneemu.cpu.UnicornCPU`, `CPUModel`, `BackendCapabilities` | TI925T backend, ARM7 load behavior; instruction fingerprints in `w5200.cpu_compatibility` |
| Power-on CPU state | `phoneemu.cpu.ResetState` | `models/lg_w5200/hardware.py`; original firmware still installs its own CPSR and banked stacks |
| Image parsing | `phoneemu.firmware` BIF/raw parsers | Existing auto detection and legacy raw-base inference in `w5200.loader` |
| RAM and device windows | `phoneemu.memory.AddressSpace`, `MemoryRegion` | Sizes, permissions, poison, shared regions, NOR and MMIO locations in model hardware/profile |
| Execution/bus plumbing | `phoneemu.machine.CoreMachine` | Original bootstrap observations, RTOS scheduling, resident services, SIM/AT/network/battery and compatibility policies in the LG model |
| Host/peripheral time | `phoneemu.timing.HostTickClock` | W5200 timer callback and calibrated 650/3 Hz tick remain model settings |
| Sound output and codecs | `phoneemu.audio` PCM sink, ADPCM/SMAF codecs and interfaces | `w5200.sound.W5200SoundAdapter`, native worker and score-device lifecycle |
| Local test SIM | `phoneemu.sim_card.SimCard` identity, files and T=0 commands | LG native transport remains in `w5200.sim`; OT owns its C300 serial/IRQ8 adapter and restart controls |
| Screen capture and pixels | `phoneemu.display` descriptors, planar/RGB565 decoding | W5200 framebuffer/flush addresses, palettes and display declarations; phone host controls remain in `w5200.display` |
| Diagnostics | `phoneemu.trace`, `phoneemu.errors` | W5200 milestones and device-specific state |
| Host window and preferences | `phoneemu.window`, `phoneemu.device_definition` | Physical key mapping, optional features and model profile validation |
| Resumable save-state container | `phoneemu.savestates` | Explicit CPU/memory/device state coverage and safe model reconstruction |

```mermaid
flowchart TD
    LG[W5200 model and profile] --> CORE[CoreMachine]
    OT[OT-715 model and profile] --> CORE
    CORE --> CPU[CPUModel and ResetState]
    CORE --> IMAGE[Independent image parser]
    CORE --> RAM[AddressSpace and MemoryRegion]
    LG --> RTOS[W5200 bootstrap, RTOS and peripherals]
    LG --> SOUND[W5200 sound adapter]
    SOUND --> PCM[Shared PCM sink and codecs]
    LG --> LCD[W5200 flush bindings]
    LCD --> FRAME[Shared screen descriptors and capture]
    LG --> LGSIM[LG SIM transport]
    OT --> OTSIM[OT C300 serial and IRQ8]
    LGSIM --> CARD[Shared local test card]
    OTSIM --> CARD
```

## CPU state, frequency and limitations

Construction creates the selected CPU and applies `ResetState` **before** the
image parser is called. Reset entries set r0..r12, SP, LR, PC and optionally CPSR;
`None` preserves the fresh backend value. A CPU reset restores pristine banked
state while retaining mapped memory/hooks. Restarting the whole W5200 session
still constructs a fresh machine and executes the original bootstrap.

OT-715 selects explicit ARM7 reset state at address zero. Shared `take_exception`
enters IRQ/FIQ and synchronous exceptions using real banked LR/SPSR; the optional
native SWI/undefined vector hooks are enabled only by the OT model. LG's existing
exception behavior is unchanged. `AddressSpace.map_shared`/`map_alias` optionally
share storage between real executable mappings, while ordinary `map` retains its
existing backend allocation. Physical remap decisions belong to each board.

Parsing does not execute firmware or change CPU state. The W5200 model installs
its verified instruction-policy sites after resolving file offsets, maps the
image/devices, then selects the firmware entry. It does not pre-install the
firmware's 0xD3 CPSR, stacks, vectors or scatterload results. All scoped opcode
fingerprints belong to its model policy, rather than the shared CPU.

`CPUModel` selects the TI925T/ARMv4T or ARM926/ARMv5TEJ Unicorn backend and little
or big byte order. Actual ARM and Thumb execution is tested in both byte orders.
ARM7 unaligned-load correction and model-scoped exceptions currently support
little endian only. Unsupported combinations fail explicitly. The selected
backend is not an independent silicon-conformance implementation of every ARM7
instruction or undefined behavior.

`clock_hz` is optional nominal hardware metadata, not a conversion from host
quanta to cycles. W5200's CPU frequency is currently unknown and stays `None`.
Its calibrated 650/3 Hz OS/peripheral tick is separate. Execution remains
instruction-budget based, not cycle accurate; changing nominal metadata does
not speed up the guest. Profiles for a future model must establish CPU frequency
and interrupt/timer behavior separately.

## RAM, executable code and caches

A `MemoryRegion` declares base, exact byte size, permissions, optional initial
fill and cache policy. RAM may be data-only or executable. No model-independent
loader copies a firmware scatter table into RAM. The W5200 firmware continues
to copy and clear RAM, install vectors and execute its own RAM-resident code.
Synthetic alternate-board tests likewise copy code using guest instructions and
then execute it from RAM.

Unicorn maps pages, but the model's exact extent is enforced. Reads, writes and
instruction fetches that enter or straddle padding beyond a partial final page
trap. Region overlap, address overflow and invalid permissions are rejected.
MMIO callbacks preserve the original ARM/Thumb store width even when the backend
splits a transaction, including odd NOR halfword commands.

Only unified storage is implemented. There is no modeled instruction/data cache,
cache latency or split-cache maintenance; unknown cache policies fail instead of
being ignored. Guest stores retain the backend's executable-RAM behavior. For
explicit host debugger/code installation, `memory.write_code(address, bytes)`
also invalidates translated code. Ordinary `write` is a data operation and does
not pretend to be a CPU cache-management instruction. No static host RAM pointer
or externally mapped RAM anchor is introduced.

## Images, audio and screens

BIF start/end fields are a little-endian **file protocol**, independent of CPU
endianness. Generic raw parsing preserves every byte and requires an explicit
base; page alignment belongs to the mapper. The W5200 compatibility loader keeps
its historical first-word base inference for existing raw input/configuration.
Neither parser compiles reference C or embeds a firmware image.

Shared sound components accept PCM/tones or decode bounded SMAF/ADPCM data without
loading a phone or CPU. A phone-specific sound device drives that sink and owns
its chip protocol. W5200 retains its current native callbacks, approximate
Composer voices, repeat/stop/completion behavior and unsupported-format policy.
This is not a new complete Yamaha chip emulator; the old sound-port register
shadow is unchanged. See [audio](../devices/lg-w5200/audio.md) for the explicit device/output split.

Shared screen descriptors carry independent dimensions, buffer addresses and
pixel formats. The current W5200 planar main/secondary screens are unchanged;
other descriptors can use alternate dimensions, optional screens and RGB565.
Capture does not know firmware flush addresses. A model supplies the observer or
hardware event that triggers it. See [screen formats](display-core.md).

## Starting a new model

A model composes these real components; it does not inherit the W5200 ABI:

```python
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.trace import Trace

# Illustrative board addresses, not a claim about a particular handset.
trace = Trace("artifacts/devices/candidate-board/latest")
core = CoreMachine(CPUModel("ARM926", endianness="little", clock_hz=None),
                   reset_state=ResetState(), trace=trace)
image = core.load_image("external.raw", format="raw", base=0x00100000)
core.map_image(permissions="rx")
core.memory.map(MemoryRegion(0x20000000, 0x10000, "work RAM", "rwx", 0))
core.cpu.branch(image.base)  # A real model must establish its own reset entry.
try:
    result = core.run(10, quantum=1000)
finally:
    trace.close()
```

Replace the illustrative choices with verified CPU/reset, image and memory data.
Attach the model's device windows with `map_device`, its sound device to a shared
PCM sink, and its screen descriptors to capture. Own the model's interrupts,
scheduler and firmware hooks in that model; override the bounded bare-machine
loop only when those requirements are understood. Keep unsupported operations
explicit, and retain external-firmware regression tests for each model.

## Validation

Shared-core tests execute a non-LG raw program with all `w5200` imports blocked.
They cover reset observed inside the parser, guest-written executable RAM,
self-modifying code, host translated-code invalidation, both endian memory/device
transactions, data-only RAM, exact bounds and invalid cache configurations.
Separate image, CPU, PCM and screen tests enforce their dependency boundaries.
The existing real-firmware suite remains the behavioral oracle for W5200,
including bootstrap/vector assertions, RTOS, both displays, key events, NVRAM,
SIM, AT, language/Names/Converter/ringtone regressions and Composer playback.
