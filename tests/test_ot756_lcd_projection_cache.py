"""Host LCD observation regressions, separate from native boot/FPS evidence."""
from copy import deepcopy
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.lcd import DATA_BASE, SELECTOR_BASE, BUS_CONFIGURATION
from phoneemu.savestates import load_state, save_state
from test_ot756_lcd import (original,endpoint,probe,register,projected_window,fill_known_frame)  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401


class CountedList(list):
    def __init__(self,values):
        super().__init__(values); self.assignments=0
    def __setitem__(self,key,value):
        self.assignments+=1; super().__setitem__(key,value)


def two_cells(endpoint):
    projected_window(endpoint,0,0,2,1)


def test_duplicate_565_keeps_rgb_object_but_consumes_bus_writes_cursor_and_diagnostics(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0x1234)
    rgb=endpoint.projection()['rgb']; counts=endpoint.summary()
    endpoint.gram_pixels=CountedList(endpoint.gram_pixels)
    endpoint.gram_formats=CountedList(endpoint.gram_formats)
    endpoint.write(DATA_BASE,4,0x12341234)
    assert endpoint.projection()['rgb'] is rgb
    assert endpoint.gram_pixels.assignments==endpoint.gram_formats.assignments==0
    assert endpoint.gram_cursor==(2,0) and endpoint.gram_written_count==20480
    assert endpoint.gram_pixel_writes==counts['gram']['pixel_writes']+2
    assert endpoint.wire_word_writes==counts['wire_word_writes']+1
    assert endpoint.transactions[-1]['value']==0x12341234
    assert endpoint.transactions[-1]['width']==4
    # Counting wrappers are host instrumentation, not serialized device fields.
    endpoint.gram_pixels=list(endpoint.gram_pixels); endpoint.gram_formats=list(endpoint.gram_formats)
    endpoint.validate_state()


def test_changed_known_pixel_rebuilds_rgb_and_preserves_other_cells(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0)
    before=endpoint.projection()['rgb']
    endpoint.write(DATA_BASE,4,0x0000F800)
    after=endpoint.projection()['rgb']
    assert after is not before and after[:6]==b'\xff\0\0\0\0\0'
    assert after[6:]==before[6:] and endpoint.gram_cursor==(2,0)
    assert endpoint.gram_written_count==20480
    assert endpoint.projection()['rgb'] is after
    endpoint.validate_state()


def test_same_raw_value_with_new_source_format_still_rebuilds_host_normalization(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0); before=endpoint.projection()['rgb']
    two_cells(endpoint)
    endpoint.machine.pc,endpoint.machine.cpsr=0x03BBB4B8,0x33
    register(endpoint,5,0x9230)
    endpoint.machine.board.configuration[BUS_CONFIGURATION]=0x8003
    endpoint.write(SELECTOR_BASE,2,0x22); endpoint.machine.pc=0x13C26
    endpoint.write(DATA_BASE,4,0)
    after=endpoint.projection()['rgb']
    assert endpoint.gram_formats[:2]==[18,16] and endpoint.gram_pixels[:2]==[0,0]
    assert after==before and after is not before
    endpoint.validate_state()


def test_pending_666_half_withholds_cached_image_and_duplicate_pair_reuses_complete_projection(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0)
    two_cells(endpoint)
    endpoint.machine.pc,endpoint.machine.cpsr=0x03BBB4B8,0x33
    register(endpoint,5,0x9230)
    endpoint.machine.board.configuration[BUS_CONFIGURATION]=0x8003
    endpoint.write(SELECTOR_BASE,2,0x22); endpoint.machine.pc=0x13C26
    endpoint.write(DATA_BASE,4,0); rgb=endpoint.projection()['rgb']
    count=endpoint.gram_pixel_writes
    endpoint.write(DATA_BASE,2,0)
    assert endpoint.projection()['available'] is False and endpoint.projection()['rgb'] is None
    assert endpoint.gram_pixel_writes==count and endpoint.gram_cursor==(1,0)
    endpoint.write(DATA_BASE,2,0)
    # Cell1 changed format, so its first completed pair must rebuild even atblack.
    assert endpoint.projection()['rgb']==rgb and endpoint.gram_pixel_writes==count+1
    rgb=endpoint.projection()['rgb']
    endpoint.write(DATA_BASE,4,0)
    assert endpoint.projection()['rgb'] is rgb and endpoint.gram_cursor==(1,0)
    endpoint.validate_state()


def test_unknown_zero_remains_new_native_coverage_and_partial_image_is_never_exported(endpoint):
    probe(endpoint); two_cells(endpoint)
    endpoint.write(DATA_BASE,4,0)
    assert endpoint.gram_written_count==2 and endpoint.gram_pixel_writes==2
    assert endpoint.projection()['rgb'] is None and endpoint._projection_cache is None
    endpoint.write(DATA_BASE,4,0)
    assert endpoint.gram_written_count==2 and endpoint.gram_pixel_writes==4
    assert endpoint.gram_cursor==(0,0) and endpoint.projection()['rgb'] is None
    endpoint.validate_state()


def test_invalidated_window_discards_old_rgb_until_new_complete_native_plane(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0xF800); old=endpoint.projection()['rgb']
    endpoint.machine.pc,endpoint.machine.cpsr=0x03BBB4B8,0x33
    register(endpoint,0x16,0xFF00); endpoint.write(SELECTOR_BASE,2,0x22)
    endpoint.write(DATA_BASE,4,0)
    assert endpoint._projection_cache is None and endpoint.gram_written_count==0
    assert endpoint.projection()['rgb'] is None and endpoint.projection_invalidations==1
    fill_known_frame(endpoint,0x07E0)
    new=endpoint.projection()['rgb']
    assert new!=old and new[:3]==b'\0\xff\0'
    assert endpoint.gram_written_count==20480 and endpoint.projection_invalidations==1
    endpoint.validate_state()


def test_control_and_cursor_changes_do_not_change_complete_plane_or_visible_rgb(endpoint):
    probe(endpoint); fill_known_frame(endpoint,0x001F)
    rgb=endpoint.projection()['rgb']; pixels=deepcopy(endpoint.gram_pixels)
    endpoint.machine.pc,endpoint.machine.cpsr=0x03BBB4B8,0x33
    register(endpoint,0x21,0x0101); register(endpoint,7,0x37)
    assert endpoint.projection()['rgb'] is rgb and endpoint.gram_pixels==pixels
    assert endpoint.gram_cursor==(1,1)
    endpoint.validate_state()


def test_host_cache_is_excluded_from_archive_and_rebuilt_empty_on_returned_replacement(controlled_library,tmp_path):
    machine=controlled_library; endpoint=machine.board.lcd
    # Explicit component traffic with original code backing and synthetic CPU
    # contexts; no guest instructions or native-boot claim in this fixture.
    def at(pc,cpsr):
        machine.uc.reg_write(UC_ARM_REG_CPSR,cpsr)
        machine.cpu.branch(pc|(1 if cpsr&32 else 0))
    machine.board.configuration[BUS_CONFIGURATION]=3
    machine.cpu.set_reg(14,0x03BBAFAD); at(0x03BBAF5E,0x33)
    endpoint.write(SELECTOR_BASE,2,0); at(0x03BBAF64,0x33)
    assert endpoint.read(DATA_BASE,2)==0x0773
    at(0x03BBB4B8,0x33)
    for index,value in ((0x16,0x7F00),(0x17,0x9F00),(0x21,0),(5,0x1230)):
        endpoint.write(SELECTOR_BASE,2,index); endpoint.write(DATA_BASE,2,value)
    endpoint.write(SELECTOR_BASE,2,0x22); at(0x10AA8,0x13)
    for _ in range(20480//2):endpoint.write(DATA_BASE,4,0x12341234)
    expected_rgb=endpoint.projection()['rgb']
    endpoint._projection_cache=b'private RGB cache sentinel must not persist'
    before=deepcopy(endpoint.summary()); path=tmp_path/'lcd-cache.ppst'
    save_state(machine,path)
    with zipfile.ZipFile(path) as archive:
        assert all(b'private RGB cache sentinel' not in archive.read(name) for name in archive.namelist())
        assert b'_projection_cache' not in archive.read('manifest.json')
    restored=load_state(machine,path)
    assert restored is not machine and restored.board.lcd._projection_cache is None
    assert restored.board.lcd.summary()==before
    assert endpoint._projection_cache==b'private RGB cache sentinel must not persist'
    assert restored.board.lcd.projection()['rgb']==expected_rgb
    assert restored.board.lcd._projection_cache==expected_rgb
