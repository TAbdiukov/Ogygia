"""MMIO behavior required by actual W5200 bootstrap and device predicates."""
import pytest
from w5200.config import load_config
from w5200.devices import Devices
from w5200.trace import Trap

@pytest.fixture
def device():
    events = []
    state = dict(task=8, pc=0x0104eebe)
    config = load_config()['mmio']
    config['poll_limit'] = 100
    bus = Devices(config, lambda category,event,**fields:events.append(dict(category=category,event=event,**fields)), lambda:dict(state))
    return bus, events, state


def test_clock_ready_follows_both_enable_and_disable(device):
    bus, _, _ = device
    bus.write(0x80040304, 2, 1)
    assert bus.read(0xc0000084, 2) & 0x10 == 0
    assert bus.read(0xc0000084, 2) & 0x10
    bus.write(0x80040304, 2, 0)
    assert bus.read(0xc0000084, 2) & 0x10
    assert bus.read(0xc0000084, 2) & 0x10 == 0


def test_clock_boot_ready_preserves_configuration_bits(device):
    bus, _, _ = device
    bus.write(0xc0000000, 4, 0x100)
    assert bus.read(0xc0000000, 4) == 0x100
    assert bus.read(0xc0000000, 4) == 0x110
    for address, width, value in [(0xc0001208,4,0x100),(0xc000120c,2,6),(0xc0001210,2,6)]:
        bus.write(address,width,value)
        assert bus.read(address,width) == value


def test_rtc_update_completes_and_bit2_follows_control(device):
    bus, _, _ = device
    assert bus.read(0x8018000e, 2) & 0x42 == 0
    bus.write(0x8018000c, 2, 2)
    assert bus.read(0x8018000e, 2) & 0x42 == 0
    assert bus.read(0x8018000e, 2) & 0x42 == 0x42
    bus.write(0x8018000c, 2, 0)
    assert bus.read(0x8018000e, 2) & 0x42 == 0
    assert bus.read(0x8018000e, 2) & 0x42 == 0x40


def test_rtc_status_write_one_to_clear_preserves_unwritten_bits(device):
    bus, _, _ = device
    bus.write(0x8018000c, 2, 2)
    bus.read(0x8018000e, 2)
    assert bus.read(0x8018000e, 2) & 0x42 == 0x42
    bus.write(0x8018000e, 2, 0)
    assert bus.read(0x8018000e, 2) & 0x42 == 0x42
    bus.write(0x8018000e, 2, 0x40)
    assert bus.read(0x8018000e, 2) & 0x42 == 2


def test_indexed_device_returns_requested_index_and_register_value(device):
    bus, _, _ = device
    index, register = 19, 0x155
    bus.index_values[index] = register
    assert bus.read(0x80280008,2) == 4
    bus.write(0x80280002,2,(index << 6) | 0x1f)
    assert bus.read(0x80280008,2) == 12
    response = bus.read(0x80280006,2)
    assert response & 0x3f == index
    assert response >> 6 == register
    assert bus.read(0x80280008,2) == 4


def test_indexed_response_honors_read_width(device):
    bus, events, _ = device
    bus.index_values[3] = 0x1ff
    bus.write(0x80280002,2,(3 << 6) | 0x1f)
    assert bus.read(0x80280006,1) == ((0x1ff << 6) | 3) & 0xff
    event = next(event for event in events if event['event']=='first_read' and event['address']==0x80280006)
    assert event['width'] == 1
    assert bus.read(0x80280008,1) == 4


def test_shadow_preserves_overlapping_byte_halfword_word_accesses(device):
    bus, events, _ = device
    address = 0x80040080
    bus.write(address,4,0x44332211)
    assert bus.read(address+1,1) == 0x22
    assert bus.read(address+1,2) == 0x3322
    bus.write(address+2,1,0x1aa)
    assert bus.read(address,4) == 0x44aa2211
    assert any(event.get('width')==1 and event.get('value')==0xaa for event in events)


def test_serial_rx_ready_requires_scripted_data(device):
    bus, _, _ = device
    assert bus.read(0x8040000c,1) & 9 == 8
    bus.rx.extend([6,87])
    assert bus.read(0x8040000c,1) & 9 == 9
    assert bus.read(0x80400005,1) == 6
    assert bus.read(0x80400005,1) == 87
    assert bus.read(0x8040000c,1) & 9 == 8


def test_logical_input_keeps_physical_keypad_inactive(device):
    bus, _, _ = device
    assert (~bus.read(0x80040502,2)) & 0x1f == 0
    assert bus.read(0x80040502,1) == 0xff


def test_poll_stall_is_diagnostic_and_direct_call_raises(device):
    bus, events, _ = device
    bus.config['poll_limit'] = 3
    bus.read(0x80040080,2)
    bus.read(0x80040080,2)
    with pytest.raises(Trap, match='MMIO poll stall'):
        bus.read(0x80040080,2)
    event = events[-1]
    assert event['category']=='poll' and event['event']=='stall'
    assert event['task']==8 and event['pc']==0x0104eebe
    assert event['address']==0x80040080 and event['width']==2
    assert event['iterations']==3 and 'recent_writes' in event


def test_poll_progress_resets_counter_and_task_pc_width_are_distinct(device):
    bus, _, context = device
    bus.config['poll_limit'] = 3
    address=0x80040080
    bus.read(address,2)
    bus.read(address,2)
    bus.put(address,2,1)
    assert bus.read(address,2)==1
    assert bus.read(address,1)==1
    context['pc'] += 2
    assert bus.read(address,2)==1
    context['task']=64
    assert bus.read(address,2)==1


@pytest.mark.parametrize('width',[0,3,8])
def test_unsupported_mmio_width_is_rejected(device,width):
    bus, _, _ = device
    with pytest.raises(ValueError,match='width'):
        bus.read(0x80040080,width)
    with pytest.raises(ValueError,match='width'):
        bus.write(0x80040080,width,0)