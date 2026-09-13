"""Run the original converter's double decomposition through its Thumb wrapper.

The image is an external runtime input. Only CPU registers and isolated ABI
stack/output memory are initialized; the firmware calculates every result.
"""
import math
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE, UC_PROT_EXEC, UC_PROT_READ
from unicorn.arm_const import UC_ARM_REG_CPSR

from w5200.cpu import UnicornCPU
from w5200.loader import Firmware
from w5200.native_hooks import NativeHooks


@pytest.fixture(scope="module")
def firmware():
    path = os.environ.get("W5200_FIRMWARE")
    if not path:
        pytest.skip("Set W5200_FIRMWARE to an external runtime firmware image")
    return Firmware(path)


@pytest.mark.parametrize("backend", ["python", "native"])
@pytest.mark.parametrize("value", [
    pytest.param(0.0, id="zero"),
    pytest.param(-0.0, id="negative-zero"),
    pytest.param(1.0, id="one"),
    pytest.param(8.0, id="reported-digit-eight"),
    pytest.param(-8.0, id="negative-eight"),
    pytest.param(0.5, id="half"),
    pytest.param(123.456, id="fraction"),
    pytest.param(2.0 ** -1022, id="smallest-normal"),
    pytest.param(2.0 ** -1074, id="smallest-subnormal"),
    pytest.param(float.fromhex("0x1.fffffffffffffp1023"), id="largest-finite"),
])
def test_original_double_decomposition(firmware, backend, value):
    if backend == "native" and not NativeHooks("auto").available:
        pytest.skip("Optional native hook DLL has not been built on this host")
    code_base = firmware.base - firmware.payload_offset
    wrapper = code_base + 0x225960
    site = code_base + 0x22596E
    cpu = UnicornCPU(native_hooks=backend,
                     thumb_bx_pc_policy="word-align-scoped",
                     thumb_bx_pc_sites=[site])
    image_size = (len(firmware.data) + 4095) & ~4095
    cpu.uc.mem_map(firmware.base, image_size)
    cpu.uc.mem_write(firmware.base, firmware.data)
    cpu.uc.mem_protect(firmware.base, image_size, UC_PROT_READ | UC_PROT_EXEC)
    cpu.uc.mem_map(0x08000000, 0x2000)
    cpu.uc.mem_map(0x70000000, 0x1000)
    output, stack, sentinel = 0x08000200, 0x08001000, 0x70000000
    guard = b"\xa5" * 12
    cpu.uc.mem_write(output - 4, guard)
    bits = int.from_bytes(struct.pack(">d", value), "big")
    cpu.set_reg(0, bits >> 32)
    cpu.set_reg(1, bits & 0xFFFFFFFF)
    cpu.set_reg(2, output)
    cpu.set_reg(13, stack)
    cpu.set_reg(14, sentinel | 1)
    preserved = {register: 0x12340000 + register for register in range(4, 12)}
    for register, saved in preserved.items():
        cpu.set_reg(register, saved)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    cpu.branch(wrapper | 1)
    returned = []

    def stop_at_return(uc, address, size, user):
        returned.append(address)
        uc.emu_stop()

    cpu.uc.hook_add(UC_HOOK_CODE, stop_at_return, begin=sentinel, end=sentinel)
    for _ in range(10):
        cpu.run(1000)
        if returned:
            break
    assert returned == [sentinel], cpu.snapshot()
    assert cpu.thumb_bx_pc_branches == 1
    result_bits = (cpu.reg(0) << 32) | cpu.reg(1)
    expected_mantissa, expected_exponent = math.frexp(value)
    assert result_bits.to_bytes(8, "big") == struct.pack(">d", expected_mantissa)
    result = bytes(cpu.uc.mem_read(output - 4, 12))
    assert int.from_bytes(result[4:8], "little", signed=True) == expected_exponent
    assert result[:4] == guard[:4] and result[8:] == guard[8:]
    assert cpu.reg(13) == stack
    assert cpu.cpsr & 0x20  # The original wrapper returned to its Thumb caller.
    assert {register: cpu.reg(register) for register in preserved} == preserved
