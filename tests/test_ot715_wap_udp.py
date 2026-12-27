from argparse import Namespace
from types import SimpleNamespace

from ot715 import wap_udp


BASE = 0x03000000
SP = BASE + 0x1000
LENGTH = BASE + 0x2000
PEER = BASE + 0x2100
DESTINATION = BASE + 0x2200


def test_pull_rejects_short_buffer_and_returns_peer_once(tmp_path):
    replay = tmp_path / 'empty.jsonl'
    replay.touch()
    args = Namespace(wap_udp_adapter=None, wap_udp_replay=replay,
                     wap_udp_trace=None, allow_nonloopback=False)
    transport = wap_udp.WapUdp(args, tmp_path)
    memory = bytearray(0x3000)

    def read(address, size):
        offset = address - BASE
        return bytes(memory[offset:offset + size])

    def write(address, data):
        offset = address - BASE
        memory[offset:offset + len(data)] = data

    def word(address, value):
        write(address, value.to_bytes(4, 'little'))

    machine = SimpleNamespace(firmware=SimpleNamespace(sha256=wap_udp.FIRMWARE_SHA256),
                              quanta=0, _wap_udp=None,
                              uc=SimpleNamespace(hook_del=lambda hook: None),
                              _code_hook=lambda hook, address: address,
                              read=read, write=write,
                              u32=lambda address: int.from_bytes(read(address, 4), 'little'))
    transport.attach(machine)
    peer = bytes.fromhex('040023f17f000001')
    transport.callback = wap_udp.Indication((), 0x33, SP, 0x17a0,
                                           (0, 8502, peer + bytes(21)), b'abc')
    try:
        word(SP, LENGTH)
        word(LENGTH, 2)
        assert transport.pull(0, 8502, PEER, DESTINATION, SP) == -1
        assert read(PEER, 29) == bytes(29)
        assert read(DESTINATION, 3) == bytes(3)
        assert machine.u32(LENGTH) == 0

        word(LENGTH, 3)
        assert transport.pull(0, 9201, PEER, DESTINATION, SP) == -1
        word(LENGTH, 3)
        assert transport.pull(0, 8502, PEER, DESTINATION, SP) == 0
        assert read(PEER, 29) == peer + b'\xff' * 21
        assert read(DESTINATION, 3) == b'abc'
        assert machine.u32(LENGTH) == 3
        assert transport.pull(0, 8502, PEER, DESTINATION, SP) == -1
        assert transport.counts['pulled'] == 1
    finally:
        transport.close()
