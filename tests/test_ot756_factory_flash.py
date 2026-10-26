"""Independent two-slot native NOR protocol; executable neighbours stay original."""
import copy
import json

import pytest

from ot756.flash import (BASE, BANK_SIZE, SECTOR_SIZE, FACTORY_START,
    FACTORY_END, FACTORY_SLOT_SIZE, FACTORY_SECTOR, FACTORY_UNITS,
    PROGRAM_TICKS, ERASE_TICKS, NorFlash, PREVIOUS_POLICY)
from phoneemu.errors import Trap
from test_ot756_flash import synthetic_flash, unlock, program  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


def array_mode(flash, address):
    flash.write(address, 2, 0xFF)


def test_each_factory_slot_requires_its_own_actual_unlock(synthetic_flash):
    flash=synthetic_flash();first=FACTORY_START;second=first+FACTORY_SLOT_SIZE
    unlock(flash,first)
    assert flash.unlocked=={min(FACTORY_UNITS)}
    program(flash,second,0xD0D0)
    assert flash.pending is None and flash.read(second,2)==0x92
    unlock(flash,second)
    assert flash.unlocked==set(FACTORY_UNITS)
    program(flash,second,0xD0D0)
    assert flash.read(second,2)==0
    flash.advance(PROGRAM_TICKS-1)
    assert flash.read(second,2)==0
    flash.advance(1);assert flash.read(second,2)==0x80
    array_mode(flash,second);assert flash.read(second,2)==0xD0D0


@pytest.mark.parametrize('slot',(0,1))
def test_factory_erase_is_one_32k_slot_and_preserves_both_protected_neighbours(synthetic_flash,slot):
    original=bytearray([0xA5])*0x1000000
    original[FACTORY_START-BASE:FACTORY_END-BASE]=bytes(FACTORY_END-FACTORY_START)
    flash=synthetic_flash(baseline=bytes(original))
    address=FACTORY_START+slot*FACTORY_SLOT_SIZE;unlock(flash,address)
    flash.write(address,2,0x20);flash.write(address,2,0xD0)
    before=flash.protected_backing_bytes(FACTORY_START-2,FACTORY_END-FACTORY_START+4)
    flash.write(address,2,0xB0);flash.advance(ERASE_TICKS)
    assert flash.protected_backing_bytes(FACTORY_START-2,len(before))==before
    flash.write(address,2,0xD0);flash.advance(ERASE_TICKS)
    array_mode(flash,address)
    assert flash.read_array_bytes(address,FACTORY_SLOT_SIZE)==bytes([0xFF])*FACTORY_SLOT_SIZE
    other=FACTORY_START+(1-slot)*FACTORY_SLOT_SIZE
    assert flash.read_array_bytes(other,FACTORY_SLOT_SIZE)==bytes(FACTORY_SLOT_SIZE)
    assert flash.read_array_bytes(FACTORY_START-2,2)==b'\xA5\xA5'
    assert flash.read_array_bytes(FACTORY_END,2)==b'\xA5\xA5'
    assert set(flash.sectors)=={FACTORY_SECTOR}


def test_factory_program_is_durable_reset_cancels_only_unfinished_work(synthetic_flash,tmp_path):
    path=tmp_path/'factory.nv';flash=synthetic_flash(path)
    signature=FACTORY_START+FACTORY_SLOT_SIZE-2;unlock(flash,FACTORY_START)
    program(flash,signature,0xD0D0);flash.advance(PROGRAM_TICKS)
    document=json.loads(path.read_text())
    assert document['version']==2 and document['factory_slots']['size']==0x8000
    assert document['sectors'][0]['index']==FACTORY_SECTOR
    cold=synthetic_flash(path)
    assert cold.read(signature,2)==0xD0D0 and cold.unlocked==set()
    unlock(cold,FACTORY_START);program(cold,signature,0xC0C0);cold.advance(1);cold.reset()
    assert cold.pending is None and cold.read(signature,2)==0xD0D0
    assert synthetic_flash(path).read(signature,2)==0xD0D0


def test_factory_bit_rules_readonly_and_neighbour_protection(synthetic_flash):
    flash=synthetic_flash();unlock(flash,FACTORY_START)
    program(flash,FACTORY_START,0);flash.advance(PROGRAM_TICKS)
    program(flash,FACTORY_START,0xFFFF)
    assert flash.pending is None and flash.read(FACTORY_START,2)==0x90
    readonly=synthetic_flash(read_only=True);unlock(readonly,FACTORY_START)
    program(readonly,FACTORY_START,0)
    assert readonly.read(FACTORY_START,2)==0x92 and not readonly.sectors
    for address in (FACTORY_START-2,FACTORY_END):
        locked=synthetic_flash();program(locked,address,0)
        assert locked.read(address,2)==0x92 and not locked.sectors


def test_factory_restore_rejects_outside_aperture_before_mutation(synthetic_flash):
    flash=synthetic_flash();before=flash.snapshot();bad=copy.deepcopy(before)
    data=bytearray(flash._baseline[FACTORY_SECTOR*SECTOR_SIZE:(FACTORY_SECTOR+1)*SECTOR_SIZE])
    data[0]=0;bad['sectors']={FACTORY_SECTOR:bytes(data)}
    with pytest.raises(ValueError):flash.restore(bad)
    assert flash.snapshot()==before
    bad=copy.deepcopy(before);bad['unlocked']=[FACTORY_SECTOR]
    with pytest.raises(ValueError):flash.restore(bad)
    assert flash.snapshot()==before


def test_old_volume_only_durable_file_keeps_its_exact_bytes(synthetic_flash,tmp_path):
    flash=synthetic_flash();old=flash._document({0:bytes(SECTOR_SIZE)})
    old.pop('factory_slots');old.update(version=1,policy=PREVIOUS_POLICY)
    path=tmp_path/'old.nv';path.write_text(json.dumps(old))
    restored=synthetic_flash(path)
    assert restored.sectors=={0:bytes(SECTOR_SIZE)}
    assert json.loads(path.read_text())==old


def test_actual_completed_factory_program_updates_array_and_reset_view(controlled_library):
    m=controlled_library;flash=m.flash;address=FACTORY_START+0x7FFE
    flash.read_only=False  # This controlled fixture otherwise forbids every program.
    before=m.read(FACTORY_END,BANK_SIZE-(FACTORY_END-BASE))
    unlock(flash,FACTORY_START);program(flash,address,0xD0D0)
    assert m.read(address,2)==b'\xFF\xFF'
    flash.advance(PROGRAM_TICKS);array_mode(flash,address)
    assert m.read(address,2)==b'\xD0\xD0'
    assert m.read(FACTORY_END,len(before))==before
    m.flash_execute.validate_state()
    replacement=m.reset()
    try:
        assert replacement.read(address,2)==b'\xD0\xD0'
        replacement.flash_execute.validate_state()
    finally:
        from ot756.state import dispose
        dispose(replacement)
