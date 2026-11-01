"""Passive PATCH1 configuration retention, never DSP execution/completion.

MT6223 Table5 identifies80310000 as DSP Patch Unit1. Native bootstrap clears
65 word-spaced locations; native1D3270 writes sixteen descriptors as zero-
extended W32 data, and native1978DC updates four with H16 data and a303
enable-bit mask. SHARE1/2 and DSP command mailboxes are
separate, unowned devices. No status is cleared or synthesized here.
"""
from phoneemu.errors import Trap


BASE = 0x80310000
CLEAR_ADDRESSES = frozenset(range(BASE, BASE + 0x104, 4))
DESCRIPTORS = frozenset(range(BASE, BASE + 0x100, 4))
CONTROL = BASE + 0x100
CONFIGURATION = DESCRIPTORS | {CONTROL}
ENABLE_MASK = 0x303


class DSPPatchConfiguration:
    def __init__(self, backing_dict):
        if not isinstance(backing_dict, dict):
            raise ValueError('DSP patch configuration requires a shared backing dictionary')
        self.backing = backing_dict
        self.word_clears = 0
        self.word_writes = 0
        self.halfword_writes = 0

    @staticmethod
    def _known(address):
        return type(address) is int and address in CLEAR_ADDRESSES

    def _word(self, address):
        if address not in self.backing:
            raise Trap(f'OT208 DSP patch configuration has no prior native write: {address:#010x}')
        value = self.backing[address]
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise Trap(f'Invalid retained OT208 DSP patch word: {address:#010x}, value={value!r}')
        return value

    def read_override(self, address, width):
        if not self._known(address):
            return None
        if address not in CONFIGURATION:
            raise Trap(f'Unsupported reserved OT208 DSP patch read: {address:#010x}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported OT208 DSP patch read width: {address:#010x}, width={width!r}')
        # Retained configuration is not a DSP response. In particular the
        # enable word never auto-clears to impersonate completion.
        return self._word(address) & 0xFFFF

    def write_override(self, address, width, value):
        if not self._known(address):
            return False
        if type(width) is int and width == 4 and type(value) is int and value == 0:
            self.backing[address] = 0
            self.word_clears += 1
            self.word_writes += 1
            return True
        if (address in DESCRIPTORS and type(width) is int and width == 4
                and type(value) is int and 0 <= value <= 0xFFFF):
            # Native1D3270/3276/3280/3286 STR zero-extended source halfwords.
            self.backing[address] = value
            self.word_writes += 1
            return True
        if address not in CONFIGURATION:
            raise Trap(f'Unsupported reserved OT208 DSP patch write: {address:#010x}, width={width!r}, value={value!r}')
        if type(width) is not int or width != 2 or type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap(f'Unsupported OT208 DSP patch write: {address:#010x}, width={width!r}, value={value!r}')
        if address == CONTROL and value & ~ENABLE_MASK:
            raise Trap(f'Unsupported OT208 DSP patch enable bits: value={value:#x}')
        previous = self._word(address)
        self.backing[address] = (previous & 0xFFFF0000) | value
        self.halfword_writes += 1
        return True

    def snapshot(self):
        return dict(policy='passive exact-width PATCH1 configuration retention only',
                    word_zero_clears=self.word_clears, word_writes=self.word_writes,
                    halfword_writes=self.halfword_writes,
                    words={f'{address:08x}': self.backing[address]
                           for address in sorted(CONFIGURATION) if address in self.backing},
                    control_enable_mask=ENABLE_MASK,
                    reserved_reads='unsupported', dsp_execution='UNKNOWN',
                    boot_mailbox_response_and_completion='unsupported; no automatic changes')
