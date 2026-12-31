"""Host-only U4 tests using generated files and the reference test client."""

from hashlib import sha256
import json
from pathlib import Path
import socket
from struct import pack
from types import SimpleNamespace

import pytest

from ot756_campaign import u4_campaign as u4
from test_wap_reference_receiver import client_connect, client_post, client_segments, client_uintvar


GUEST = dict(path='/UD/JAVA/FixtureA.JAR', size=308970, sha256='guest')


def modeled_post(wsp_size):
    # Synthetic headers are padded so the WSP prefix has the 95-byte U3 length.
    headers = b'\xa4x-fixture\0' + b'v' * 55 + b'\0'
    data_size = wsp_size - 95 - 67
    data = (bytes(range(256)) * ((data_size + 255) // 256))[:data_size]
    disposition = b'\x80filename\0FixtureAB.JAR\0name\0f\0'
    assert len(disposition) == 31
    part_headers = b'application/java-archive\0\xae\x1f' + client_uintvar(len(disposition)) + disposition
    part_headers += b'\xae\x01\x80'
    body = b'\x01' + client_uintvar(len(part_headers)) + client_uintvar(len(data)) + part_headers + data
    assert len(body) - len(data) == 67
    pdu = client_post(body, headers)
    assert len(pdu) == wsp_size
    return pdu, body, data


def test_prediction_and_capacity():
    model = u4.estimate(GUEST | {'path': '/UD/JAVA/FixtureAB.JAR'})
    assert (model['entity'], model['envelope'], model['wsp']) == (309037, 67, 309132)
    assert (model['entity_headroom'], model['wsp_headroom'], model['u3_pattern_segments']) == (211, 116, 227)
    assert model['segments'] == {'1401': 221, '1200': 258, '1450': 214}
    assert model['capacity'] == {'1000': 256000, '1200': 307200, '1450': 309248}


@pytest.mark.parametrize(('payload_size', 'wsp_size'), [(1450, 309132), (1200, 307200)])
def test_large_post_restores_mid_group_after_one_hour(tmp_path, monkeypatch, payload_size, wsp_size):
    now = 40.0

    def clock():
        return now

    monkeypatch.setattr(u4.u3, 'monotonic', clock)
    monkeypatch.setattr(u4.u3.wap, 'monotonic', clock)
    policy = u4.Policy(tmp_path, 'full', u4.SETTINGS)
    pdu, body, part = modeled_post(wsp_size)
    datagrams = list(client_segments(2, pdu, size=payload_size, group_size=3))
    assert len(datagrams) == (214 if payload_size == 1450 else 256)

    def bind(listener, client, batch):
        listener.bind(('127.0.0.1', 0))
        listener.setblocking(False)
        client.bind(('127.0.0.1', 0))
        client.settimeout(2)
        wire = u4.u3.Loopback(listener, policy.receiver(tmp_path / batch))
        wire.peer = client.getsockname()
        return wire

    def send(wire, client, packet, epoch):
        client.sendto(packet, wire.listener.getsockname())
        wire.pump(epoch)
        try:
            return u4.u3.wap.parse_datagram(client.recv(1600))
        except BlockingIOError:
            return None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        wire = bind(server, client, 'first')
        assert send(wire, client, client_connect(), 0).kind == u4.u3.wap.RESULT
        client.setblocking(False)
        for index, packet in enumerate(datagrams[:41]):
            reply = send(wire, client, packet, index+1)
            if index % 3 == 2:
                assert reply.psn == index
        assert wire.receiver.transactions[wire.peer, 2].group_start == 39
        assert wire.stats['received_bytes'] < len(body)
        client.sendto(datagrams[41], server.getsockname())
        wire.collect()
        checkpoint = tmp_path / 'transport.json'
        u4.u3.write_json(checkpoint, wire.snapshot())

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        wire = bind(server, client, 'restored')
        wire.restore(u4.u3.read_json(checkpoint))
        now += 3600
        wire.pump(42)
        assert wire.receiver.transactions[wire.peer, 2].group_start == 42
        assert u4.u3.wap.parse_datagram(client.recv(1600)).psn == 41
        client.setblocking(False)
        for index, packet in enumerate(datagrams[42:], start=42):
            reply = send(wire, client, packet, index+1)
            if index == len(datagrams)-1:
                assert reply.kind == u4.u3.wap.RESULT
            elif index % 3 == 2:
                assert reply.psn == index
        assert wire.stats['received_bytes'] == len(body)
        receipt, = (tmp_path / 'restored').glob('post-*/receipt.json')
        assert (receipt.parent / 'entity.bin').read_bytes() == body
        attachment, = json.loads(receipt.read_text(encoding='utf-8'))['parts']
        assert attachment['sha256'] == sha256(part).hexdigest()


def test_predicted_body_at_1200_exhausts_psns():
    pdu, _, _ = modeled_post(309132)
    outgoing = client_segments(2, pdu, size=1200, group_size=3)
    assert u4.u3.wap.parse_datagram(list(next(outgoing) for _ in range(256))[-1]).psn == 255
    with pytest.raises(ValueError, match='bytes must be in range'):
        next(outgoing)


@pytest.mark.parametrize('outcome', ['DELIVERED', 'DELIVERED_WITH_DIFFERENCES', 'NOT_DELIVERED',
                                     'STAGING_FAILED', 'INCONCLUSIVE'])
def test_summary_from_generated_status(tmp_path, outcome):
    status = dict(post_seen=True, staged_bytes=309037, entity_bytes=309037, staged_sha256='x', entity_sha256='x',
                  part_sha256='guest', guest_sha256='guest', reply_displayed=True)
    if outcome == 'DELIVERED_WITH_DIFFERENCES':
        status.update(part_sha256='wrong', reply_displayed=False)
    elif outcome == 'STAGING_FAILED':
        status.update(post_seen=False, stage_failed=True)
    elif outcome == 'NOT_DELIVERED':
        status.update(post_seen=False, received_bytes=20, datagrams_out=1)
    elif outcome == 'INCONCLUSIVE':
        status.update(post_seen=False, staged_bytes=None, caps_hit='total wall cap')
    elif outcome != 'DELIVERED':
        pytest.fail(f'Unexpected test outcome {outcome}')
    status['outcome'], status['differences'] = u4.stage_row(status)
    path = tmp_path / 'status.json'
    u4.u3.write_json(path, status)
    plan = u4.SETTINGS | dict(commit='test', guest=GUEST, prediction=u4.estimate(GUEST), host_sha256='guest')
    output = u4.summarize(tmp_path, plan, {'full': u4.u3.read_json(path)})
    assert output.startswith(f'Outcome: {outcome}\n')
    assert len(output.splitlines()) <= 70 and output.isascii()


def test_stall_and_disabled_stall():
    now = 0
    stall = u4.u3.Stall(7200, lambda: now)
    disabled = u4.u3.Stall(0, lambda: now)
    assert not stall.expired(1, 2, 3)
    assert not disabled.expired(1, 2, 3)
    now += 9000
    assert not stall.expired(1, 2, 3, deferred=True)
    now += 9000
    assert not stall.expired(1, 2, 3)
    now += 7200
    assert stall.expired(1, 2, 3)
    assert not disabled.expired(1, 2, 3)


@pytest.mark.parametrize(('queue', 'reclaim', 'pending', 'idle'), [
    (0, 0, None, True), (0, 5, None, True), (0, 6, None, True),
    (0, 3, None, False), (1, 5, None, False), (0, 6, object(), False),
])
def test_fixture_import_uses_native_reclaim_idle_states(monkeypatch, queue, reclaim, pending, idle):
    from ot756_campaign import settle_and_compare

    machine = SimpleNamespace(flash=SimpleNamespace(pending=pending))
    monkeypatch.setattr(settle_and_compare, 'queue_state', lambda _machine: (queue, reclaim))
    assert u4.storage_idle(machine) is idle


@pytest.mark.parametrize(('identifier', 'active_index', 'home'), [
    (27, 4, 27), (28, 4, 28), (556, 4, None), (28, 12, None),
])
def test_u4_identifies_home_from_the_native_active_header(identifier, active_index, home):
    from ot756.text_targets import ACTIVE_COUNT, ACTIVE_IDS, ROOTS

    values = {0x032A6959: b'\x0c', ACTIVE_COUNT: b'\x02',
              ACTIVE_IDS + 1: bytes((active_index,)), 0x03200002: identifier.to_bytes(2, 'little')}

    def read(address, size):
        data = values[address]
        assert len(data) == size
        return data

    def u32(address):
        assert address == ROOTS + 24 * active_index + 4
        return 0x03200002

    assert u4.home_view_on_native_stack(SimpleNamespace(read=read, u32=u32),
                                       u4.forms_class().home_views) == home


@pytest.mark.parametrize('initial_home', [27, 28])
@pytest.mark.parametrize('managed', [False, True], ids=['shared', 'u4'])
def test_wap_navigation_accepts_both_native_home_views(monkeypatch, initial_home, managed):
    import audit_ot756_openwave_wap as wap_navigation

    form_type = u4.forms_class() if managed else wap_navigation.WapNavigation
    form = form_type.__new__(form_type)
    form.m = SimpleNamespace(read=None)
    form.row = {}
    form.capture = lambda _stage: None
    form.await_browser_init = lambda: None
    form.icon_selection = lambda: (1, 1)
    monkeypatch.setattr(wap_navigation, 'browser_lifecycle', lambda _read: {})
    keys = []
    view = initial_home
    form.view_id = lambda: view

    def press(key):
        nonlocal view
        keys.append(key)
        if view == initial_home:
            view = wap_navigation.MAIN_MENU

    def wait(stage, ready, **_options):
        value = ready()
        assert value, stage
        return value

    form.press = press
    form.wait = wait
    form.start_wap()
    assert keys == ['select', 'select']
    assert form.row['initial_view'] == initial_home
    assert form_type.home_views == {27, 28}


def test_manifest_match_mismatch_and_missing(tmp_path):
    path = tmp_path / 'example.ppst'
    path.write_bytes(b'abc')
    identity = u4.file_info(path)
    assert u4.verify(path, identity) == identity
    with pytest.raises(ValueError, match='size mismatch'):
        u4.verify(path, identity | {'size': 0})
    with pytest.raises(ValueError, match='sha256 mismatch'):
        u4.verify(path, identity | {'sha256': 'wrong'})
    with pytest.raises(FileNotFoundError):
        u4.verify(Path(tmp_path / 'absent.ppst'), identity)


def test_corrupt_staged_pair_falls_back_to_verified_prepare(tmp_path):
    policy = u4.Policy(tmp_path, 'full', u4.SETTINGS)
    source = tmp_path / 'verified'
    source.mkdir()
    (source / 'guest.ppst').write_bytes(b'guest')
    (source / 'transport.json').write_bytes(b'{}')
    u4.u3.write_json(source / 'pair.json', dict(guest_sha256=u4.u3.digest(source / 'guest.ppst'),
                                                transport_sha256=u4.u3.digest(source / 'transport.json')))
    ready = policy.boundaries / 'prepare'
    staged = policy.boundaries / 'full-staged'
    policy.boundaries.mkdir()
    u4.preserve_pair(source, ready)
    u4.preserve_pair(source, staged)
    assert policy.select_pair(None, u4.SETTINGS) == staged
    (staged / 'transport.json').write_bytes(b'corrupt')
    assert policy.select_pair(None, u4.SETTINGS) == ready


def test_reuse_prepared_starts_new_campaign_with_verified_previous_boundary(tmp_path):
    source, target = tmp_path / 'previous', tmp_path / 'new'
    pair = source / 'boundaries/prepare'
    pair.mkdir(parents=True)
    target.mkdir()
    (source / 'work').mkdir()
    profile = {'fast_nor': False}
    runtime = SimpleNamespace(snapshot=lambda: profile)
    u4.u3.write_json(source / 'work/profile.json', {'profile': profile})
    inputs = {'state': {'sha256': 'input-state'}, 'firmware': {'sha256': 'input-firmware'}}
    plan = dict(inputs=inputs, commit='current', server_sdu=309248)
    original = plan | {'commit': 'older'}
    u4.u3.write_json(source / 'plan.json', original)
    prepared = {'epoch': 11, 'outcome': 'READY', 'wsp_state': 2}
    u4.u3.write_json(source / 'stages.json', {'prepare': prepared, 'small': {'outcome': 'NOT_DELIVERED'}})
    (pair / 'guest.ppst').write_bytes(b'guest')
    u4.u3.write_json(pair / 'transport.json', {'epoch': 11, 'receiver': {
        'post_tid': None, 'stats': {'received_bytes': 0}, 'sessions': [{'session_id': 1}],
    }})
    u4.u3.write_json(pair / 'pair.json', dict(epoch=11, guest_sha256=u4.u3.digest(pair / 'guest.ppst'),
                                              transport_sha256=u4.u3.digest(pair / 'transport.json')))
    first = {'epoch': 2, 'direction': 'out', 'data': '00'}
    u4.u3.write_json(pair / 'first-datagram.json', first)
    u4.reuse_prepared(target, source, plan, runtime)
    assert (target / 'u4-ready.ppst').read_bytes() == b'guest'
    assert u4.valid_pair(target / 'boundaries/prepare')
    assert u4.u3.read_json(target / 'stages.json') == {'prepare': prepared}
    assert u4.u3.read_json(source / 'plan.json') == original
    assert plan['commit'] == 'current' and plan['prepared_commit'] == 'older'
    with pytest.raises(ValueError, match='receiver limit'):
        u4.reuse_prepared(target, source, plan | {'server_sdu': 307200}, runtime)
    retry = tmp_path / 'full-only'
    retry.mkdir()
    with pytest.raises(ValueError, match='exact small POST'):
        u4.reuse_prepared(retry, source, plan, runtime, keep_small=True)
    size, body, _, part = u4.u3.CASES['U2']
    small = dict(outcome='DELIVERED', post_seen=True, reply_displayed=True,
                 entity_bytes=size, entity_sha256=body, part_sha256=part)
    u4.u3.write_json(source / 'stages.json', {'prepare': prepared, 'small': small})
    u4.reuse_prepared(retry, source, plan, runtime, keep_small=True)
    assert u4.u3.read_json(retry / 'stages.json') == {'prepare': prepared, 'small': small}


@pytest.mark.parametrize('variation', ['observed', 'nonfatal', 'other caller', 'no file lookup'])
def test_u4_recognizes_the_native_multipart_resize_failure(variation):
    sp, pool, extra = 0x0315BC7C, 0x032FC508, 0x030AEEA4
    frame = [0, 309037, 0, 0, 0, 0, 0, 0x03EEA2CF, 0, 0x03F3C4F3]
    if variation == 'nonfatal':
        frame[2] = 1
    if variation == 'other caller':
        frame[9] = 0x03ED2E37
    sentinel = u4.BROWSER_FREE_LIST
    memory = {
        (sp, 40): pack('<10I', *frame),
        (0x03398628, 16): pack('<4I', pool, 614400, extra, 262144),
        (extra, 12): pack('<3I', 193260, sentinel, pool),
        (pool, 12): pack('<3I', 8192, extra, sentinel),
    }
    machine = SimpleNamespace(cpu=SimpleNamespace(reg=lambda i: sp if i == 13 else 0),
                              read=lambda a, n: memory[a, n],
                              u32={sentinel + 8: extra, sentinel + 4: pool}.__getitem__,
                              pending=None)
    uri = 'file:/UD/JAVA/Example.JAR'
    form_type = u4.forms_class()
    form = form_type.__new__(form_type)
    form.trace = dict(path_probe=uri, lookup_urls=[] if variation == 'no file lookup' else [uri])
    form.m = machine
    stopped = []
    form.observe_failed_multipart_allocation(SimpleNamespace(emu_stop=lambda: stopped.append(True)),
                                             u4.MULTIPART_RESIZE_FAILURE, 2, None)
    if variation != 'observed':
        assert machine.pending is None and not stopped
        return
    assert stopped and machine.pending == ('stop', 'forms-staging-failed')
    assert form.trace['multipart_allocation_failure'] == dict(
        site='0x03ECBF2C', requested_bytes=309037, required_block_bytes=309052,
        heap_region_bytes=[614400, 262144], largest_free_block_bytes=193260)


def test_native_staging_stop_is_distinct_from_network_handoff():
    from ot756_campaign import openwave_forms as forms

    session = forms.FormRun.__new__(forms.FormRun)
    session.row = forms.new_row('F2')
    session.handoff = None
    session.focus_index = lambda _index: None
    session.press = lambda _key: None
    session.deferred_key_pending = lambda: False
    session.capture = lambda _stage: None
    session.run_epoch = lambda _stage: 'forms-staging-failed'
    trace = {'path_probe': 'file:/UD/JAVA/Example.JAR'}
    session.submit(6, trace)
    assert trace['status'] == 'BUILD FAILED'
    assert 'network' not in trace


def test_extra_openwave_arena_uses_a_native_free_block_and_reads_staged_payload():
    from ot756 import openwave_heap as heap
    from ot756.profile import OT756Profile
    from ot756_campaign.openwave_forms import FormRun

    class Memory:
        def __init__(self):
            self.descriptors = []

        def map(self, region):
            self.descriptors.append(region)

    class Machine:
        def __init__(self):
            self.profile = OT756Profile()
            self.memory = Memory()
            self.firmware = SimpleNamespace(sha256=heap.IMAGE_SHA256)
            self.remapped = True
            self.pending = self.device_transaction = self.halted = self._frame_poll_run = None
            self.contents = {}

        def read(self, address, size):
            return bytes(self.contents.get(i, 0) for i in range(address, address + size))

        def write(self, address, data):
            self.contents.update(enumerate(data, address))

        def u32(self, address):
            return int.from_bytes(self.read(address, 4), 'little')

        def w32(self, address, value):
            self.write(address, pack('<I', value))

        def trace(self, *_args, **_kwargs):
            pass

    machine = Machine()
    main, extra = 0x032FC508, 0x030AEEA4
    main_end, extra_end = main + 614400 - 4, extra + 262144 - 4
    machine.write(heap.HEAP, pack('<4I', main, 614400, extra, 262144))
    machine.w32(heap.WALK_HEAD, extra)
    machine.w32(extra_end, main + heap.HANDLE_BYTES | heap.END_TAG)
    machine.w32(main_end, heap.END_TAG)
    machine.write(heap.FREE_LIST, pack('<3I', 0, extra, extra))
    machine.write(extra, pack('<3I', 262140, heap.FREE_LIST, heap.FREE_LIST))
    before = machine.read(heap.HEAP, 16)

    assert 'large_openwave_heap' not in machine.profile.snapshot()
    heap.extend(machine)
    assert machine.profile.snapshot()['large_openwave_heap'] is True
    assert machine.memory.descriptors == [heap.REGION]
    assert machine.read(heap.HEAP, 16) == before
    assert machine.u32(main_end) == heap.BASE | heap.END_TAG
    assert machine.read(heap.BASE, 12) == pack('<3I', heap.SIZE - 4, extra, heap.FREE_LIST)

    # Declare the block split and handle header produced by the native allocator.
    payload = b'x' * 309037
    data = heap.BASE + heap.BLOCK_HEADER
    block_size = (len(payload) + 15) & ~3
    next_free = heap.BASE + block_size
    machine.w32(main, data)
    machine.write(heap.BASE, pack('<3I', 0x10001, main, len(payload)) + payload)
    machine.write(next_free, pack('<3I', heap.SIZE - block_size - 4, extra, heap.FREE_LIST))
    machine.w32(extra + 8, next_free)
    machine.w32(heap.FREE_LIST + 4, next_free)
    heap.validate(machine)
    session = FormRun.__new__(FormRun)
    session.m = machine
    assert session.handle_bytes(main, len(payload)) == (len(payload), payload)
    machine.w32(main_end, heap.END_TAG)
    with pytest.raises(ValueError, match='detached'):
        heap.validate(machine)


def test_extra_openwave_profile_is_used_only_for_full_post_checkpoint_restore(tmp_path):
    plan = dict(case='U3', firmware='firmware.bin', profile=str(tmp_path / 'work/profile.json'),
                total_seconds=86400, prepare_epochs=4096, observation_epochs=None, part_digest='jar')
    policy = u4.Policy(tmp_path, 'full', {'extra_openwave_heap': True})
    prepared = tmp_path / 'boundaries/prepare'
    live = tmp_path / 'full/checkpoints/pair-0001'
    for pair, effective in ((prepared, 'profile.json'), (live, 'profile-openwave-arena.json')):
        args = policy.driver_argv(plan, tmp_path / 'attempt', pair / 'guest.ppst', pair)
        assert Path(args[args.index('--profile') + 1]).name == effective


@pytest.mark.parametrize('typing_state', ['queued', 'posted', 'borrowed'])
def test_periodic_diagnostic_keeps_live_typing_and_saves_after_drain(tmp_path, monkeypatch, typing_state):
    from ot756 import text_input

    class Machine:
        pass

    machine = Machine()
    owner = SimpleNamespace(counts={'queued': 22, 'completed': 10},
                            busy=typing_state == 'borrowed',
                            pending=[ord('T')] if typing_state == 'queued' else [],
                            browser_outstanding={'codepoint': ord('M')} if typing_state == 'posted' else None)
    monkeypatch.setitem(text_input._owners, machine, lambda: owner)
    segment = u4.U4Segment.__new__(u4.U4Segment)
    segment.directory = tmp_path
    segment.plan = {'firmware': 'firmware.bin'}
    calls = []
    monkeypatch.setattr(u4.u3.Segment, 'save_diagnostic', lambda _segment, guest: calls.append(guest))
    monkeypatch.setattr(u4, 'paired_nor', lambda _firmware, _path: 'nor-hash')

    assert text_input.pending_input_progress(machine) == dict(
        completed=10, queued=22, browser_event_pending=typing_state == 'posted')
    segment.save_diagnostic(machine)
    assert not calls and not tuple(tmp_path.iterdir())
    assert text_input.pending_input_progress(machine)['completed'] == 10

    owner.pending.clear()
    owner.browser_outstanding = None
    owner.busy = False
    segment.save_diagnostic(machine)
    assert calls == [machine]
    assert u4.u3.read_json(tmp_path / 'periodic-diagnostic.nvram.json') == {'nvram_sha256': 'nor-hash'}


@pytest.mark.parametrize('action', u4.ACTIONS)
def test_dry_run_has_no_side_effects(action, tmp_path, monkeypatch, capsys):
    def unexpected(*_args, **_kwargs):
        pytest.fail('dry run attempted a socket, child process or run')

    monkeypatch.setattr(u4.u3, 'read_git', unexpected)
    monkeypatch.setattr(u4.u3, 'loopback_socket', unexpected)
    monkeypatch.setattr(u4, 'run_stages', unexpected)
    folder = tmp_path / 'will not be created'
    assert u4.main([action, '--directory', str(folder), '--dry-run']) == 0
    output = capsys.readouterr().out
    assert f'{action} --directory' in output
    assert 'driver.log' in output and 'receiver.log' in output and 'Dry run' in output
    inputs = next(line for line in output.splitlines() if line.startswith('Inputs:'))
    assert 'slot3.ppst' in inputs and '.ppnv' not in inputs
    assert ('MetalGear.jar' in inputs) == (action == 'audit')
    assert not folder.exists()


def test_resume_uses_seed_from_slot2_plan(tmp_path, capsys):
    state = tmp_path / 'renamed-checkpoint.ppst'
    u4.u3.write_json(tmp_path / 'plan.json', {
        'manifest_inputs': {'state': {'name': 'slot2.ppst'}},
        'paths': {'state': str(state), 'firmware': str(tmp_path / 'firmware.bin')},
    })
    assert u4.main(['resume', '--directory', str(tmp_path), '--dry-run']) == 0
    assert f'Inputs: {state}' in capsys.readouterr().out


def test_prepared_retry_defaults_to_the_seed_of_the_source_run(tmp_path, capsys):
    old_run = tmp_path / 'prior'
    old_run.mkdir()
    u4.u3.write_json(old_run / 'plan.json', {'manifest_inputs': {'state': {'name': 'slot2.ppst'}}})
    assert u4.main(['full', '--prepared-from', str(old_run), '--dry-run']) == 0
    inputs = next(line for line in capsys.readouterr().out.splitlines() if line.startswith('Inputs:'))
    assert 'slot2.ppst' in inputs and 'slot3.ppst' not in inputs


def test_slot3_refuses_external_nvram(tmp_path, capsys):
    nvram = tmp_path / 'custom.ppnv'
    assert u4.main(['preflight', '--nvram', str(nvram), '--dry-run']) == 1
    assert 'slot3.ppst contains the needed NOR' in capsys.readouterr().err


def test_193260_seed_selects_its_companion_archive_and_full_attachment(tmp_path, capsys):
    state = tmp_path / 'slot2_193260.ppst'
    archive = state.with_name('BjT_193260.jar')
    archive.touch()
    assert u4.main(['audit', '--state', str(state), '--dry-run']) == 0
    inputs = next(line for line in capsys.readouterr().out.splitlines() if line.startswith('Inputs:'))
    assert str(archive) in inputs and '.ppnv' not in inputs

    assert u4.main(['all', '--state', str(state), '--dry-run']) == 0
    output = capsys.readouterr().out
    manifest = u4.u3.read_json(u4.STATE_MANIFESTS[state.name])
    assert 'Full form attachment: file:/UD/JAVA/BjT_193260.JAR' in output
    assert f"--part-sha256 {manifest['guest']['sha256']}" in output
    assert '"extra_openwave_heap": false' in output
    assert str(archive) not in output


def test_193260_prepared_retry_uses_the_recorded_external_state(tmp_path, capsys):
    state = tmp_path / 'somewhere' / 'slot2_193260.ppst'
    u4.u3.write_json(tmp_path / 'plan.json', {
        'manifest_inputs': {'state': {'name': state.name}},
        'paths': {'state': str(state)},
    })
    assert u4.main(['full', '--prepared-from', str(tmp_path), '--dry-run']) == 0
    output = capsys.readouterr().out
    assert f'Inputs: {state}' in output
    assert 'file:/UD/JAVA/BjT_193260.JAR' in output
