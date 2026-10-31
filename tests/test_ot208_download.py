"""Observed download writes are ordered streams, never a mapped RAM/status stub."""
from hashlib import sha256
import struct

import pytest

from ot208.download import DownloadPorts, ENDPOINTS
from phoneemu.errors import Trap


def packed(words):
    return b''.join(struct.pack('<I', value) for value in words)


def test_observed_1023_word_stream_preserves_order_and_uses_bounded_snapshot():
    ports = DownloadPorts(recent_limit=3)
    words = [(index * 0x1020304) & 0xFFFFFFFF for index in range(1023)]
    first, stream = ENDPOINTS[0]
    ports.write(first, 4, words[0])
    for value in words[1:]:
        ports.write(stream, 4, value)
    assert ports.words[first] == words
    endpoint = ports.snapshot()['endpoints'][0]
    assert endpoint['word_count'] == 1023
    assert endpoint['sha256_le32'] == sha256(packed(words)).hexdigest()
    assert endpoint['recent_words'] == words[-3:]
    assert 'words' not in endpoint
    assert ports.snapshot()['physical_dsp_execution'] == 'UNKNOWN'
    assert ports.snapshot()['completion_status'] == 'UNKNOWN'


def test_endpoints_are_isolated_and_interleaved_streams_keep_their_order():
    ports = DownloadPorts()
    (first_a, stream_a), (first_b, stream_b) = ENDPOINTS
    ports.write(first_a, 4, 1)
    with pytest.raises(Trap, match='no initial-address write'):
        ports.write(stream_b, 4, 99)
    ports.write(first_b, 4, 8)
    ports.write(stream_a, 4, 2)
    ports.write(stream_b, 4, 9)
    ports.write(stream_a, 4, 3)
    assert ports.words == {first_a: [1, 2, 3], first_b: [8, 9]}


@pytest.mark.parametrize('address,width,value', [
    (0x6000F000, 1, 0), (0x6000F000, 2, 0), (0x60310000, 8, 0),
    (0x6000F001, 4, 0), (0x6000F004, 4, 0), (0x60310004, 4, 0),
    (0x68310004, 4, 0), (0x60000000, 4, 0), (0x68000000, 4, 0),
    (0x6000F000, True, 0), (0x6000F000, 4, True),
    (0x6000F000, 4, -1), (0x6000F000, 4, 0x100000000),
    (False, 4, 0), ('0x6000f000', 4, 0),
])
def test_unknown_addresses_widths_and_values_trap_without_mutation(address, width, value):
    ports = DownloadPorts()
    before = ports.snapshot()
    with pytest.raises(Trap, match='Unsupported OT208 download write'):
        ports.write(address, width, value)
    assert ports.snapshot() == before


@pytest.mark.parametrize('address,width', [
    (first, width) for pair in ENDPOINTS for first in pair for width in (1, 2, 4)
] + [(0x6000F004, 4)])
def test_all_reads_remain_unsupported_including_after_a_write(address, width):
    ports = DownloadPorts()
    ports.write(ENDPOINTS[0][0], 4, 0xFFFFFFFF)
    before = ports.snapshot()
    with pytest.raises(Trap, match='receiver reads and status are UNKNOWN'):
        ports.read(address, width)
    assert ports.snapshot() == before


def test_overflow_traps_and_restart_keeps_previous_digest_without_implying_completion():
    ports = DownloadPorts(max_words=1023, history_limit=1, recent_limit=2)
    first, stream = ENDPOINTS[0]
    ports.write(first, 4, 0)
    for value in range(1, 1023):
        ports.write(stream, 4, value)
    before = ports.snapshot()
    with pytest.raises(Trap, match='exceeds configured maximum'):
        ports.write(stream, 4, 1023)
    assert ports.snapshot() == before
    ports.write(first, 4, 0x1234)
    endpoint = ports.snapshot()['endpoints'][0]
    assert endpoint['transfer'] == 2 and endpoint['word_count'] == 1
    prior = endpoint['previous_transfers'][0]
    assert prior['word_count'] == 1023
    assert prior['sha256_le32'] == sha256(packed(range(1023))).hexdigest()
    assert prior['recent_words'] == [1021, 1022]
    assert prior['disposition'] == 'restarted; completion UNKNOWN'
    ports.write(first, 4, 0x5678)
    endpoint = ports.snapshot()['endpoints'][0]
    assert len(endpoint['previous_transfers']) == 1
    assert endpoint['previous_transfers'][0]['word_count'] == 1
    assert endpoint['previous_transfers'][0]['sha256_le32'] == sha256(packed([0x1234])).hexdigest()


def test_configurable_limit_can_accept_more_without_automatic_completion():
    ports = DownloadPorts(max_words=1024)
    first, stream = ENDPOINTS[1]
    ports.write(first, 4, 0)
    for value in range(1, 1024):
        ports.write(stream, 4, value)
    assert ports.snapshot()['endpoints'][1]['word_count'] == 1024
    assert ports.snapshot()['completion_status'] == 'UNKNOWN'


def test_snapshots_do_not_share_mutable_payload_or_history():
    ports = DownloadPorts()
    first, stream = ENDPOINTS[0]
    ports.write(first, 4, 1)
    ports.write(stream, 4, 2)
    ports.write(first, 4, 3)
    snapshot = ports.snapshot()
    snapshot['endpoints'][0]['recent_words'][0] = 0
    snapshot['endpoints'][0]['previous_transfers'][0]['recent_words'][0] = 0
    assert ports.snapshot()['endpoints'][0]['recent_words'] == [3]
    assert ports.snapshot()['endpoints'][0]['previous_transfers'][0]['recent_words'] == [1, 2]


@pytest.mark.parametrize('options', [
    {'max_words': 1022}, {'max_words': True}, {'max_words': '1023'},
    {'history_limit': 0}, {'history_limit': False},
    {'recent_limit': 0}, {'recent_limit': True},
])
def test_invalid_limits_rejected(options):
    with pytest.raises(ValueError):
        DownloadPorts(**options)
