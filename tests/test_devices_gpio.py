"""GPIO alias regressions from original generic pin and SIM reset helpers."""
import pytest
from w5200.config import load_config
from w5200.devices import Devices


@pytest.fixture
def gpio():
    config = load_config()['mmio']
    config['gpio_latches'] = True
    events = []
    return Devices(config, lambda category, event, **fields: events.append(
        dict(category=category, event=event, **fields)), lambda: dict(task=7, pc=0x010531c4)), events


@pytest.mark.parametrize('bank', [0, 2, 4, 8, 10])
def test_data_set_clear_accumulate_and_preserve_other_pins(gpio, bank):
    bus, events = gpio
    latch = 0x80040000 + bank
    bus.write(latch + 0x10, 2, 0x8040)
    bus.write(latch + 0x10, 2, 0x0100)
    assert bus.read(latch, 2) == 0x8140
    bus.write(latch + 0x20, 2, 0x0040)
    assert bus.read(latch, 2) == 0x8100
    bus.write(latch + 0x20, 2, 0)
    assert bus.read(latch, 2) == 0x8100
    assert any(row['event'] == 'gpio_alias_write' for row in events)


def test_sim_reset_direction_and_latch_match_original_53170_predicate(gpio):
    bus, _ = gpio
    # 5326E -> 4F560(pin=0x2E20080,a3=2,polarity=1).
    bus.write(0x80040022, 2, 0x80)
    bus.write(0x80040092, 2, 0x80)
    assert bus.read(0x80040082, 2) & 0x80
    # Original 53170 selects +00 because direction bit7 now says output.
    assert bus.read(0x80040002, 2) & 0x80 == 0
    # Original 531CC(1) raises reset via its set alias. Next 53170 sees it.
    bus.write(0x80040012, 2, 0x80)
    assert bus.read(0x80040002, 2) & 0x80
    # Input sampling is a separate device boundary, not fabricated loopback.
    assert bus.read(0x80040042, 2) & 0x80 == 0
    bus.write(0x800400A2, 2, 0x80)
    assert bus.read(0x80040082, 2) & 0x80 == 0
    assert bus.read(0x80040002, 2) & 0x80


def test_gpio_aliases_preserve_byte_lanes_and_word_bank_spans(gpio):
    bus, _ = gpio
    bus.write(0x80040090, 4, 0x1234ABCD)
    bus.write(0x800400A1, 1, 0x08)
    assert bus.read(0x80040080, 4) == 0x1234A3CD
    bus.write(0x80040011, 1, 0x80)
    assert bus.read(0x80040000, 2) == 0x8000
    assert bus.read(0x80040002, 2) == 0
    bus.write(0x80040021, 1, 0x80)
    assert bus.read(0x80040000, 4) == 0


def test_gpio_direction_and_output_aliases_remain_independent(gpio):
    bus, _ = gpio
    bus.write(0x80040082, 2, 0xAA55)
    bus.write(0x80040002, 2, 0x5555)
    bus.write(0x800400A2, 2, 0xAA00)
    bus.write(0x80040022, 2, 0x0050)
    assert bus.read(0x80040082, 2) == 0x0055
    assert bus.read(0x80040002, 2) == 0x5505


def test_gpio_alias_behavior_can_be_disabled_for_comparison(gpio):
    bus, _ = gpio
    bus.config['gpio_latches'] = False
    bus.write(0x80040012, 2, 0x80)
    bus.write(0x80040092, 2, 0x80)
    assert bus.read(0x80040002, 2) == 0
    assert bus.read(0x80040082, 2) == 0


def test_unknown_gpio_banks_and_other_register_groups_keep_shadow_behavior(gpio):
    bus, _ = gpio
    for address in [0x80040016, 0x8004001C, 0x800400D2, 0x80040112]:
        bus.write(address, 2, 0xFFFF)
        assert bus.read(address, 2) == 0xFFFF
    for address in [0x80040006, 0x8004000C, 0x800400C2, 0x80040102]:
        assert bus.read(address, 2) == 0
