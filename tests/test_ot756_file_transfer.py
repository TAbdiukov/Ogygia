"""Declared native returns test host ownership; they are not phone execution.

The external-image code guards run separately. File interpretation, native NOR
commits and cold-reset readback require the retained executable evidence.
"""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import pytest

from ot756 import file_transfer as module
from phoneemu.errors import Trap
from test_ot756_text_input import CPU, Machine
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.fixture
def host(monkeypatch, tmp_path):
    from ot756 import jpeg_codec
    # Mock payloads below describe native API ownership, not JPEG decoding.
    # Real codec/input preflight has separate tests outside this fixture.
    monkeypatch.setattr(jpeg_codec, 'decode', lambda *a: None)
    m = Machine()
    memory, hooks, writes = {}, {}, []
    def put(address, value, size=4):
        raw = value if type(value) is bytes else value.to_bytes(size, 'little')
        memory.update((address+i, byte) for i, byte in enumerate(raw))
    def read(address, size):
        return bytes(memory.get(address+i, 0) for i in range(size))
    def write(address, value):
        writes.append((address, bytes(value)))
        put(address, bytes(value))
    def add(*args, **kwargs):
        key = max(hooks, default=0)+1
        hooks[key] = (args, kwargs)
        return key
    m.read, m.write, m.cpu = read, write, CPU()
    m.uc = SimpleNamespace(hook_add=add, hook_del=hooks.pop, emu_stop=lambda: None)
    m.pending = m.device_transaction = m.halted = None
    m.remapped, m.quanta, m.irq_entries, m.milestones = True, 12, 7, {}
    m.flash = SimpleNamespace(read_only=False, path=tmp_path/'phone.nv')
    queue_handle = 0x03162000
    put(0x03161594, queue_handle)
    put(queue_handle + 0x1E, queue_handle & 0xFFFF, 2)
    put(queue_handle + 0x20, ~queue_handle & 0xFFFF, 2)
    m.board = SimpleNamespace(interrupts=SimpleNamespace(depth=0))
    m.memory = SimpleNamespace(descriptors=(
        SimpleNamespace(base=0, size=0x60000, permissions='rw'),
        SimpleNamespace(base=0x03000000, size=0x3CEBB8, permissions='rw')))
    m.trace = lambda *a, **k: None
    base, size, sp, tcb, channel = 0x34CF8, 0x1F40, 0x36BD8, 0x1BBC, 0x03149A40
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
        (0x2D30, tcb), (tcb+0x18, base), (tcb+0x1C, size),
        (base, module.GUI_ENTRY), (base+size-12, 0x03B80EF3),
        (0x03B848A8, 40), (0x03B848B0, 0x031496A8)):
        put(address, value)
    for index, value in enumerate((sp+32, 0x100, channel+12, 0, 0, 0, 0, 0x03E3D6A3)):
        put(sp+4*index, value)
    put(sp+32, b'\1'+bytes(11))
    put(sp+44, module.GUI_POLL_RETURN)
    put(module.GUI_CHANNEL, (channel-0x031496A8)//0x28, 2)
    put(sp-module.SCRATCH, bytes(range(256))*4)
    for register, value in ((4, channel), (7, sp+32), (13, sp), (15, module.BOUNDARY)):
        m.cpu.set_reg(register, value)
    service = module.NativeFileTransfer(m)
    monkeypatch.setattr(service, '_code', lambda: None)
    monkeypatch.setattr(module, 'architecture',
        lambda cpu, saved=None: deepcopy(vars(cpu) if saved is None else saved))
    yield SimpleNamespace(m=m, s=service, memory=memory, writes=writes, hooks=hooks,
        put=put, sp=sp, tcb=tcb, channel=channel, root=tmp_path,
        set_queue=lambda count: put(queue_handle + 0x1C, count, 2))
    service.close()


def start(h, payload=b'nonblank JPEG test bytes', name='Landscape.jpg'):
    path = h.root/name
    path.write_bytes(payload)
    h.s.request(path)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    h.m.pending = None
    assert h.s.after_run(h.s._begin_token) == 'budget_exhausted'
    return h.s.active['owner']['scratch']


def returned(h, result=0, *, count=None, data=None, handle=None, identity=None):
    scratch = h.s.active['owner']['scratch']
    if count is not None:
        h.put(scratch+136, count)
    if data is not None:
        h.put(scratch+256, data)
    if handle is not None:
        h.put(scratch+128, handle, 1)
    if identity is not None:
        h.put(scratch+132, identity)
    h.m.cpu.set_reg(0, result)
    h.m.cpu.set_reg(13, scratch)
    h.m.cpu.set_reg(15, module.BOUNDARY)
    h.m.quanta += 1
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._return_token)
    h.m.pending = None
    return h.s.after_run(h.s._return_token)


def drain_idle(h):
    assert h.s.active['phase'] == 'flush_query'
    returned(h, count=0)


def jpeg_payload(*, progressive=False):
    from PIL import Image
    image = Image.new('RGB', (16, 12))
    image.putdata([(x*17, y*23, (x+y)*9) for y in range(12) for x in range(16)])
    output = BytesIO()
    image.save(output, format='JPEG', quality=90, progressive=progressive)
    return output.getvalue()


def test_real_nonblank_jpeg_preflight_preserves_original_file_bytes(tmp_path):
    from ot756.jpeg_codec import decode
    payload = jpeg_payload()
    path = tmp_path/'Gradient.jpeg'
    path.write_bytes(payload)
    prepared = module.prepare_file(path)
    assert prepared['payload'] == payload and path.read_bytes() == payload
    assert prepared['path'] == '/UD/PHO/IMA/Gradient.JPG'
    assert prepared['sha256'] == sha256(payload).hexdigest()
    decoded = decode(payload)
    assert decoded[0:2] == (16, 12)
    assert len(set(decoded[2])) > 16


@pytest.mark.parametrize('payload', (b'not JPEG', b'\xff\xd8\xff\xd9'))
def test_corrupt_jpeg_preflight_rejects_before_native_creation(tmp_path, payload):
    path = tmp_path/'Broken.jpg'
    path.write_bytes(payload)
    with pytest.raises(ValueError, match='supported baseline JPEG'):
        module.prepare_file(path)
    assert path.read_bytes() == payload


def test_progressive_and_truncated_jpegs_reject_before_native_creation(tmp_path):
    path = tmp_path/'Unsupported.jpg'
    for payload in (jpeg_payload(progressive=True), jpeg_payload()[:-2]):
        path.write_bytes(payload)
        with pytest.raises(ValueError, match='supported baseline JPEG'):
            module.prepare_file(path)
        assert path.read_bytes() == payload


@pytest.mark.parametrize('name', ('a.txt', '.jpg', 'bad.name.jpg', 'badé.jpg', 'x'*37+'.jpg'))
def test_unrepresentable_media_names_refuse_before_guest_mutation(host, name):
    h = host
    path = h.root/name
    path.write_bytes(b'bytes')
    before = deepcopy(vars(h.m.cpu)), dict(h.memory)
    with pytest.raises(ValueError):
        h.s.request(path)
    assert not h.s.busy and before == (vars(h.m.cpu), h.memory)
    assert not h.hooks and not h.writes


def test_empty_and_oversized_files_refuse_without_truncating(host):
    h = host
    path = h.root/'big.jpg'
    for payload in (b'', bytes(module.MAX_BYTES+1)):
        path.write_bytes(payload)
        with pytest.raises(ValueError):
            h.s.request(path)
        assert not h.s.busy and not h.hooks and not h.writes
        assert path.read_bytes() == payload


@pytest.mark.parametrize(('suffix', 'media', 'max_stem'), (
    ('XHTML', 37, 39), ('WML', 38, 41), ('WMLC', 39, 40), ('WMLSC', 40, 39),
))
def test_document_name_and_size_use_native_component_limits(tmp_path, suffix, media, max_stem):
    source = tmp_path/'archive.jar'
    payload = b'PK\x03\x04' + bytes(module.MAX_DOCUMENT_BYTES - 4)
    source.write_bytes(payload)
    name = 'x' * max_stem + '.' + suffix.lower()
    with pytest.raises(ValueError, match='Enable the experimental'):
        module.prepare_file(source, document_import=False, document_name=name)
    prepared = module.prepare_file(source, document_name=name)
    assert (prepared['category'], prepared['media'], prepared['payload']) == (30, media, payload)
    assert prepared['path'] == '/UD/HTML/' + 'x' * max_stem + '.' + suffix
    for bad in ('x' + name, '.' + suffix, ('é' * max_stem) + '.' + suffix, 'x\0.' + suffix):
        with pytest.raises(ValueError, match='filename limits'):
            module.prepare_file(source, document_import=True, document_name=bad)
    source.write_bytes(payload + b'!')
    with pytest.raises(ValueError, match='262,144 bytes'):
        module.prepare_file(source, document_import=True, document_name=name)


def test_document_enabled_by_default_uses_native_create_and_verifies_through_eof(host, monkeypatch):
    h = host
    payload = b'PK\x03\x04arbitrary bytes'
    source = h.root/'source.jar'
    source.write_bytes(payload)
    monkeypatch.setattr(h.s, '_java_code', lambda: pytest.fail('document import used Java'))
    name = 'archive* / . ? " : , \\ > < ; |.xhtml'
    h.s.request(source, document_name=name)
    stem = 'archive' + '- - - - - - - - - - - -'
    final_path = '/UD/HTML/' + stem + '.XHTML'
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    s = h.s.active['owner']['scratch']
    assert h.m.cpu.reg(15) == module.CREATE
    assert [h.m.cpu.reg(i) for i in range(4)] == [s + 64, 30, 0, 37]
    assert h.m.read(s + 64, len(stem) + 1) == stem.encode() + b'\0'
    returned(h, handle=3, identity=0x80012345)
    assert h.m.read(s + 256, len(payload)) == payload
    returned(h, count=len(payload))
    assert h.s.active['phase'] == 'close'
    returned(h)
    drain_idle(h)
    assert h.s.active['phase'] == 'verify_open'
    assert h.m.read(s + 64, len(final_path) + 1) == final_path.encode() + b'\0'
    returned(h, handle=4)
    returned(h, count=len(payload), data=payload)
    returned(h, count=0)
    returned(h)
    drain_idle(h)
    assert h.s.last_result['path'] == final_path
    assert h.s.last_result['durable'] and h.s.last_result['verification_complete']
    assert len(h.s.last_result['native_flush_history']) == 2
    assert not h.s.last_result.get('java_install_requested')


def test_document_toggle_keeps_existing_name_rejection(host):
    h = host
    source = h.root/'existing.XHTML'
    source.write_bytes(b'archive')
    h.s.document_import = False
    with pytest.raises(ValueError, match='Choose a JPG'):
        h.s.request(source)
    assert not h.hooks and not h.writes
    h.s.document_import = True
    start(h, b'archive', source.name)
    returned(h, result=5)
    assert h.s.last_result['rejected'] and h.s.last_result['accepted'] == 0
    assert not h.s.last_result['durable'] and not h.s.busy


def test_input_is_frozen_and_native_creator_receives_typed_stack_arguments(host):
    h = host
    path = h.root/'Holiday.jpeg'
    payload = bytes(range(200))
    path.write_bytes(payload)
    h.s.request(path)
    path.write_bytes(b'changed after selection')
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    s = h.s.active['owner']['scratch']
    assert h.s.active['request']['payload'] == payload
    assert [h.m.cpu.reg(i) for i in range(4)] == [s+64, 9, 0, 15]
    assert h.m.read(s, 12) == b'\0'*4+(s+128).to_bytes(4, 'little')+(s+132).to_bytes(4, 'little')
    assert h.m.read(s+64, 8) == b'Holiday\0'
    assert h.m.read(s+128, 1) == b'\xff' and h.m.read(s+132, 4) == b'\xff'*4
    assert h.m.cpu.reg(15) == module.CREATE
    assert h.m.cpu.reg(13) == s and h.m.cpu.reg(14) == module.BOUNDARY|1
    assert h.s.active['request']['path'] == '/UD/PHO/IMA/Holiday.JPG'


def test_streaming_close_native_readback_eof_and_complete_restoration(host):
    h = host
    payload = bytes(range(256))*5+b'final'
    original_cpu, original_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    s = start(h, payload)
    returned(h, handle=3, identity=0x80012345)
    offset = 0
    while h.s.active['phase'] == 'write':
        count = min(module.CHUNK, len(payload)-offset)
        assert [h.m.cpu.reg(i) for i in range(4)] == [3, s+256, count, s+136]
        assert h.m.read(s+256, count) == payload[offset:offset+count]
        returned(h, count=count)
        offset += count
    assert h.s.active['phase'] == 'close' and h.m.cpu.reg(15) == module.CLOSE
    returned(h)
    drain_idle(h)
    assert h.s.active['phase'] == 'verify_open'
    assert h.m.read(s+64, len('/UD/PHO/IMA/Landscape.JPG')+1) == b'/UD/PHO/IMA/Landscape.JPG\0'
    assert [h.m.cpu.reg(i) for i in range(4)] == [s+64, s+128, 1, 0o700]
    returned(h, handle=5)
    offset = 0
    while offset < len(payload):
        count = min(module.CHUNK, len(payload)-offset)
        assert h.m.cpu.reg(0) == 5
        # Last request asks for one extra byte to expose a longer native file.
        assert h.m.cpu.reg(2) == min(module.CHUNK, len(payload)-offset+1)
        returned(h, count=count, data=payload[offset:offset+count])
        offset += count
    assert h.s.active['phase'] == 'read' and h.m.cpu.reg(2) == 1
    returned(h, count=0)
    assert h.s.active['phase'] == 'verify_close'
    h.m.cpu.banks['irq'] = [1, 2]
    h.m.cpu.cp15['control'] = 0
    h.m.irq_entries += 2
    returned(h)
    drain_idle(h)
    assert h.s.last_result['status'] == 'PASS' and h.s.last_result['verified'] == len(payload)
    assert h.s.last_result['sha256'] == sha256(payload).hexdigest()
    assert h.s.last_result['native_irq_entries'] == 2
    assert h.s.last_result['durable'] is True
    assert len(h.s.last_result['native_flush_history']) == 2
    assert not h.s.busy and not module.borrowed(h.m)
    assert vars(h.m.cpu) == original_cpu and h.memory == original_memory


@pytest.mark.parametrize('failure', ('short-write', 'write-error', 'read-mismatch', 'extra-byte'))
def test_failed_native_transport_or_readback_closes_without_success(host, failure):
    h = host
    payload = b'abcdefgh'
    original_cpu = deepcopy(vars(h.m.cpu))
    start(h, payload)
    returned(h, handle=3, identity=0x80012345)
    if failure == 'short-write':
        returned(h, count=3)
    elif failure == 'write-error':
        returned(h, result=0x10003472)
    else:
        returned(h, count=len(payload))
        returned(h)
        drain_idle(h)
        returned(h, handle=4)
        if failure == 'read-mismatch':
            returned(h, count=len(payload), data=b'badbytes')
        else:
            returned(h, count=len(payload), data=payload)
            returned(h, count=1, data=b'!')
    assert h.s.active['phase'] == 'error_close'
    assert h.m.cpu.reg(15) == module.CLOSE
    returned(h)
    drain_idle(h)
    assert h.s.last_result['status'] == 'FAIL' and h.s.last_result['error']
    assert not h.s.busy and vars(h.m.cpu) == original_cpu


def test_duplicate_creator_refusal_restores_without_write_or_removal(host):
    h = host
    original_cpu, original_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    start(h)
    returned(h, result=5)
    assert h.s.last_result['status'] == 'FAIL' and not h.s.busy
    assert 'create failed' in h.s.last_result['error']
    assert original_cpu == vars(h.m.cpu) and original_memory == h.memory


@pytest.mark.parametrize('phase', ('close', 'verify_close', 'error_close'))
def test_native_close_failure_retains_unresolved_handle_and_requires_reset(host, phase):
    h = host
    original_cpu = deepcopy(vars(h.m.cpu))
    start(h, b'payload')
    returned(h, handle=3, identity=0x80012345)
    if phase == 'error_close':
        returned(h, result=0x10003472)
    else:
        returned(h, count=7)
        if phase == 'verify_close':
            returned(h)
            drain_idle(h)
            returned(h, handle=4)
            returned(h, count=7, data=b'payload')
            returned(h, count=0)
    assert h.s.active['phase'] == phase
    with pytest.raises(Trap, match='close'):
        returned(h, result=0x10003464)
    assert h.m.halted and module.borrowed(h.m)
    assert h.s.active['handle'] is not None and h.s.last_result is None
    assert vars(h.m.cpu) != original_cpu
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)


def test_native_queued_work_requires_real_sleep_then_fresh_idle_query(host):
    h = host
    start(h, b'payload')
    returned(h, handle=3, identity=0x80012345)
    returned(h, count=7)
    returned(h)
    started = h.s.active['flush_started']
    assert h.s.active['phase'] == 'flush_query'
    assert h.m.cpu.reg(15) == module.FLUSH_QUERY
    returned(h, count=2)  # Queue still owns native writes.
    assert h.s.active['phase'] == 'flush_sleep'
    assert h.m.cpu.reg(15) == module.SLEEP and h.m.cpu.reg(0) == 100
    assert h.s.active['flush_started'] == started
    # Sleep's return register is not a filesystem result.
    returned(h, result=0x12345678)
    assert h.s.active['phase'] == 'flush_query' and h.s.last_result is None
    assert h.m.read(h.sp-module.SCRATCH+136, 1) == b'\xff'
    returned(h, count=1)  # Queue empty, worker still processing.
    returned(h)
    returned(h, count=3)  # Both busy sources remain distinct observations.
    returned(h)
    drain_idle(h)
    assert h.s.active['phase'] == 'verify_open'
    assert h.s.active['flush_started'] == started
    record = h.s.active['flush_history'][0]
    assert record['queries'] == 4 and record['sleeps'] == 3
    assert record['busy'] == {0: 1, 1: 1, 2: 1, 3: 1}


def test_verify_existing_is_distinct_and_never_calls_creator_or_writer(host):
    h = host
    payload = b'existing'
    path = h.root/'Stored.jpg'
    path.write_bytes(payload)
    original_cpu, original_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    h.s.verify_existing(path)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.active['phase'] == 'flush_query'
    drain_idle(h)
    assert h.s.active['phase'] == 'verify_lookup'
    assert h.m.cpu.reg(15) == module.LOOKUP
    returned(h, identity=0x80012345)
    assert h.s.active['phase'] == 'verify_open'
    returned(h, handle=4)
    returned(h, count=len(payload), data=payload)
    returned(h, count=0)
    returned(h)
    assert h.s.active['phase'] == 'flush_query' and h.s.last_result is None
    drain_idle(h)
    assert h.s.last_result['operation'] == 'verify-existing'
    assert h.s.last_result['status'] == 'PASS' and h.s.last_result['durable'] is True
    assert h.s.last_result['file_id'] == 0x80012345
    assert vars(h.m.cpu) == original_cpu and h.memory == original_memory


@pytest.mark.parametrize('busy', (4, 0xFF))
def test_unknown_or_unwritten_flush_mask_is_diagnostic(host, busy):
    h = host
    path = h.root/'Stored.jpg'
    path.write_bytes(b'existing')
    h.s.verify_existing(path)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    with pytest.raises(Trap, match='unknown busy mask'):
        returned(h, count=busy)
    assert module.borrowed(h.m) and h.s.last_result is None


def test_idle_filesystem_cannot_claim_durability_with_unfinished_nor(host):
    h = host
    start(h, b'payload')
    returned(h, handle=3, identity=0x80012345)
    returned(h, count=7)
    returned(h)
    h.m.flash.pending = {'kind': 'program'}
    with pytest.raises(Trap, match='unfinished NOR work'):
        drain_idle(h)
    assert module.borrowed(h.m) and h.s.last_result is None


def test_flush_budget_is_continuous_across_short_calls_and_return_handoffs(host):
    h = host
    start(h, b'payload')
    returned(h, handle=3, identity=0x80012345)
    returned(h, count=7)
    returned(h)
    started = h.s.active['flush_started']
    returned(h, count=2)
    h.m.quanta = started+h.s.MAX_FLUSH-2
    returned(h)  # The new query must not reset the aggregate deadline.
    assert h.s.active['call_started'] > started
    with pytest.raises(Trap, match='total bounded work allowance'):
        returned(h, count=0)
    assert module.borrowed(h.m) and h.s.last_result is None


@pytest.mark.parametrize('change', ('mode', 'depth', 'gate', 'irq', 'pool', 'stack', 'task', 'frame', 'output',
    'receive-return', 'gui-return', 'gui-channel'))
def test_foreign_or_unowned_receive_refuses_before_stack_borrow(host, change):
    h = host
    path = h.root/'test.jpg'
    path.write_bytes(b'payload')
    h.s.request(path)
    if change == 'mode': h.m.cpu.cpsr = 0x13
    elif change == 'depth': h.put(0x2D35, 1, 1)
    elif change == 'gate': h.put(0x2D34, 1, 1)
    elif change == 'irq': h.m.board.interrupts.depth = 1
    elif change == 'pool': h.put(0x664, 49)
    elif change == 'stack': h.m.cpu.set_reg(13, 0x34D00)
    elif change == 'task': h.put(0x34CF8, 0x03B477ED)
    elif change == 'frame': h.put(h.sp+8, 0)
    elif change == 'receive-return': h.put(h.sp+28, module.RECEIVE_RETURN+4)
    elif change == 'gui-return': h.put(h.sp+44, 0x03DF5CAB)
    elif change == 'gui-channel': h.put(module.GUI_CHANNEL, 0, 2)
    else: h.m.cpu.set_reg(7, h.sp-16)
    before = deepcopy(vars(h.m.cpu)), dict(h.memory)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending is None and not module.borrowed(h.m)
    assert before == (vars(h.m.cpu), h.memory) and not h.writes


@pytest.mark.parametrize('change', ('frame', 'output', 'lifetime', 'gui-return', 'gui-channel'))
def test_changed_retained_owner_stops_without_cpu_reconstruction(host, change):
    h = host
    start(h)
    if change == 'frame': h.put(h.sp, 0)
    elif change == 'output': h.put(h.sp+32, 0)
    elif change == 'gui-return': h.put(h.sp+44, 0x03DF5CAB)
    elif change == 'gui-channel': h.put(module.GUI_CHANNEL, 0, 2)
    else: h.put(0x34CF8+0x1F40-12, 0)
    with pytest.raises(Trap, match='retained receive'):
        returned(h, result=5)
    assert h.m.halted and module.borrowed(h.m)
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)


def test_save_cancels_queued_selection_but_never_archives_active_host_input(host):
    h = host
    path = h.root/'test.jpg'
    path.write_bytes(b'payload')
    h.s.request(path)
    module.before_save(h.m)
    assert not h.s.busy and h.s.last_result['status'] == 'CANCELLED'
    assert h.s.progress['stage'] == 'cancelled' and not h.writes and not module.borrowed(h.m)
    start(h)
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)
    h.s.close()
    with pytest.raises(ValueError, match='interrupted'):
        module.NativeFileTransfer(h.m)


@pytest.mark.parametrize('during_create', [False, True], ids=['write', 'create'])
def test_cancel_closes_native_handle_drains_and_restores_without_verification(host, during_create):
    h = host
    cpu, memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    start(h, bytes(1300))
    if not during_create:
        returned(h, handle=3, identity=0x80000677)
    assert h.s.progress['can_cancel'] and h.s.cancel()
    assert h.s.progress['cancelling'] and not h.s.cancel()
    if during_create:
        returned(h, handle=3, identity=0x80000677)
    else:
        returned(h, count=512)
    assert h.s.active['phase'] == 'close' and h.m.cpu.reg(0) == 3
    returned(h)
    returned(h, count=2)
    assert h.s.active['phase'] == 'flush_sleep' and module.borrowed(h.m)
    returned(h)
    drain_idle(h)
    assert h.s.last_result['status'] == 'CANCELLED' and not h.s.last_result['durable']
    assert h.s.last_result['accepted'] == (0 if during_create else 512) and h.s.last_result['verified'] == 0
    assert not h.s.busy and not module.borrowed(h.m) and h.m.halted is None
    assert cpu == vars(h.m.cpu) and memory == h.memory


def test_cancel_after_dispatching_final_write_leaves_verification_running(host):
    start(host, bytes(512))
    returned(host, handle=3, identity=0x80000677)
    assert not host.s.progress['can_cancel'] and not host.s.cancel()
    returned(host, count=512)
    returned(host)
    drain_idle(host)
    assert host.s.active['phase'] == 'verify_open' and not host.s.cancel()


def test_save_refuses_a_stop_handoff_before_the_scratch_borrow(host):
    h = host
    path = h.root/'test.jpg'
    path.write_bytes(b'payload')
    h.s.request(path)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)
    assert h.s.requested is not None and not h.writes


@pytest.fixture
def sleeping_gui(host, monkeypatch):
    h = host
    saved = h.sp-0x50
    for offset, value in ((0, h.tcb), (8, h.tcb), (0x24, 0x03B80F27),
            (0x2C, 0x03B81297), (0x30, h.channel+12), (0x34, 0x03B8126D),
            (0x38, h.sp+32), (0x3C, 0x03B7FCEB), (0x40, h.channel),
            (0x4C, 0x1B94B), (0x50, h.sp+32), (0x58, h.channel+12),
            (0x6C, module.RECEIVE_RETURN)):
        h.put(saved+offset, value)
    h.put(h.tcb+0x14, saved)
    h.put(h.tcb+0x20, h.channel+12)
    h.put(h.tcb+0x29, 4, 1)
    h.put(h.channel+12, 0x10001)
    h.put(h.channel+16, h.tcb)
    from ot756.gui_wake import GUI_TIMER_RECEIPTS
    for address in GUI_TIMER_RECEIPTS:
        h.put(address, 0xFFFF, 2)

    worker, base, sp, channel = 0x1EBC, 0x0314B0D4, 0x0314B334, 0x031496A8
    for address, value in ((worker+0x18, base), (worker+0x1C, 0x2BC),
                           (base, 0x03B8074D), (0x2D30, worker), (sp, sp+32),
                           (sp+8, channel+12), (sp+28, 0x03B80781)):
        h.put(address, value)
    h.put(sp-8, b'WAKE-OLD')
    for register, value in ((4, channel), (7, sp+32), (13, sp)):
        h.m.cpu.set_reg(register, value)
    monkeypatch.setattr(h.s, '_wake_code', lambda: None)
    source = h.root/'Test.jpg'
    source.write_bytes(b'payload')
    h.s.request(source)
    h.worker_sp, h.gui_saved = sp, saved
    return h


def test_sleeping_gui_wakes_once_through_original_timer_before_import(sleeping_gui):
    h = sleeping_gui
    origin, memory = h.m.cpu.save(), dict(h.memory)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.active['phase'] == 'gui_wake' and h.s.progress['stage'] == 'waiting'
    assert h.m.cpu.reg(15) == module.GUI_TIMER
    assert tuple(h.m.cpu.reg(i) for i in range(4)) == (1, 3, 0, 1)
    assert h.m.read(h.worker_sp-8, 4) == b'\3\0\0\0'
    assert module.borrowed(h.m)
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)

    returned(h, result=0x31)
    assert h.s.busy and not module.borrowed(h.m) and h.s.active is None
    assert vars(h.m.cpu) == origin and h.memory == memory
    assert h.s.requested['wake_timer_id'] == 0x31
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending is None  # A later worker receive cannot book another timer.

    h.put(0x2D30, h.tcb)
    for register, value in ((4, h.channel), (7, h.sp+32), (13, h.sp)):
        h.m.cpu.set_reg(register, value)
    packet = bytearray(24)
    packet[12:16] = (0x6000).to_bytes(4, 'little')
    packet[16:18] = b'\x31\0'
    packet[20:22] = b'\x01\x03'
    h.put(h.sp+36, 0x03002000)
    h.put(0x03002000, bytes(packet))
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.active['phase'] == 'create'
    h.put(0x03002000+20, 2, 1)
    with pytest.raises(Trap, match='GUI timer packet changed'):
        returned(h, result=5)


def test_cancel_during_wake_restores_worker_before_retiring_queued_file(sleeping_gui):
    h = sleeping_gui
    cpu, memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.cancel() and module.borrowed(h.m) and h.s.last_result is None
    returned(h, result=0x31)
    assert h.s.last_result['status'] == 'CANCELLED' and h.s.last_result['accepted'] == 0
    assert not h.s.busy and not module.borrowed(h.m)
    assert cpu == vars(h.m.cpu) and memory == h.memory


@pytest.mark.parametrize('alteration', ('unproven-wait', 'bad-timer-id', 'gui-ran'))
def test_wake_refuses_unproved_wait_and_unsafe_return(sleeping_gui, alteration):
    h = sleeping_gui
    if alteration == 'unproven-wait':
        h.put(h.gui_saved+0x24, 0, 4)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    if alteration == 'unproven-wait':
        assert h.m.pending is None and not h.writes and not module.borrowed(h.m)
        return
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    with pytest.raises(Trap, match='reboot required'):
        if alteration == 'bad-timer-id':
            returned(h, result=0xFFFF)
        else:
            h.put(0x2D30, h.tcb)
            h.s._guard(h.m.uc, 0x12340, 2, None)
    assert module.borrowed(h.m) and not h.s.requested['wake_timer_id']


@pytest.mark.parametrize('owner', ('at', 'typing'))
def test_another_active_native_borrow_prevents_file_admission(host, owner):
    from ot756 import native_at, text_input
    h = host
    registry = native_at._borrowed if owner == 'at' else text_input._borrowed
    registry[h.m] = True
    try:
        assert h.s._owner() is None
        assert not h.writes
    finally:
        del registry[h.m]


def test_file_borrow_excludes_both_other_native_api_adapters(host):
    from ot756 import native_at, text_input
    h = host
    module._borrowed[h.m] = True
    at = native_at.NativeATService(h.m)
    typing = text_input.NativeTextInput.__new__(text_input.NativeTextInput)
    typing.machine, typing.cpu = h.m, h.m.cpu
    try:
        assert at._owner() is None
        # No text-target metadata is needed: existing file ownership refuses
        # before the typing adapter is permitted to inspect a native target.
        assert typing._safe_boundary() is None
        assert not h.writes
    finally:
        del module._borrowed[h.m]
        at.close()


@pytest.mark.parametrize('state', ('off', 'halted', 'read-only', 'nonpersistent'))
def test_unavailable_storage_or_power_refuses_before_file_read(host, state):
    h = host
    if state == 'off': h.m.milestones['POWER_OFF'] = True
    elif state == 'halted': h.m.halted = 'diagnostic'
    elif state == 'read-only': h.m.flash.read_only = True
    else: h.m.flash.path = None
    with pytest.raises(ValueError):
        h.s.request(h.root/'missing.jpg')
    assert not h.s.busy and not h.hooks and not h.writes


def test_queued_wait_times_out_without_patching_a_receive_owner(host):
    h = host
    path = h.root/'test.jpg'
    path.write_bytes(b'payload')
    h.s.request(path)
    h.m.quanta += h.s.MAX_WAIT
    assert h.s.after_run('budget_exhausted') == 'budget_exhausted'
    assert not h.s.busy and h.s.last_result['status'] == 'FAIL'
    assert not h.writes and not module.borrowed(h.m)


def test_import_admission_waits_for_zero_and_rechecks_at_native_handoff(host):
    h = host
    path = h.root/'Queued.jpg'
    path.write_bytes(b'payload')
    h.set_queue(42)
    h.s.request(path)
    assert h.s.progress['stage'] == 'queue' and h.s.progress['queue_length'] == 42
    assert '12-entry main menu' in h.s.progress['detail'] and 'D-pad' in h.s.progress['detail']
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending is None and not h.writes and not module.borrowed(h.m)

    h.set_queue(0)
    h.m.quanta += h.s.STORAGE_SAMPLE_EPOCHS
    h.s.after_run('budget_exhausted')
    assert h.s.progress['queue_length'] == 0 and h.s.progress['completed'] == ['queue']
    assert h.s.active is None and not h.writes

    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    h.set_queue(1)
    h.m.pending = None
    assert h.s.after_run(h.s._begin_token) == 'budget_exhausted'
    assert h.s.progress['queue_length'] == 1 and h.s.progress['stage'] == 'queue'
    assert h.s.active is None and not h.writes and not module.borrowed(h.m)

    h.set_queue(0)
    h.m.quanta += h.s.STORAGE_SAMPLE_EPOCHS
    h.s.after_run('budget_exhausted')
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.active['phase'] == 'create' and h.s.progress['completed'] == ['queue']


def test_queue_changes_extend_wait_but_a_stalled_preflight_leaves_phone_running(host):
    h = host
    path = h.root/'Queued.jpg'
    path.write_bytes(b'payload')
    h.set_queue(42)
    h.s.request(path)
    h.m.quanta += h.s.MAX_WAIT
    h.set_queue(41)
    h.s.after_run('budget_exhausted')
    assert h.s.busy and h.s.progress['queue_length'] == 41 and not h.writes
    h.m.quanta += h.s.MAX_WAIT
    h.s.after_run('budget_exhausted')
    assert 'queue did not reach zero' in h.s.last_result['error']
    assert not h.s.busy and h.m.halted is None and not module.borrowed(h.m)


def test_active_call_budget_requires_reset_and_retains_incomplete_history(host):
    h = host
    start(h)
    h.m.quanta += h.s.MAX_CALL
    with pytest.raises(Trap, match='bounded work allowance'):
        h.s.after_run('budget_exhausted')
    assert module.borrowed(h.m) and h.m.halted


def test_write_timeout_renews_on_queue_change_and_reclaim_operations(host):
    h = host
    start(h, bytes(1024))
    returned(h, handle=3, identity=0x80012345)
    assert h.s.active['phase'] == 'write'
    h.set_queue(42)
    h.put(0x031615B8, 3, 1)
    h.m.quanta += h.s.MAX_CALL
    h.s.after_run('budget_exhausted')
    assert h.m.halted is None and h.s.progress['queue_length'] == 42
    h.m.quanta += h.s.MAX_CALL
    h.m.flash.completed_operations = 64
    h.s.after_run('budget_exhausted')
    assert h.m.halted is None and module.borrowed(h.m)
    h.m.quanta += h.s.MAX_CALL
    with pytest.raises(Trap, match=r'bounded work allowance \(write, queue 42\)'):
        h.s.after_run('budget_exhausted')
    assert h.m.halted and module.borrowed(h.m)


@pytest.fixture
def creator_wait(host):
    h = host
    scratch = start(h)
    sp = scratch-module.CREATE_WAIT_FRAME_SIZE
    lock = module.FILESYSTEM_LOCK
    h.put(h.tcb+0x14, sp)
    h.put(h.tcb+0x24, lock+4)
    h.put(h.tcb+0x29, 4, 1)
    h.put(module.TCB_CURRENT, 0x1FFC)
    h.put(lock+4, sp+0x44)
    for offset, value in {
        **module.CREATE_WAIT_RETURNS, 0: h.tcb, 4: lock, 0x30: lock+4, 0x48: h.tcb,
    }.items():
        h.put(sp+offset, value)
    h.m.flash.completed_operations = 0
    h.m.rom_library = SimpleNamespace(_original=lambda *args: None)
    h.s.MAX_CALL, h.s.MAX_CREATE = 100, 250
    h.wait_sp = sp
    return h


def test_creator_progress_reports_prior_storage_without_crediting_payload(creator_wait, monkeypatch):
    h = creator_wait
    assert h.s.progress['detail'] == 'The phone is opening the file.'
    assert h.s.progress['stage'] == 'waiting'
    h.s.after_run('budget_exhausted')
    h.m.quanta += 99
    h.m.flash.completed_operations = 97
    h.s.after_run('budget_exhausted')
    monkeypatch.setattr(h.m, 'read', lambda *args: pytest.fail('Presentation read guest memory'))
    row = h.s.progress
    assert row['stage'] == 'waiting' and row['storage_commits'] == 64
    assert row['accepted'] == row['verified'] == 0 and not row['durable']


def test_creators_storage_progress_allows_native_return_after_original_budget(creator_wait):
    h = creator_wait
    h.s.after_run('budget_exhausted')
    for _ in range(2):
        h.m.quanta += 75
        h.m.flash.completed_operations += 64
        h.s.after_run('budget_exhausted')
    h.put(h.tcb+0x29, 1, 1)  # The real task resumes after native mutex release.
    h.m.quanta += 40
    h.s.after_run('budget_exhausted')
    h.put(module.TCB_CURRENT, h.tcb)
    returned(h, handle=3, identity=0x80012345)
    assert h.s.active['phase'] == 'write'
    assert h.s.progress['stage'] == 'sending' and h.s.progress['accepted'] == 0


@pytest.mark.parametrize('changed', ('wait-object', 'return-address', 'backlink', 'current-task', 'no-commits'))
def test_creator_still_times_out_without_owned_wait_and_fresh_commits(creator_wait, changed):
    h = creator_wait
    h.s.after_run('budget_exhausted')
    if changed == 'wait-object':
        h.put(h.tcb+0x24, 0)
    elif changed == 'return-address':
        h.put(h.wait_sp+0x84, 0)
    elif changed == 'backlink':
        h.put(module.FILESYSTEM_LOCK+4, 0)
    elif changed == 'current-task':
        h.put(module.TCB_CURRENT, h.tcb)
    h.m.quanta += h.s.MAX_CALL
    if changed != 'no-commits':
        h.m.flash.completed_operations += 90
    with pytest.raises(Trap, match='exceeded its bounded work allowance'):
        h.s.after_run('budget_exhausted')
    assert module.borrowed(h.m) and h.s.last_result is None


def test_creators_storage_wait_keeps_an_absolute_limit(creator_wait):
    h = creator_wait
    h.s.after_run('budget_exhausted')
    for _ in range(4):
        h.m.quanta += 50
        h.m.flash.completed_operations += 40
        h.s.after_run('budget_exhausted')
    h.m.quanta += 50
    h.m.flash.completed_operations += 40
    with pytest.raises(Trap, match='total storage wait allowance'):
        h.s.after_run('budget_exhausted')


def irq_exit(h):
    """Declare the root save frame and exact outer epilogue prerequisites."""
    s = start(h)
    root = s-0x100
    frame = bytearray(0x34)
    frame[:4] = (0x60000033).to_bytes(4, 'little')
    frame[0x30:] = module.CREATE.to_bytes(4, 'little')
    h.put(root, bytes(frame))
    h.put(0x3C3F8, root)
    h.put(0x2D35, 1, 1)
    for register, value in ((4, 0x2D35), (5, 0), (7, 0x06002800), (8, 0x3C2FC), (13, 0x3C2F8)):
        h.m.cpu.set_reg(register, value)
    h.m.cpu.cpsr = 0x40000093
    h.m.rom_library = SimpleNamespace(_original=lambda *a: None)
    return root


def test_original_outer_irq_exit_permits_only_observed_zero_depth_stack_transition(host):
    h = host
    root = irq_exit(h)
    h.s._guard(h.m.uc, 0x254, 4, None)
    h.s._guard(h.m.uc, 0x258, 4, None)
    h.put(0x2D35, 0, 1)  # Original STRB retires before the next instruction.
    for address in (0x25C, 0x260, 0x264):
        h.s._guard(h.m.uc, address, 4, None)
    h.m.cpu.set_reg(13, root)  # Original LDR SP retires.
    h.s._guard(h.m.uc, 0x268, 4, None)
    assert h.s._irq_exit is None and h.m.halted is None


@pytest.mark.parametrize('change', ('no-history', 'skip', 'frame', 'root', 'register', 'thumb', 'unmasked', 'code'))
def test_irq_workspace_does_not_exempt_missing_or_changed_native_return(host, change):
    h = host
    root = irq_exit(h)
    if change != 'no-history':
        h.s._guard(h.m.uc, 0x254, 4, None)
        h.s._guard(h.m.uc, 0x258, 4, None)
    h.put(0x2D35, 0, 1)
    if change == 'frame': h.put(root+4, 1)
    elif change == 'root': h.put(0x3C3F8, root+4)
    elif change == 'register': h.m.cpu.set_reg(8, 0x3C300)
    elif change == 'thumb': h.m.cpu.cpsr |= 0x20
    elif change == 'unmasked': h.m.cpu.cpsr &= ~0x80
    elif change == 'code':
        def altered(*a): raise Trap('changed original IRQ code')
        h.m.rom_library._original = altered
    with pytest.raises(Trap):
        h.s._guard(h.m.uc, 0x260 if change == 'skip' else 0x25C, 4, None)
    assert h.m.halted or change == 'code'
    assert module.borrowed(h.m)


@pytest.mark.parametrize('address', (0x254, module.CREATE, module.OPEN, module.WRITE, module.READ,
    module.CLOSE, module.LOOKUP, module.FLUSH_QUERY, module.SLEEP, module.BOUNDARY,
    0x03DF5CB6, 0x03E3D69A, 0x14C6C, 0x03B6F11C, 0x03B71FC4))
def test_native_import_rejects_changed_original_code(controlled_library, address):
    m = controlled_library
    s = module.NativeFileTransfer(m)
    try:
        s._code()
        m.memory.write_code(address, bytes(2))
        with pytest.raises((ValueError, Trap)):
            s._code()
    finally:
        s.close()


@pytest.mark.parametrize('address', (module.GUI_TIMER, 0x03DF5590, 0x1BC14))
def test_file_wake_rejects_changed_timer_code(controlled_library, address):
    m = controlled_library
    s = module.NativeFileTransfer(m)
    try:
        s._wake_code()
        m.memory.write_code(address, bytes(2))
        with pytest.raises((ValueError, Trap)):
            s._wake_code()
    finally:
        s.close()
