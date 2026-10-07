"""Original factory checksum, protected virtual ARRAY, and fresh state proof."""
import struct

import pytest

from ot715 import state
from ot715.factory_resources import ERASED_TAIL_BASE, SYNTHETIC_BASE, SYNTHETIC_SIZE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import abi, firmware, assert_virtual_nor_views  # noqa: F401


def test_native_checksum_validates_the_complete_nonempty_linked_virtual_directory(abi):
    base, data = abi.factory_fallback.expected_factory_overlay()
    length, magic, checksum = struct.unpack_from('<IHH',data,8)
    assert base == ERASED_TAIL_BASE and 0 < length <= SYNTHETIC_SIZE
    assert length == sum(row['size'] for row in abi.factory_fallback.records)
    assert magic == 0xAA55 and checksum == (~sum(data[20:20+length]))&0xFFFF
    assert abi.u32(0x03BEFF30) == SYNTHETIC_BASE
    last = abi.factory_fallback.records[-1]
    assert abi.u32(last['node']) == 0x03C00A14
    seen = []
    def before_store(uc,address,size,user): seen.append(abi.cpu.reg(0))
    hook = abi._code_hook(before_store,0x03C1C3B2)
    try: abi.call(0x03C1C390,quantum=100000)
    finally: abi.uc.hook_del(hook)
    assert seen == [1] and abi.read(0x030808E7,1) == b'\1'
    assert_virtual_nor_views(abi)


def test_invalid_magic_keeps_the_original_native_validity_failure(abi):
    abi.write(ERASED_TAIL_BASE+12,b'\0\0')
    abi.call(0x03C1C390)
    assert abi.read(0x030808E7,1) == b'\0'


@pytest.mark.parametrize('mutation',['length-zero','length-overflow','checksum','payload',
    'indices','metadata','fields','analog-values','records','owned'])
def test_joint_saved_factory_caches_cannot_redefine_current_calibration(abi,mutation):
    f = abi.factory_fallback
    if mutation.startswith('length'):
        value = 0 if mutation == 'length-zero' else SYNTHETIC_SIZE+1
        abi.w32(ERASED_TAIL_BASE+8,value)
    elif mutation in ('checksum','payload'):
        address = ERASED_TAIL_BASE+14 if mutation == 'checksum' else SYNTHETIC_BASE+20
        abi.write(address,bytes((abi.read(address,1)[0]^1,)))
    elif mutation == 'indices':
        row = list(f._indices[0x11]); row[1] += 1; f._indices[0x11] = tuple(row)
    elif mutation == 'metadata':
        address,data = f._metadata_guards[0x11]
        f._metadata_guards[0x11] = (address,data[:-1]+bytes((data[-1]^1,)))
    elif mutation == 'fields': f._allowed_fields[0x11][0x1E] = b'\x1a'
    elif mutation == 'analog-values': f._analog_values[0x1E] = b'\x1a'
    elif mutation == 'records': f.records[0]['count'] = True
    else: f._owned = {}
    # Saved expected bytes may be jointly forged; fresh policy must still win.
    f._runtime_guards[0] = (ERASED_TAIL_BASE,abi.read(ERASED_TAIL_BASE,0x2000))
    before = abi.cpu.snapshot(),abi.read(0x03000000,0x100000)
    with pytest.raises(Trap): f.validate_factory_overlay()
    assert before == (abi.cpu.snapshot(),abi.read(0x03000000,0x100000))


@pytest.mark.parametrize('mutation',['pc','lr','source','remaining','code'])
def test_opaque_integrity_scan_exception_does_not_grant_a_semantic_consumer(abi,mutation):
    f = abi.factory_fallback
    pointer,_ = f.analog_fields[0x6C]
    length = struct.unpack_from('<I',f.expected_factory_overlay()[1],8)[0]
    for reg,value in ((1,SYNTHETIC_BASE+length-pointer),(2,pointer),
                       (4,ERASED_TAIL_BASE),(5,0x030808E7),(6,0),(14,0x03C1C3AB)):
        abi.cpu.set_reg(reg,value)
    abi.cpu.branch(0x03C13B35)
    assert f.checksum_read_allowed(pointer,1)
    if mutation == 'code': abi.write(0x03C13B2A,b'\0')
    else:
        register = {'pc':15,'lr':14,'source':2,'remaining':1}[mutation]
        abi.cpu.set_reg(register,abi.cpu.reg(register)+2)
    if mutation == 'code':
        with pytest.raises(Trap): f.checksum_read_allowed(pointer,1)
    else: assert not f.checksum_read_allowed(pointer,1)
    assert not f.checksum_read_allowed(pointer,2)


def test_joint_archived_overlay_and_expected_bytes_reject_without_changing_live_phone(firmware,tmp_path):
    m = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'playback':False})
    try:
        f,b = m.factory_fallback,m.flash_bus
        address,good = f.expected_factory_overlay()
        changed = bytearray(good); changed[14] ^= 1; changed = bytes(changed)
        f._runtime_guards[0] = (address,changed)
        b._array_overlays = ((address,changed),)
        b._sync(address,changed)
        path = tmp_path/'joint-forged-calibration.ppst'
        save_state(m,path)
        f._runtime_guards[0] = (address,good)
        b._array_overlays = ((address,good),)
        b._sync(address,good)
        before = m.cpu.snapshot(),m.read(0x03000000,0x200000),bytes(m.flash.data),m.host_audio.snapshot()
        with pytest.raises((ValueError,Trap),match='factory|overlay'):
            load_state(m,path)
        assert before == (m.cpu.snapshot(),m.read(0x03000000,0x200000),bytes(m.flash.data),m.host_audio.snapshot())
        assert_virtual_nor_views(m)
    finally: state.dispose(m)


@pytest.mark.parametrize('alias',[False,True])
def test_real_phone_factory_tail_is_read_only_data_in_each_native_view(firmware,tmp_path,alias):
    m = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'playback':False})
    try:
        address = (0x035FE014 if alias else SYNTHETIC_BASE)
        before = m.read(address,16),bytes(m.flash.data)
        m.write(0x030FF000,(0xE1C010B0).to_bytes(4,'little'))  # Fixture STRH.
        m.cpu.set_reg(0,address)
        m.cpu.set_reg(1,0)
        m.cpu.branch(0x030FF000)
        with pytest.raises(Trap,match='virtual factory ARRAY'):
            m.run(1,quantum=2)
        assert before == (m.read(address,16),bytes(m.flash.data))
        m.cpu.branch(address|1)
        with pytest.raises(Trap,match='data, not executable'):
            m.run(1,quantum=2)
        assert_virtual_nor_views(m)
    finally: state.dispose(m)


def test_strict_phone_preserves_erased_header_and_native_invalid_calibration(firmware,tmp_path):
    m = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False,factory_resource_fallback=False),
        audio_config={'playback':False})
    try:
        assert m.flash_bus._array_overlays == () and m.virtual_battery is None
        assert m.read(ERASED_TAIL_BASE,0x2000) == b'\xff'*0x2000
        assert bytes(m.flash.data) == m.firmware.data
        assert m.read(0x03200000,0x400000) == m.firmware.data[0x200000:]
    finally: state.dispose(m)


def test_mapped_view_helper_rejects_joint_protected_nor_change_but_allows_storage_delta(firmware,tmp_path):
    m = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'playback':False})
    try:
        original = bytes(m.flash.data)
        m.flash.data[0x100] ^= 1  # Declared writable native-storage extent.
        m.flash_bus._sync(m.flash.base+0x100,bytes(m.flash.data[0x100:0x101]))
        assert_virtual_nor_views(m)
        m.flash.data[0x200000] ^= 1  # Protected original code/resource extent.
        m.flash_bus._sync(m.flash.base+0x200000,bytes(m.flash.data[0x200000:0x200001]))
        with pytest.raises(AssertionError): assert_virtual_nor_views(m)
        assert m.firmware.data == original and m.firmware.path.read_bytes() == original
    finally: state.dispose(m)
