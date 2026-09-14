"""Model-selected hardware/reset state, separate from firmware execution.

The CPU frequency is not established by current evidence. The 650/3 Hz native
timer is a peripheral/OS tick, not an ARM clock. Shared RAM is executable where
mapped x; only the guest bootstrap performs scatterload and vector installation.
"""
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.memory import MemoryRegion

MODEL_ID = 'lg-w5200'


def cpu_model(config):
    return CPUModel(backend_model=config['cpu']['model'], endianness='little', clock_hz=None)


def reset_state(config):
    # Preserve fresh privileged backend state; the original code installs D3.
    return ResetState()


def memory_regions(config, image):
    memory = config['memory']
    regions = []
    if config['mmio']['null_text_store'] or config['mmio']['null_ringtone_store']:
        regions.append(MemoryRegion(0, 4096,
            'scoped low-bus write sink; historical decoder UNKNOWN', 'w'))
    regions.extend([
        MemoryRegion(image.base, len(image.data), 'runtime image with command-store restoration',
                     memory['image_permissions']),
        MemoryRegion(memory['sram_base'], memory['sram_size'], 'provisional SRAM STRONG INFERENCE',
                     memory['sram_permissions'], memory['poison']),
        MemoryRegion(memory['ram_base'], memory['ram_size'], 'main RAM',
                     memory['ram_permissions'], memory['poison']),
    ])
    regions.extend(MemoryRegion(base, size, 'shared RAM with page padding', 'rwx', memory['poison'])
                   for base, size in memory['shared'])
    regions.extend([
        MemoryRegion(memory['hle_base'], memory['hle_size'], 'synthetic HLE aperture', 'rwx', 0),
        MemoryRegion(0xfffe0000, 0x20000, 'resident ABI interception', 'rx'),
    ])
    return tuple(regions)
