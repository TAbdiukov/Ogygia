"""Stateful card protocol tests independent of the supplied firmware."""
import pytest
from w5200.sim import SimCard,bcd_digits
from w5200.config import load_config
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME, SimCard as SharedSimCard
from ot715.profile import OT715Profile


def card(**overrides):
    config=load_config()['sim'];config.update(inserted=True);config.update(overrides)
    return SimCard(config)


def select(c,fid):
    return c.command(bytes.fromhex('a0a4000002'),fid.to_bytes(2,'big'))


def test_shared_lg_and_ot_operator_defaults_and_provider_file_are_consistent():
    assert SimCard is SharedSimCard
    assert load_config()['sim']['operator_name'] == DEFAULT_OPERATOR_NAME
    assert OT715Profile().sim_operator_name == DEFAULT_OPERATOR_NAME
    shared = SharedSimCard({'inserted': True})
    configured = card()
    expected = b'\x00' + DEFAULT_OPERATOR_NAME.encode('ascii').ljust(16, b'\xff')
    for sim in (shared, configured):
        assert sim.operator_name == DEFAULT_OPERATOR_NAME
        assert sim.files[0x6F46] == expected


def test_atr_only_after_inserted_reset_and_no_stale_bytes_on_remove():
    c=card(inserted=False);c.reset();assert not c.rx
    c.set_inserted(True);assert not c.rx
    c.reset();assert bytes(c.rx)==bytes.fromhex('3b00')
    c.transmit(0xa0);c.set_inserted(False)
    assert not c.rx and not c.header


def test_t0_procedure_bytes_and_operator_readback():
    c=card(operator_name='Test Mobile')
    for b in bytes.fromhex('a0a4000002'):c.transmit(b)
    assert bytes(c.rx)==bytes.fromhex('a4');c.rx.clear()
    for b in bytes.fromhex('6f46'):c.transmit(b)
    assert bytes(c.rx)==bytes.fromhex('9f0f');c.rx.clear()
    for b in bytes.fromhex('a0c000000f'):c.transmit(b)
    response=bytes(c.rx);c.rx.clear()
    assert response[0]==0xc0 and response[-2:]==bytes.fromhex('9000')
    assert response[3:5]==bytes.fromhex('0011')
    for b in bytes.fromhex('a0b0000011'):c.transmit(b)
    assert bytes(c.rx)==b'\xb0\x00Test Mobile'+b'\xff'*5+b'\x90\x00'


def test_files_are_stateful_and_record_boundaries_enforced():
    c=card();select(c,0x6f3a)
    payload=b'Alice'.ljust(28,b'\xff')
    assert c.command(bytes.fromhex('a0dc01041c'),payload)==b'\x90\x00'
    assert c.command(bytes.fromhex('a0b201041c'))==payload+b'\x90\x00'
    assert c.command(bytes.fromhex('a0b206041c'))==b'\x94\x02'
    assert c.command(bytes.fromhex('a0b201041b'))==b'\x67\x00'
    select(c,0x6f3c)
    assert c.command(bytes.fromhex('a0b20104b0'))==b'\x00'+b'\xff'*175+b'\x90\x00'


def test_pin_retries_lock_and_reset_are_stateful():
    c=card(pin_required=True);select(c,0x6f07)
    assert c.command(bytes.fromhex('a0b0000009'))==b'\x98\x04'
    wrong=b'0000'+b'\xff'*4
    for _ in range(3):assert c.command(bytes.fromhex('a020000108'),wrong)==b'\x98\x04'
    assert c.command(bytes.fromhex('a020000108'),b'1234'+b'\xff'*4)==b'\x98\x40'
    c.reset();assert c.retries==0 and not c.pin_verified


def test_correct_pin_unblocks_reads_but_is_not_a_network_credential():
    c=card(pin_required=True);select(c,0x6f07)
    assert c.command(bytes.fromhex('a020000108'),b'1234'+b'\xff'*4)==b'\x90\x00'
    assert len(c.command(bytes.fromhex('a0b0000009')))==11
    assert c.command(bytes.fromhex('a088000010'),bytes(16))==b'\x6d\x00'
    c.reset();assert not c.pin_verified


def test_invalidation_is_visible_and_rehabilitation_restores_read():
    c=card();select(c,0x6f07)
    assert c.command(bytes.fromhex('a004000000'))==b'\x90\x00'
    assert c.file_status(0x6f07)[11]==0
    assert c.command(bytes.fromhex('a0b0000009'))==b'\x98\x10'
    assert c.command(bytes.fromhex('a044000000'))==b'\x90\x00'
    assert c.file_status(0x6f07)[11]==1


def test_unknown_files_and_instructions_have_explicit_errors():
    c=card()
    assert select(c,0x6fff)==b'\x94\x04'
    assert c.command(bytes.fromhex('a0ff000000'))==b'\x6d\x00'
    assert c.command(bytes.fromhex('00a4000002'),bytes.fromhex('3f00'))==b'\x6e\x00'


def test_subscriber_encoding_and_advertised_provider_service():
    c=card()
    assert c.files[0x6f07].hex()=='080910101032547698'
    assert c.files[0x2fe2]==bcd_digits('89010000000000000001')
    assert c.files[0x6f38][4]&3==3
    assert c.file_status(0x7f20)[13]&0x80


@pytest.mark.parametrize('overrides',[{'operator_name':''},{'operator_name':'x'*17},{'imsi':'123'},{'iccid':'abc'},{'pin':'x123'}])
def test_bad_sim_configuration_is_rejected(overrides):
    with pytest.raises(ValueError):card(**overrides)
