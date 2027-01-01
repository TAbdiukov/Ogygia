"""The startup preset must fetch WML again using only committed phone storage."""
from argparse import Namespace
from hashlib import sha256
import os
from pathlib import Path
import socket

import pytest

from scripts.validate_ot715_wap import SITES, browse, native, wire_summary
from scripts.wap_reference_receiver import Receiver, load_profile
from ot715.startup_settings import arm
from ot715.wap_udp import WapUdp


def test_wire_summary_matches_response_tid_and_separates_images():
    def row(direction, value):
        return dict(direction=direction, data=bytes.fromhex(value).hex())

    requests, replies = wire_summary([
        row('out', '0e 0022 12 40 0e 687474703a2f2f612e746573742f'),
        row('in', '16 8022 04 20 01 94 03046a00'),
        row('out', '0e 0023 12 40 14 ' + b'http://a.test/i.wbmp'.hex()),
        row('in', '16 8023 04 20 01 a1 00'),
    ])
    assert requests == ['http://a.test/', 'http://a.test/i.wbmp']
    assert replies == [dict(uri='http://a.test/', status=0x20, media=0x94, tid=0x8022),
                       dict(uri='http://a.test/i.wbmp', status=0x20, media=0xA1, tid=0x8023)]


def test_external_optimized_ot715_homepage_and_nor_only_reboot(tmp_path):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('Set OT715_FIRMWARE to the external KK188451 image')
    storage = tmp_path / 'phone.nv'
    receiver = Receiver(tmp_path / 'receiver', profile=load_profile('profiles/ot715.json'))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.setblocking(False)
        for index, mode in enumerate(('optimized-first', 'no-action')):
            output = tmp_path / mode
            args = Namespace(firmware=Path(firmware), config=None, sound_diagnostics=None,
                             quantum=None, nvram=storage, trace='host', host_config=None,
                             host_set=['timing_mode=deterministic', 'allow_any_input=true'],
                             max_quanta=40000, timeout=180)
            run = native.Run(args, output, fresh=index == 0)
            transport = WapUdp(Namespace(wap_udp_adapter='127.0.0.1:' + str(listener.getsockname()[1]),
                allow_nonloopback=False, wap_udp_trace=None, wap_udp_replay=None), output)
            advance = run.advance

            def serve(quanta=1):
                advance(quanta)
                while True:
                    try:
                        data, peer = listener.recvfrom(65535)
                    except BlockingIOError:
                        break
                    for response in receiver.receive(peer, data):
                        listener.sendto(response, peer)

            run.advance = serve
            success = False
            try:
                arm(run.machine, mode)
                transport.attach(run.machine)
                result, = browse(run, transport, [SITES[0]])
                assert result['loaded'] and result['requests'] == [SITES[0]]
                assert result['native_parses']
                assert result['native_media']
                # Native "WML check / First card. Next card" fixture, omitting
                # the status-bar clock. Both cold boots must draw this card.
                image = run.machine.display.frames['main'].image.crop((0, 0, 100, 132))
                assert sha256(image.tobytes()).hexdigest() == (
                    '7434f9aeb96825544100cd801fbb77f8fa14d98801d92f483971741ad5ae9a9b')
                assert transport.counts['pulled'] >= 2
                assert run.machine._startup_settings is None
                assert not run.machine.flash.failed
                assert run.machine.flash.save()
                success = True
            finally:
                transport.close()
                run.close(success=success)
