"""Unchanged pixels may reuse RGB; native transfers and validation stay fresh."""
from hashlib import sha256

import pytest

import ot208.display as display
from ot208.lcd import BASE
from phoneemu.errors import Trap
from tests.test_ot208_display import pixels, registers, window


def test_identical_pixels_still_read_emit_and_record_every_transfer(monkeypatch):
    raw=pixels([0xF800,0x07E0,0x001F,0xFFFF])
    reads,frames,decodes=[],[],[]
    original=display.decode_rgb565
    def decode(*args):
        decodes.append(args)
        return original(*args)
    def read(address,size):
        reads.append((address,size))
        return raw
    monkeypatch.setattr(display,'decode_rgb565',decode)
    capture=display.LCDFrameCapture(read,width=2,height=2,on_frame=frames.append)
    first=capture.transfer(registers(),window(),pc=0x100)
    second=capture.transfer(registers(),window(),pc=0x200)
    assert first is not second and first.rgb is second.rgb
    assert [f.metadata['frame'] for f in frames]==[1,2]
    assert [f.metadata['pc'] for f in frames]==[0x100,0x200]
    assert reads==[(0x1000,8)]*2 and len(decodes)==1
    assert first.metadata['pc']==0x100


def test_changed_source_outside_roi_updates_provenance_without_changing_pixels(monkeypatch):
    source=pixels([1,2,3,4]);reads=[]
    def read(address,size):
        reads.append((address,size))
        return source
    capture=display.LCDFrameCapture(read,width=2,height=2)
    first=capture.transfer(registers(),window())
    source=pixels([1,99,98,97])
    def no_decode(*args):pytest.fail('unchanged validated canvas was decoded again')
    monkeypatch.setattr(display,'decode_rgb565',no_decode)
    second=capture.transfer(registers(roi_width=1,roi_height=1),window(1,1))
    assert second.raw==first.raw and second.rgb==first.rgb
    assert second.metadata['native_sha256']==sha256(source).hexdigest()
    assert second.metadata['native_sha256']!=first.metadata['native_sha256']
    assert second.metadata['source_roi']['width']==1 and reads==[(0x1000,8)]*2


def test_one_changed_pixel_decodes_current_canvas_again(monkeypatch):
    source=pixels([1,2,3,4])
    capture=display.LCDFrameCapture(lambda *_:source,width=2,height=2)
    first=capture.transfer(registers(),window())
    source=pixels([0xF800,2,3,4]);calls=[]
    original=display.decode_rgb565
    def decode(*args):
        calls.append(args)
        return original(*args)
    monkeypatch.setattr(display,'decode_rgb565',decode)
    second=capture.transfer(registers(),window())
    assert len(calls)==1 and second.rgb!=first.rgb
    assert second.rgb[:3]==b'\xff\0\0' and first.raw==pixels([1,2,3,4])


@pytest.mark.parametrize('kind',['descriptor','panel','short-read','read-error'])
def test_repeated_frame_cannot_bypass_native_transfer_validation(kind):
    source=pixels([1,2,3,4]);fail=False;reads=[]
    def read(address,size):
        reads.append((address,size))
        if fail:raise ValueError('actual source unavailable')
        return source
    capture=display.LCDFrameCapture(read,width=2,height=2)
    first=capture.transfer(registers(),window())
    regs,command=registers(),window()
    if kind=='descriptor':regs[BASE+0x70]=1
    elif kind=='panel':command=window(1,2)
    elif kind=='short-read':source=source[:-2]
    else:fail=True
    with pytest.raises(Trap):capture.transfer(regs,command)
    assert capture.last_frame is first and capture.frame_count==1
    assert len(reads)==(1 if kind in ('descriptor','panel') else 2)
