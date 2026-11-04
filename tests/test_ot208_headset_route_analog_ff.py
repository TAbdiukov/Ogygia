"""Explicit synthetic queue/MCU fixtures; no headset ADC or DSP result."""
from copy import deepcopy
from types import SimpleNamespace
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP
from ot208.headset_route_analog_ff_request import HeadsetRouteAnalogFFRequest, REG_QUEUE, AM_QUEUE
from tests.test_ot208_voice_analog_bias_request import image, transport_fixture, f, refresh, refresh_write


@pytest.fixture
def ff(refresh):
    b = refresh; refresh_write(b)
    g = SimpleNamespace(b=b, tick=b.tick + 1)
    g.regs = [0xFF, PORT, 0, FRAME_SP, 0x45B24, 0x45B64, 0, 0, 0x13, 1,
              0x400054B0, 0x40007BD4, 0x080D9651, FRAME_SP, 0x080D9785, STORE_PC]
    g.frame = struct.pack('<18I', 0xBB5E4, 0xBB5C4, 0xBB5A4, 0xBB564,
        PORT, 0xFF, 0x45BAC, 1, 0x580002A4, 0x080D9785, 0, 0, 0, 10,
        0xBB468, 0xBB4B8, 0xBB428, 0x40003255)
    b.t.ram[0x45B74:0x45B7C] = bytes(8)
    b.t.ram[0x45B7C:0x45BA4] = struct.pack('<10I', *REG_QUEUE)
    b.t.ram[0x45BAC:0x45BD4] = struct.pack('<10I', *AM_QUEUE)
    b.t.ram[0x29798 + 0x0C:0x29798 + 0x18] = b'KSATIDLE\0IDL'  # Actual name's trailing ABI bytes.
    def read(a, n):
        if a == FRAME_SP and n == 0x48: return g.frame
        if a == 0x40006594 and n == 4: return (0x29798).to_bytes(4, 'little')
        return b.t.read(a, n)
    g.read = read
    g.backing = {PORT: 0xFF}
    g.authority = AnalogAudioPowerRequest(b.image, g.backing, memory_read=read, registers=lambda n:g.regs[n],
        afe_start_snapshot=lambda:None, vbi_snapshot=lambda:None, enabled=True)
    output = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
    g.authority._request = dict(output)
    g.authority._partial_low2_clear = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                                         source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    g.authority._second_queued_zero = dict(output, value=0)
    g.authority._third_queued_ff = dict(output)
    g.analog = g.authority.snapshot()
    g.bias = lambda:b.owner.snapshot()
    g.headset = lambda:b.t.owner.snapshot()
    g.owner = HeadsetRouteAnalogFFRequest(b.image, memory_read=lambda a,n:g.read(a,n),
        registers=lambda n:g.regs[n], bias_snapshot=lambda:g.bias(), headset_snapshot=lambda:g.headset(),
        analog_power_snapshot=lambda:deepcopy(g.analog), device_clock=lambda:g.tick, enabled=True)
    return g


def write(g, **changes):
    args = dict(address=PORT,width=2,value=0xFF,pc=STORE_PC,sp=FRAME_SP);args.update(changes)
    return g.owner.write_override(**args)


def test_distinct_mcu_output_preserves_old_authority_and_all_old_receipts(ff):
    before = deepcopy((ff.analog,ff.backing,ff.b.owner.snapshot(),ff.b.t.owner.snapshot(),bytes(ff.b.t.ram)))
    assert write(ff)
    assert (ff.analog,ff.backing,ff.b.owner.snapshot(),ff.b.t.owner.snapshot(),bytes(ff.b.t.ram)) == before
    state = ff.owner.snapshot()
    assert state['mcu_ff_requests'] == 1 and state['known_mask'] == 0x1F and state['unknown_mask'] == 0xFFE0
    assert state['captured_request']['proof']['native_register_queue'] == REG_QUEUE
    ff.owner.validate_state()


def test_disabled_and_before_second_bias_delegate_without_inputs(ff):
    ff.owner.enabled = False
    assert write(ff) is False and ff.owner.read_override(PORT,2) is None
    ff.owner.enabled = True;ff.bias = lambda:dict(mcu_bias_requests=1)
    assert write(ff) is False
    assert ff.owner.snapshot()['captured_request'] is None
    assert write(ff,address=0x8050010C,pc=0x08184634,value=0x20) is False


@pytest.mark.parametrize('bad',['width','value','pc','sp','r0','r1','r4','queue-count','queue-slot','am',
    'flag','frame','task','task-tag','task-termination','code','bias','headset','analog-word','known-mask','upper-mask','clock'])
def test_bad_native_source_is_atomic(ff,bad):
    args={}
    if bad=='width':args['width']=True
    elif bad=='value':args['value']=0
    elif bad=='pc':args['pc']=STORE_PC+2
    elif bad=='sp':args['sp']=FRAME_SP+4
    elif bad.startswith('r'):ff.regs[int(bad[1:])]^=1
    elif bad=='queue-count':ff.b.t.ram[0x45B7C]=3
    elif bad=='queue-slot':ff.b.t.ram[0x45B98]^=1
    elif bad=='am':ff.b.t.ram[0x45BB4]=4
    elif bad=='flag':ff.b.t.ram[0x45B74]=1
    elif bad=='frame':ff.frame=bytes(0x48)
    elif bad=='task':ff.b.t.ram[0x29798+0x10]=0
    elif bad=='task-tag':ff.b.t.ram[0x29798+0x0C]^=1
    elif bad=='task-termination':ff.b.t.ram[0x29798+0x14]=1
    elif bad=='code':ff.read=lambda a,n:bytes(n)
    elif bad=='bias':ff.bias=lambda:dict(enabled=True,mcu_bias_requests=2,captured_requests=[])
    elif bad=='headset':ff.headset=lambda:None
    elif bad=='analog-word':ff.analog['authored_configuration_word']=0
    elif bad=='known-mask':ff.analog['partial_control_word']['known_mask']=0xFFFF
    elif bad=='upper-mask':ff.analog['partial_control_word']['unknown_mask']=0
    else:ff.tick=ff.b.owner._requests[1]['device_tick']
    before=ff.owner.snapshot(),deepcopy(ff.analog),dict(ff.backing)
    with pytest.raises(Trap):write(ff,**args)
    assert (ff.owner.snapshot(),ff.analog,ff.backing)==before


def test_unused_interrupted_high_registers_are_retained_not_whitelisted(ff):
    ff.regs[8:13]=[0xE,0x67208,0x4000612C,0x21F24,0x08012345]
    assert write(ff)
    assert ff.owner.snapshot()['captured_request']['proof']['registers'][8:13]==tuple(ff.regs[8:13])


def test_native_task_name_terminates_at_nul_and_all_padding_bytes_are_retained(ff):
    assert write(ff)
    words = ff.owner.snapshot()['captured_request']['proof']['native_task_header']
    assert b''.join(v.to_bytes(4,'little')for v in words)==b'KSATIDLE\0IDL'
    ff.owner.validate_state()


def test_snapshot_detachment_strict_readback_and_one_output_limit(ff):
    write(ff);before=ff.owner.snapshot()
    view=ff.owner.snapshot();view['captured_request']['proof']['bias']['captured_requests'].clear()
    assert ff.owner.snapshot()==before
    with pytest.raises(Trap,match='already captured'):write(ff)
    with pytest.raises(Trap,match='readback'):ff.owner.read_override(PORT,2)
    assert ff.owner.read_override(0x8050010C,2) is None


def test_validation_retains_prefixes_without_freezing_future_control_values(ff):
    write(ff);before=ff.owner.snapshot()
    ff.analog['authored_configuration_word']=0
    ff.analog['partial_control_word']['representative']=0
    ff.analog['mcu_future_verified_output']=1  # Explicit synthetic later metadata; no live input.
    ff.b.t.owner.set_connected(False)  # Queued later host intent, no fabricated callback.
    ff.owner.validate_state()
    assert ff.owner.snapshot()==before


@pytest.mark.parametrize('bad',['queue','frame','context','code','source','mask','extra','lost-old-record','lost-headset-prefix'])
def test_closed_retained_output_and_current_prefixes_are_required(ff,bad):
    write(ff);p=ff.owner._request['proof']
    if bad=='queue':p['native_register_queue']=(3,3)
    elif bad=='frame':p['native_frame']=()
    elif bad=='context':p['current_tcb']+=4
    elif bad=='code':p['native_code_sha256'][0]='0'*64
    elif bad=='source':p['predecessor_history_sha256']='0'*64
    elif bad=='mask':p['known_mask']=0xFFFF
    elif bad=='extra':p['physical_ready']=True
    elif bad=='lost-old-record':ff.analog.pop('captured_third_queued_ff')
    else:ff.headset=lambda:None
    with pytest.raises(ValueError):ff.owner.validate_state()


def test_original_native_store_emits_one_ff_without_mutating_old_authority(ff):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM);uc.mem_map(0x080D8000,0x1000)
    uc.mem_write(0x080D8000,ff.b.image[0xD8000:0xD9000]);uc.mem_map(0x80500000,0x1000)
    ids=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR,0x33)
    for ident,value in zip(ids,ff.regs):uc.reg_write(ident,value)
    ff.owner._regs=lambda n:uc.reg_read(ids[n]);writes=[];before=deepcopy(ff.analog),dict(ff.backing)
    def observe(u,kind,address,width,value,user):
        writes.append((address,width,value))
        assert ff.owner.write_override(address,width,value,pc=u.reg_read(arm.UC_ARM_REG_PC),sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE,observe);uc.emu_start(STORE_PC|1,STORE_PC+2,count=1)
    assert getattr(uc,'_hook_exception',None)is None
    assert writes==[(PORT,2,0xFF)] and uc.reg_read(arm.UC_ARM_REG_PC)==STORE_PC+2
    assert (ff.analog,ff.backing)==before
    ff.owner.validate_state()


def test_genuine_3035_native_padding_store_and_complete_state(tmp_path):
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HEADSET_ROUTE_FF_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine3035 native headset queued-FF prestate required')
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    from tests.ot208_state_comparison import compare
    directory = Path(directory); seed = directory / 'pre-analog-ff.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '3035cb702525beb88f925ab21ef5d18eaa4450ccfceeda315b52f0f09cef3a66'
    profile = OT208Profile(**json.loads((directory / 'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware,profile),seed)
    assert m.cpu.reg(15)==STORE_PC and m.headset_route_analog_ff_request._request is None
    old = deepcopy((m.analog_audio_power_request.snapshot(),m.voice_analog_bias_request.snapshot(),
                    m.virtual_headset.snapshot(),m.virtual_sim_card.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot()))
    ram,sram=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==STORE_PC+2
    assert (m.analog_audio_power_request.snapshot(),m.voice_analog_bias_request.snapshot(),
            m.virtual_headset.snapshot(),m.virtual_sim_card.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot())==old
    assert m.diagnostic_memory_read(0,len(ram))==ram and m.diagnostic_memory_read(0x40000000,len(sram))==sram
    row=m.headset_route_analog_ff_request._request
    assert row['proof']['native_task_header']==(0x5441534B,0x454C4449,0x4C444900)
    assert (m.instruction_clock(),m.device_clock())==(208541268,362989062)
    path=tmp_path/'headset-ff.ppst';save_state(m,path)
    clone=load_state(OT208Machine(firmware,profile),path);comparison=compare(m,clone)
    assert comparison['equal'],comparison['differences']
