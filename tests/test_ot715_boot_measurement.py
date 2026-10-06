"""Passive boot observation excludes white frames and changes no guest data."""
from types import SimpleNamespace
from PIL import Image
import pytest
from ot715.boot_measurement import BootMeasurement, home_fields
from ot715.display import GUI_IMAGE_SHA256


def test_measurement_defaults_match_release_work_and_store_policies():
    import importlib.util
    from pathlib import Path
    from ot715.profile import OT715Profile
    path = Path(__file__).resolve().parents[1] / 'scripts/measure_ot715_boot.py'
    spec = importlib.util.spec_from_file_location('boot_measurement_cli', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    args = module.parser().parse_args(['--output', 'unused'])
    assert args.work_scale == str(OT715Profile().cpu_work_scale) == '1/2'
    assert args.native_repeat_writes is True
    assert module.parser().parse_args(['--output', 'unused',
        '--no-native-repeat-writes']).native_repeat_writes is False


class System:
    CLOCK_CONTROL = 0x06000000
    def __init__(self):
        self.clock_control = 0
        self.calls = []
    def write(self, address, width, value):
        self.calls.append((address, width, value))
        self.clock_control = value


class Machine:
    def __init__(self):
        self.time = self.quanta = 0
        self.pc = 0
        self.registers = {13: 0x0309F000, 14: 0x03D01235}
        self.cpu = SimpleNamespace(reg=lambda number: self.pc if number == 15 else self.registers.get(number, 0), cpsr=0x33)
        self.firmware = SimpleNamespace(sha256=GUI_IMAGE_SHA256)
        self.system = System()
        self.frame_timer = SimpleNamespace(frame_events=0)
        self.display = SimpleNamespace(frames={}, lcd_writes=0, gui_writes=0)
        self.dsp_mailbox = None
        self.callbacks, self.deleted, self.data = {}, [], {}
        self.data[0x03D7FCAC] = bytes.fromhex('80b5')
        self.data[0x03D7FCC0] = bytes.fromhex('80bd')
        self.uc = SimpleNamespace(hook_del=self.deleted.append)
    def _code_hook(self, callback, pc):
        self.callbacks[pc] = callback
        return pc
    def u32(self, address):
        return int.from_bytes(self.read(address, 4), 'little')
    def read(self, address, size):
        return self.data.get(address, bytes(size))[:size]


def test_reset_origin_and_read_observation_do_not_advance_device_time():
    machine = Machine()
    now = [0]
    observer = BootMeasurement(machine, wall_ns=lambda: now[0], cpu_ns=lambda: now[0])
    observer.activate()
    original = dict(machine.data)
    now[0] = 1_000_000_000
    observer.observe()
    assert observer.snapshot()['last']['wall_seconds'] == 1
    assert machine.time == machine.quanta == 0 and machine.data == original
    observer.close()
    assert len(machine.deleted) == 5 and 'write' not in vars(machine.system)


@pytest.mark.parametrize('pointer,descriptor', [(0x0309DB20, '08000604'), (0xFFFFFFFF, None)])
def test_terminal_view_snapshot_observes_ram_without_claiming_sim_home(pointer, descriptor):
    machine = Machine()
    machine.data.update({0x030989B0: pointer.to_bytes(4, 'little'),
        0x030989EE: b'\x02', 0x030989E4: bytes.fromhex('0102'),
        0x0309DB20: bytes.fromhex('08000604')})
    observer = BootMeasurement(machine)
    observer.activate()
    before = dict(machine.data)
    view = observer.snapshot()['terminal_native_view']
    assert view == dict(depth='02', stack='0102', descriptor_pointer=pointer, descriptor=descriptor)
    assert not home_fields(machine) and 'home_visible' not in observer.events
    assert machine.time == machine.quanta == 0 and machine.data == before
    observer.close()


def test_uniform_white_is_not_first_genuinely_nonblank_display():
    machine = Machine()
    observer = BootMeasurement(machine)
    observer.activate()
    image = Image.new('L', (4, 4), 255)
    machine.display.frames['main'] = SimpleNamespace(image=image)
    observer.observe()
    assert 'first_nonblank' not in observer.events
    image.putpixel((0, 0), 0)
    observer.observe()
    assert 'first_nonblank' in observer.events
    observer.close()


def test_home_pop_must_commit_to_original_caller_before_visible_home_is_claimed():
    machine = Machine()
    machine.data.update({0x030989B0: (0x0309DB20).to_bytes(4, 'little'),
        0x030989EE: b'\x02', 0x030989E4: bytes.fromhex('0102'),
        0x0309DB20: bytes.fromhex('19000c1c')})
    machine.display.lcd_writes, machine.display.gui_writes = 1, 0
    machine.display.frames['main'] = SimpleNamespace(raw=b'new', image=Image.new('L', (2, 2)))
    observer = BootMeasurement(machine)
    observer.activate()
    observer.mark('animation_end')
    observer._animation_digest, observer._animation_writes = 'old', 0
    observer._home_entry(None, 0x03D7FCAC, 2, None)
    observer.observe()
    assert 'home_visible' not in observer.events
    machine.registers[13] -= 8
    machine.data[machine.registers[13]+4] = machine.registers[14].to_bytes(4, 'little')
    observer._home_pop(None, 0x03D7FCC0, 2, None)
    observer.observe()
    assert 'home_return' not in observer.events
    machine.registers[13] += 8
    observer._home_return(None, 0x03D01234, 2, None)
    observer.observe()
    assert 'home_return' in observer.events and 'home_visible' not in observer.events
    # Native Home RAM rendering alone must not promote a stale LCD picture.
    machine.display.gui_writes += 30
    observer.observe()
    assert 'home_visible' not in observer.events
    machine.display.lcd_writes += 1
    machine.display.frames['main'].raw = b'home'
    observer.observe()
    assert 'home_visible' in observer.events
    observer.close()


def test_closing_observation_restores_an_existing_instance_store_wrapper():
    machine = Machine()
    original = machine.system.write
    wrapper = lambda *args: original(*args)
    machine.system.write = wrapper
    observer = BootMeasurement(machine)
    observer.activate()
    observer.close()
    assert machine.system.write is wrapper


def test_selector_history_calls_original_store_once_with_unchanged_width():
    machine = Machine()
    observer = BootMeasurement(machine)
    observer.activate()
    machine.system.write(0x06000000, 2, 0x10)
    assert machine.system.calls == [(0x06000000, 2, 0x10)]
    assert [row['selector'] for row in observer.selectors] == [0, 0x10]
    observer.close()


def test_home_depth_uses_original_byte_width_and_does_not_claim_input_usability():
    machine = Machine()
    machine.data.update({0x030989B0: (0x0309DB20).to_bytes(4, 'little'),
        0x030989EE: bytes.fromhex('020a'), 0x030989E4: bytes.fromhex('0102'),
        0x0309DB20: bytes.fromhex('19000c1c')})
    assert home_fields(machine)
    observer = BootMeasurement(machine)
    observer.activate()
    observer._home_entry(None, 0x03D7FCAC, 2, None)
    observer.observe()
    assert 'home_fields_initialized' in observer.events
    assert 'interactive_menu' not in observer.events
    observer.close()


@pytest.mark.parametrize('field,value', [('time', 1), ('quanta', 1), ('pc', 4)])
def test_restored_or_already_running_phone_cannot_claim_fresh_boot_origin(field, value):
    machine = Machine()
    setattr(machine, field, value)
    with pytest.raises(ValueError, match='fresh reset'):
        BootMeasurement(machine).activate()


def test_measurement_defaults_to_the_release_work_bound_with_explicit_legacy_opt_out():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / 'scripts' / 'measure_ot715_boot.py'
    spec = importlib.util.spec_from_file_location('measure_ot715_boot_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.parser().parse_args(['--output', 'unused']).elapsed_work_pacing is True
    assert module.parser().parse_args(['--output', 'unused', '--no-elapsed-work-pacing']).elapsed_work_pacing is False
