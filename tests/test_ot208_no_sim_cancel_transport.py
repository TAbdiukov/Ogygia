"""Read-only real-image send observations; no host call peer is supplied."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest


@pytest.fixture(scope='module')
def capture():
    value=os.environ.get('OT208_NOSIM_CANCEL_TRANSPORT_RUN')
    if not value:pytest.skip('external actual native Cancel transport capture required')
    root=Path(value);proof=json.loads((root/'proof.json').read_text())
    assert proof['seed_sha256']=='766c7792b70e0491a05136e8d990f2e95c4aea96cbd9052cb713aefdb9c73638'
    assert sha256((root/'cancel-transport.ppst').read_bytes()).hexdigest()==proof['archive_sha256']=='398c958ddb8c2ee6b7654d7392c749d488a719a38bb5c28d8cd9cc3c64e01bd6'
    return root,proof


def test_native_cancel_sends_and_returns_are_observed_without_new_input(capture):
    _,p=capture
    assert p['result']=='native_cancel_transport_frame' and p['error'] is None
    assert p['source_changes']==[] and p['contacts_unchanged'] is True
    assert not p['new_contacts'] and not p['new_peer'] and not p['guest_patches']
    assert p['unreturned_sends']==0 and p['native_keys']==26 and p['frame_count']==68
    assert p['fullgraph_comparison']['equal'] is True
    assert p['fullgraph_comparison']['graph_nodes_a']==p['fullgraph_comparison']['graph_nodes_b']==23219
    events=p['packets']
    assert [e['message'] for e in events]==[0x8E7,0x8E8,0x8E7,0x8E8,0x991,0x992,0xA70,0xBFB]
    assert [e['cpu'] for e in events]==sorted(e['cpu'] for e in events)
    for e in events:
        raw=bytes.fromhex(e['local_parameter_hex'])
        assert len(raw)==e['local_parameter_size']==int.from_bytes(raw[2:4],'little')
        assert e['native_return']['status']==0
        assert e['native_return']['task']==e['current_tcb']
        assert e['native_return']['cpu']>e['cpu']


def test_both_native_cancel_requests_retain_exact_six_bytes(capture):
    events=capture[1]['packets']
    for i in (0,2):
        request,response=events[i:i+2]
        assert (request['source'],request['destination'])==(37,10)
        assert request['local_parameter_hex']=='010006000100'
        assert (response['source'],response['destination'])==(10,37)
        assert response['local_parameter_hex']=='01000400'
        assert response['cpu']<request['native_return']['cpu']
