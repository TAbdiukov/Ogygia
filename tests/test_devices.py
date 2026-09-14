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

@pytest.mark.parametrize('address', [0x10000001, 0x18000001])
def test_lcd_byte_diagnostics_sample_first_context_without_reusing_it(address):
    events, observations, forwarded = [], [], []
    state = dict(task=64, pc=0x011C7800)
    def context():
        observations.append(dict(state))
        return dict(state)
    bus = Devices(load_config()['mmio'],
        lambda category, event, **fields: events.append(dict(category=category, event=event, **fields)), context)
    class SerialObserver:
        def write(self, *args): forwarded.append(args)
    bus.sim = SerialObserver()
    for index in range(40):
        state.update(task=64 + index, pc=0x011C7800 + 2 * index)
        bus.write(address, 1, 0x100 + index)
    assert observations == [dict(task=64, pc=0x011C7800)]
    assert events == [dict(category='mmio', event='first_write', address=address,
                           width=1, value=0, task=64, pc=0x011C7800)]
    assert list(bus.writes) == [dict(address=address, width=1, value=index,
                                    context_sampled=False) for index in range(8, 40)]
    assert bus.get(address, 1) == 39
    assert bus.lcd_bytes[address] == 40
    assert forwarded == [(address, 1, index) for index in range(40)]


@pytest.mark.parametrize('address', [0x10000001, 0x18000001])
def test_lcd_verbose_context_observes_each_actual_task_and_can_toggle(device, address):
    bus, _, state = device
    bus.write(address, 1, 1)
    bus.write(address, 1, 2)
    assert bus.writes[-1]['context_sampled'] is False
    bus.config['lcd_data_context'] = True
    for task, pc in [(4, 0x1022220), (64, 0x1133330)]:
        state.update(task=task, pc=pc)
        bus.write(address, 1, task)
        assert bus.writes[-1] == dict(address=address, width=1, value=task, task=task, pc=pc)
    bus.config['lcd_data_context'] = False
    bus.write(address, 1, 3)
    assert bus.writes[-1] == dict(address=address, width=1, value=3, context_sampled=False)


@pytest.mark.parametrize('address', [0x10000001, 0x18000001])
def test_lcd_other_widths_keep_context_and_byte_overlaps(device, address):
    bus, _, state = device
    bus.write(address, 1, 0x12)
    bus.write(address, 2, 0x3344)
    state.update(task=5, pc=0x01055550)
    bus.write(address, 2, 0x5566)
    assert bus.writes[-1] == dict(address=address, width=2, value=0x5566, **state)
    bus.write(address, 4, 0xAABBCCDD)
    bus.write(address, 1, 0xEE)
    assert bus.get(address, 4) == 0xAABBCCEE
    assert bus.lcd_bytes[address] == 5


@pytest.mark.parametrize('address', [0x10000000, 0x18000000, 0x10000002, 0x18000002, 0x80400008])
def test_lcd_commands_and_unrecognized_ports_keep_full_context(device, address):
    bus, events, state = device
    for index in range(40):
        state.update(task=index, pc=0x01000000 + index * 2)
        bus.write(address, 1, index)
        assert bus.writes[-1] == dict(address=address, width=1, value=index, **state)
    first = [event for event in events if event['event'] == 'first_write']
    assert len(first) == 1 and first[0]['task'] == 0 and first[0]['pc'] == 0x01000000
    if address in bus.lcd_commands:
        assert bus.lcd_commands[address] == list(range(8, 40))


def test_repeated_lcd_byte_write_resets_poll_stall_and_history_is_truthful(device):
    bus, events, _ = device
    bus.config['poll_limit'] = 3
    for value in (3, 4):
        bus.read(0x80040080, 1)
        bus.read(0x80040080, 1)
        bus.write(0x10000001, 1, value)
        assert not bus.polls and bus.last_poll_key is None
    bus.read(0x80040080, 1)
    bus.read(0x80040080, 1)
    with pytest.raises(Trap, match='MMIO poll stall'):
        bus.read(0x80040080, 1)
    recent = events[-1]['recent_writes']
    assert recent[-1] == dict(address=0x10000001, width=1, value=4, context_sampled=False)
    assert recent[0]['task'] == 8 and recent[0]['pc'] == 0x0104eebe
