"""Runtime-verified instruction exceptions for the W5200 firmware.

The shared CPU owns instruction semantics. These byte signatures only authorize
narrow exceptions at addresses supplied by the W5200 model after image parsing.
"""
from unicorn import UcError


class W5200InstructionPolicy:
    """Validate packed NOR copies and the original software-double thunk."""

    def validate_halfword(self, cpu, pending):
        pc, address, opcode = pending["pc"], pending["address"], pending["opcode"]
        head = opcode == 0x11D210B0
        if pending["cpsr"] & 0x20 or (not head and opcode & 0xFFF00FFF != 0xE1D000B0):
            cpu._alignment_trap(pending, "scoped policy requires ARM LDRH Rd,[Rn] without writeback")
        rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
        if rn == 15 or rd == 15 or rn == rd or address != cpu.reg(rn):
            cpu._alignment_trap(pending, "scoped LDRH has unsupported base/destination operands")
        if not any(base <= address and address + 2 <= base + size
                   for base, size in cpu.halfword_ram_ranges):
            cpu._alignment_trap(pending, "scoped halfword source is outside explicitly allowed RAM")
        if head:
            # Odd destination in the same packed NOR writer: the original
            # conditional path retains only the source low byte, shifts it
            # into the high position and fills the other byte with 0xFF.
            expected_head = (0xE3100001, 0x0A000012, 0xE3540002, 0x11D210B0,
                0xE2400001, 0xE24EE001, 0x1A000005, 0xE1DE10B0,
                0xE1A0C401, 0xE2011CFF, 0xE18C1441, 0xE1A01801,
                0xE1A01821, 0xE1891401, 0xE2433001, 0xE1A03803,
                0xE1A01801, 0xE1A01821, 0xE1A03823, 0xE2822001, 0xEA000014)
            try:
                code = bytes(cpu.uc.mem_read(pc - 12, 4 * len(expected_head)))
                actual = tuple(int.from_bytes(code[i:i + 4], "little")
                               for i in range(0, len(code), 4))
            except UcError as error:
                cpu._alignment_trap(pending, f"cannot verify packed-byte head instructions: {error}")
            if (actual != expected_head or not cpu.reg(0) & 1 or cpu.reg(4) == 2
                    or cpu.reg(9) != 0xFF or pending["cpsr"] & 0x40000000):
                cpu._alignment_trap(pending, "configured site does not match the evidenced packed-byte head")
        else:
            try:
                tail = bytes(cpu.uc.mem_read(pc + 4, 32))
                words = [int.from_bytes(tail[i:i + 4], "little") for i in range(0, 32, 4)]
            except UcError as error:
                cpu._alignment_trap(pending, f"cannot verify packed-byte repair instructions: {error}")
            scratch = (words[2] >> 12) & 15
            mask_register = (words[4] >> 16) & 15
            expected = [
                0xE3100001 | (rn << 16),                    # TST Rn,#1
                0x0A000005,                                # BEQ past the repair sequence
                0xE20000FF | (rd << 16) | (scratch << 12),  # AND scratch,Rd,#255
                0xE5D00001 | (rn << 16) | (rd << 12),      # LDRB Rd,[Rn,#1]
                0xE0000400 | (mask_register << 16) | (rd << 12) | rd,
                0xE1800000 | (scratch << 16) | (rd << 12) | rd,
                0xE1A00800 | (rd << 12) | rd,              # MOV Rd,Rd,LSL #16
                0xE1A00820 | (rd << 12) | rd,              # MOV Rd,Rd,LSR #16
            ]
            if words != expected or scratch in {rn, rd, 15} or mask_register in {rn, rd, scratch, 15} or cpu.reg(mask_register) != 0xFF00:
                cpu._alignment_trap(pending, "configured site does not match the evidenced packed-byte repair")
        return "odd-destination-head" if head else "source-byte-repair"

    def validate_thumb_bx_pc(self, cpu, pending, reject):
        pc = pending["pc"]
        # PUSH {r2,lr}; BL site; POP r3; STR r2,[r3]; POP r3; BX r3; BX pc.
        wrapper = (0xB504, 0xF000, 0xF804, 0xBC08, 0x601A, 0xBC08, 0x4718, 0x4778)
        # Original ARM entry: zero handling, exponent extraction and normalization.
        body = (0xE1B00080, 0x03310000, 0x01A00060, 0x03A02000,
                0x012FFF1E, 0xE1A02AA0, 0xE1C00A82, 0xE1A00060,
                0xE3320000, 0xE2422C03, 0xE24220FE, 0x0A000006)
        expected = b"".join(word.to_bytes(2, "little") for word in wrapper)
        expected += b"".join(word.to_bytes(4, "little") for word in body)
        try:
            actual = bytes(cpu.uc.mem_read(pc - 14, len(expected)))
        except UcError as error:
            reject(f"cannot read interworking thunk: {error}")
        if actual != expected:
            reject("configured site does not match the evidenced interworking thunk")
