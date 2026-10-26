"""Portable factory-slot deltas retain protected holes and native-reset import."""
from copy import deepcopy

import pytest

from phoneemu import nvram
from ot756.flash import (BASE,BANK_SIZE,VOLUME_END,SECTOR_SIZE,FACTORY_START,
                         FACTORY_END,FACTORY_SECTOR,PROGRAM_TICKS)
from test_nvram import machine_at,rewrite
from test_ot756_machine import firmware  # noqa:F401


def test_portable_factory_delta_round_trip_keeps_whole_bank_geometry(tmp_path):
    m=machine_at(tmp_path,'alcatel-ot756');start=FACTORY_SECTOR*SECTOR_SIZE
    sector=bytearray(m.flash._baseline[start:start+SECTOR_SIZE])
    for address in(FACTORY_START,FACTORY_END-1):sector[address-BASE-start]^=0xFF
    m.flash.sectors[FACTORY_SECTOR]=bytes(sector)
    path=nvram.export_nvram(m,tmp_path/'factory.ppnv');bundle=nvram.read_nvram(m,path)
    assert len(bundle.data)==BANK_SIZE
    assert bundle.data[start:start+SECTOR_SIZE]==bytes(sector)
    assert not m.flash.path.exists()


@pytest.mark.parametrize('address',(VOLUME_END,FACTORY_START-1,FACTORY_END,0x02FFF844,BASE+BANK_SIZE-1))
def test_portable_factory_import_rejects_every_protected_edge(tmp_path,address):
    m=machine_at(tmp_path,'alcatel-ot756');path=nvram.export_nvram(m,tmp_path/'factory.ppnv')
    rewrite(path,payload=nvram._HEADER.pack(address-BASE,1)+b'\0')
    before=deepcopy(m.flash.sectors)
    with pytest.raises(ValueError,match='protected'):nvram.read_nvram(m,path)
    assert m.flash.sectors==before and not m.flash.path.exists()


@pytest.mark.parametrize('address',(FACTORY_START-1,FACTORY_END))
def test_export_rejects_factory_container_changes_outside_the_aperture(tmp_path,address):
    m=machine_at(tmp_path,'alcatel-ot756');start=FACTORY_SECTOR*SECTOR_SIZE
    sector=bytearray(m.flash._baseline[start:start+SECTOR_SIZE]);sector[address-BASE-start]^=1
    m.flash.sectors[FACTORY_SECTOR]=bytes(sector)
    with pytest.raises(ValueError,match='sector'):nvram.export_nvram(m,tmp_path/'invalid.ppnv')


def test_portable_factory_import_and_reset_refresh_the_live_array(factory_phone,tmp_path):
    from ot756 import state
    from ot756.session import restart_with_nvram
    m=factory_phone;target=FACTORY_START
    for value in(0x60,0xD0,0xFF,0x40,0):m.flash.write(target,2,value)
    m.flash.advance(PROGRAM_TICKS);m.flash.write(target,2,0xFF)
    path=nvram.export_nvram(m,tmp_path/'factory.ppnv');bundle=nvram.read_nvram(m,path)
    original_cpu=m.cpu.snapshot();original_flash=m.flash.snapshot()
    imported=restart_with_nvram(m,bundle)
    try:
        assert imported.cpu.reg(15)==0 and imported.quanta==0
        assert imported.flash._array(target,2)==b'\0\0' and imported.read(target,2)==b'\0\0'
        imported.flash_execute.assert_clean()
        assert imported.flash.sectors.keys()=={FACTORY_SECTOR}
        reset=restart_with_nvram(imported)
        try:
            assert not reset.flash.sectors
            assert reset.read(target,2)==reset.flash._array(target,2)==m.flash._baseline[target-BASE:target-BASE+2]
            reset.flash_execute.assert_clean()
        finally:state.dispose(reset)
        assert m.cpu.snapshot()==original_cpu and m.flash.snapshot()==original_flash
    finally:state.dispose(imported)


from test_ot756_factory_state import factory_phone  # noqa:E402,F401
