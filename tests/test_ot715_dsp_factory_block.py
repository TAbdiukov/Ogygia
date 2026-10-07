"""Original factory checksum failure and default-word producer; no DSP result stub."""
import pytest

from ot715.dsp_factory_block import INDEX_TABLE, OUTPUT, PACKET, PACKET_BYTES, STATE
from ot715.dsp_mailbox import DspMailbox
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.fixture
def block(abi):
    # Execute the original initializer and resource-open ABI. Only the shared
    # fixture's uninitialized resource mutex boundaries are test stand-ins.
    assert abi.call(0x03C3A5D4) == 1
    assert abi.read(STATE, 1) == b'\x01'
    abi.block_handle = int.from_bytes(abi.read(STATE + 2, 2), 'little')
    return abi


def produce(machine, *, outer=0x00016D13, stop=0x03C3A5C4):
    machine.cpu.set_reg(13, 0x00100FC0)
    machine.cpu.set_reg(14, outer)
    machine.cpu.branch(0x03C3A525)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original factory block producer finished')
        uc.emu_stop()

    hook = machine._code_hook(reached, stop)
    try:
        assert machine.run(1, quantum=20000) == 'original factory block producer finished'
    finally:
        machine.uc.hook_del(hook)


def test_original_checksum_failure_builds_native_default_words_and_header(block):
    guard = block.factory_fallback.dsp_factory_block
    produce(block)
    assert block.cpu.reg(0) == OUTPUT
    assert block.read(OUTPUT, 22) == PACKET_BYTES
    assert guard.getters == 17
    assert guard.checksum_reads == 63
    assert guard.invalid_checksums == guard.completed == 1
    assert guard.index_reads == 16 and guard.default_stores == 8
    assert not guard.active
    assert block.call(0x03C21620, block.block_handle, 0x1401, 0x00100088) == 0
    assert block.u32(0x00100088) == 64
    assert_virtual_nor_views(block)


def test_unknown_resulting_dsp_command_is_not_implicitly_accepted():
    mailbox = DspMailbox(offline=True, guard=lambda packet: True)
    for index, word in enumerate(PACKET):
        mailbox.write(mailbox.WINDOW + 4 * index, 2, word)
    with pytest.raises(Trap, match='unknown command packet'):
        mailbox.write(mailbox.HEADER, 2, len(PACKET) << 8)
    assert mailbox.published == mailbox.completed == mailbox.replies == 0


def test_other_producer_caller_cannot_receive_provisional_data(block):
    with pytest.raises(Trap, match='exact native producer'):
        produce(block, outer=0x00016D15)
    assert block.factory_fallback.dsp_factory_block.getters == 0


def test_direct_getter_cannot_receive_the_block(block):
    block.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='exact native'):
        block.call(0x03C215BC, block.block_handle, 0x1401, 0x00100084)
    assert block.read(0x00100084, 4) == b'KEEP'


@pytest.mark.parametrize('mutation', ['data', 'checksum', 'initial-getter', 'indexed-getter',
                                     'checksum-code', 'default-branch', 'header', 'indices', 'record'])
def test_changed_block_or_original_contract_is_rejected(block, mutation):
    guard = block.factory_fallback.dsp_factory_block
    address = {'data': guard.pointer, 'checksum': guard.pointer + 63,
               'initial-getter': 0x03C3A604, 'indexed-getter': 0x03C3A63E,
               'checksum-code': 0x03C3A660, 'default-branch': 0x03C3A58A,
               'header': 0x03C3A5D0, 'indices': INDEX_TABLE,
               'record': guard.record[0]}[mutation]
    original = block.read(address, 1)
    block.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='factory block1401'):
            guard.validate()
    finally:
        block.write(address, original)


def test_checksum_pointer_cannot_escape_the_sixty_four_byte_block(block):
    produce(block, stop=0x03C3A532)
    block.cpu.set_reg(0, block.cpu.reg(0) + 1)
    block.cpu.set_reg(14, 0x03C3A537)
    block.cpu.branch(0x03C3A657)
    with pytest.raises(Trap, match='checksum pointer changed'):
        block.factory_fallback.dsp_factory_block.checksum_start(None, 0x03C3A656, 2, None)
    assert block.factory_fallback.dsp_factory_block.checksum_reads == 0


def test_checksum_byte_read_cannot_cross_the_payload_boundary(block):
    produce(block, stop=0x03C3A532)
    guard = block.factory_fallback.dsp_factory_block
    block.cpu.set_reg(3, guard.pointer)
    block.cpu.set_reg(1, 63)
    block.cpu.branch(0x03C3A661)
    with pytest.raises(Trap, match='byte range'):
        guard.checksum_load(None, 0x03C3A660, 2, None)


def test_cached_initializer_state_change_is_rejected_during_checksum(block):
    produce(block, stop=0x03C3A532)
    block.write(STATE, b'\0')
    block.cpu.set_reg(14, 0x03C3A537)
    block.cpu.branch(0x03C3A657)
    with pytest.raises(Trap, match='producer context changed'):
        block.factory_fallback.dsp_factory_block.checksum_start(None, 0x03C3A656, 2, None)


def test_neighboring_unknown_field_remains_rejected(block):
    with pytest.raises(Trap, match='no typed value'):
        block.call(0x03C215BC, block.block_handle, 0x1402, 0x00100084)


def test_close_is_idempotent(block):
    guard = block.factory_fallback.dsp_factory_block
    guard.close()
    guard.close()
    assert not guard.hooks
