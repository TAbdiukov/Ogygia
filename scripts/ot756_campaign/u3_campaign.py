"""Run, checkpoint and summarize the OT-756 loopback upload campaign."""

import argparse
from collections import Counter, deque
from contextlib import closing, contextmanager, redirect_stdout, redirect_stderr
import ctypes
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import wap_reference_receiver as wap

BATCH = ROOT / 'scripts/ot756_campaign/run_u3_l3.bat'
OUTPUT = ROOT / 'out/u3'
LOADED_SHA = 'e275dcdd03a082bcb23229917e2599884e91745624db757c48bfd1e0be1cbe1a'
FIRMWARE_SHA = 'fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880'
CASES = {
    'U2': (828, '1449b2a623f5958a0fad34756e5130b7f8e980c231ddc07e26b743ac0bb74a1a',
           783, 'f954441891946b906926b02ba107b3e9c90070f706fc27d4c171b15744b145bd'),
    'U3': (109046, 'ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f',
           108981, 'b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa'),
}
LIMITATION = ('Live resume requires a verified POST-observation pair. Earlier stops restart '
              'from F2/loaded.ppst. Keep this window open for both the driver and receiver.')
GATEWAY = ('127.0.0.1', 9201)


def digest(path):
    hashed = sha256()
    with path.open('rb') as file:
        while chunk := file.read(1024 * 1024):
            hashed.update(chunk)
    return hashed.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='ascii') as file:
        json.dump(value, file, ensure_ascii=True, indent=2)
        file.write('\n')
        file.flush()
        os.fsync(file.fileno())
    for attempt in range(6):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 5:
                raise
            sleep(0.02)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def argv_text(args):
    return subprocess.list2cmdline([str(arg) for arg in args])


def command(action, root):
    quoted = [str(path).replace("'", "''") for path in (BATCH, root)]
    return f"& '{quoted[0]}' {action} --directory '{quoted[1]}'"


def read_git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def newest_pair(directory):
    for candidate in sorted(directory.glob('pair-*'), reverse=True):
        try:
            meta = read_json(candidate / 'pair.json')
            if (digest(candidate / 'guest.ppst') == meta['guest_sha256']
                    and digest(candidate / 'transport.json') == meta['transport_sha256']):
                return candidate
        except (KeyError, ValueError, OSError):
            continue
    return None


def rotate(directory, keep):
    parent = directory.resolve()
    for old in sorted(directory.glob('pair-*'), reverse=True)[keep:]:
        if old.resolve().parent == parent and not old.is_symlink() and old.is_dir() and (old / 'pair.json').is_file():
            shutil.rmtree(old)


class Stall:
    def __init__(self, seconds, clock=monotonic):
        self.seconds, self.clock = seconds, clock
        self.changed = clock()
        self.last = None
        self.deferred = False

    def expired(self, sent, received, body_bytes, deferred=False):
        fingerprint = sent, received, body_bytes
        now = self.clock()
        if fingerprint != self.last or deferred or self.deferred:
            self.last, self.changed = fingerprint, now
        self.deferred = deferred
        return self.seconds > 0 and now - self.changed >= self.seconds


class CampaignStop(Exception):
    pass


def route_to_json(route):
    return None if route is None else [route[0], route[1], route[2].hex()]


def route_from_json(route):
    return None if route is None else (route[0], route[1], bytes.fromhex(route[2]))


class Loopback:
    """Terminal receiver with a single known UDP peer and serializable queues."""

    def __init__(self, listener, receiver):
        self.listener, self.receiver = listener, receiver
        self.peer = None
        self.pending = deque()
        self.last_wire = deque(maxlen=20)
        self.stats = dict(datagrams_out=0, datagrams_in=0, received_bytes=0, groups_acknowledged=0,
                          retransmissions=0, first_datagram=None, last_datagram=None, last_transaction_id=None)
        self.post_tid = self.header_size = None
        self.sizes = {}
        self.groups = set()
        self.segments = []

    def collect(self):
        while True:
            try:
                data, peer = self.listener.recvfrom(65535)
            except BlockingIOError:
                return
            if peer == self.peer:
                self.pending.append(data)

    def wire(self, direction, data, epoch):
        now = utc()
        self.stats['first_datagram'] = self.stats['first_datagram'] or now
        self.stats['last_datagram'] = now
        self.stats[f'datagrams_{direction}'] += 1
        self.last_wire.append(dict(direction=direction, epoch=epoch, utc=now, data=data.hex()))

    def pump(self, epoch):
        self.collect()
        while self.pending:
            data = self.pending.popleft()
            self.wire('out', data, epoch)
            try:
                packet = wap.parse_datagram(data)
            except wap.ProtocolError:
                self.receiver.receive(self.peer, data)
                continue
            tid = packet.tid & 0x7fff
            self.stats['last_transaction_id'] = f'0x{tid:04X}'
            if packet.kind == wap.INVOKE and packet.payload[:1] == bytes((wap.POST,)):
                if self.post_tid != tid:
                    self.post_tid, self.header_size = tid, None
                    self.sizes.clear()
            post = tid == self.post_tid and packet.kind in (wap.INVOKE, wap.SEGMENTED_INVOKE)
            if post:
                psn = packet.psn if packet.psn is not None else 0
                duplicate = psn in self.sizes
                retry = bool(packet.flags & wap.RID) or duplicate
                self.stats['retransmissions'] += retry
                self.segments.append(dict(epoch=epoch, tid=tid, psn=psn, size=len(packet.payload), retry=retry))
            responses = self.receiver.receive(self.peer, data)
            if post:
                self.measure(tid)
            for reply in responses:
                decoded = wap.parse_datagram(reply)
                if tid == self.post_tid and decoded.kind == wap.ACK and decoded.psn is not None:
                    self.stats['groups_acknowledged'] += 1
                    self.groups.add((tid, decoded.psn))
                self.listener.sendto(reply, self.peer)
                self.receiver.log_datagram('TX', self.peer, reply, decoded)
                self.wire('in', reply, epoch)

    def measure(self, tid):
        tx = self.receiver.transactions.get((self.peer, tid))
        if tx is None:
            return
        self.sizes = {i: len(chunk) for i, (chunk, _) in tx.chunks.items()}
        if self.header_size is None and 0 in tx.chunks:
            first = tx.chunks[0][0]
            try:
                cursor = wap.Cursor(first)
                cursor.byte()
                uri, headers = cursor.uintvar(), cursor.uintvar()
                self.header_size = len(first) - len(cursor.rest()) + uri + headers
            except wap.ProtocolError:
                return
        if self.header_size is not None:
            self.stats['received_bytes'] = max(0, tx.size - self.header_size)

    def wire_offsets(self):
        """Derive offsets only through the contiguous prefix of accepted segments."""
        offsets, offset = {}, 0
        if self.header_size is not None:
            for psn in range(len(self.sizes)):
                if psn not in self.sizes:
                    break
                end = offset + self.sizes[psn]
                offsets[psn] = [max(0, offset - self.header_size), max(0, end - self.header_size)]
                offset = end
        return offsets

    def snapshot(self):
        now = monotonic()
        sessions = [asdict(session) | {'touched': now - session.touched}
                    for session in self.receiver.sessions.values()]
        transactions = []
        for (_, tid), tx in self.receiver.transactions.items():
            transactions.append(dict(tid=tid, transaction_class=tx.transaction_class, touched=now - tx.touched,
                                     chunks=[[i, data.hex(), flags] for i, (data, flags) in tx.chunks.items()],
                                     size=tx.size, group_start=tx.group_start, group_end=tx.group_end,
                                     acked_groups=sorted(tx.acked_groups), finished=tx.finished,
                                     result_acked=tx.result_acked, response=[item.hex() for item in tx.response]))
        return dict(sessions=sessions, transactions=transactions, next_session=self.receiver.next_session,
                    pending=[item.hex() for item in self.pending], last_wire=list(self.last_wire),
                    stats=self.stats, post_tid=self.post_tid, sizes=list(self.sizes.items()),
                    groups=sorted(self.groups), header_size=self.header_size, segments=self.segments)

    def restore(self, state):
        now = monotonic()
        self.receiver.sessions = {self.peer: wap.Session(**(item | {'touched': now - item['touched']}))
                                  for item in state['sessions']}
        for item in state['transactions']:
            self.receiver.transactions[self.peer, item['tid']] = wap.Transaction(
                item['transaction_class'], now - item['touched'],
                {i: (bytes.fromhex(data), flags) for i, data, flags in item['chunks']}, item['size'],
                item['group_start'], item['group_end'], set(item['acked_groups']), item['finished'],
                item['result_acked'], tuple(bytes.fromhex(data) for data in item['response']))
        self.receiver.next_session = state['next_session']
        self.pending.extend(bytes.fromhex(item) for item in state['pending'])
        self.last_wire.extend(state['last_wire'])
        self.stats.update(state['stats'])
        self.post_tid, self.header_size, self.segments = state['post_tid'], state['header_size'], state['segments']
        self.sizes = dict(state['sizes'])
        self.groups = {tuple(group) for group in state['groups']}


class Segment:
    def __init__(self, root, plan, index, directory, wire, save, pair, smoke_stop, previous_wall):
        self.root, self.plan, self.index = root, plan, index
        self.directory, self.wire, self.save = directory, wire, save
        self.pair = pair
        self.smoke_stop, self.previous_wall = smoke_stop, previous_wall
        self.started = monotonic()
        self.begin_epoch = self.next_status = 0
        self.next_save = self.started + plan['checkpoint_seconds']
        self.stall = Stall(plan['stall_seconds'])
        self.stop_reason = None
        self.stop_requested = False
        self.active = self.replied = False
        self.machine = self.adapter = self.session = self.post = None
        self.stage = 'restore checkpoint'

    def bind(self, machine, adapter, session):
        self.machine, self.adapter, self.session = machine, adapter, session
        self.begin_epoch = machine.quanta
        self.wire.peer = adapter.socket.getsockname()
        if self.pair is not None:
            saved = read_json(self.pair / 'transport.json')
            if machine.quanta != saved['epoch']:
                raise ValueError('Paired guest and receiver epochs differ')
            self.wire.restore(saved['receiver'])
            adapter.route = route_from_json(saved['route'])
            adapter.receive_poll_until = saved['poll_until']
            adapter.counts.update(saved['counts'])
            adapter.ingress.extend((route_from_json(route), None if data is None else bytes.fromhex(data))
                                   for route, data in saved['ingress'])

    def method_reply(self):
        if self.active:
            self.replied = True

    def begin_observation(self):
        self.active = True
        self.stage = 'observe native POST'
        paired = self.checkpoint()
        if self.smoke_stop:
            if not paired:
                # Retry at the first observation boundary at which the callback has returned.
                return
            self.stop('smoke pause')

    def status(self):
        wall = round(monotonic() - self.started, 3)
        offsets = self.wire.wire_offsets()
        return dict(case=self.plan['case'], commit=self.plan['commit'], segment=self.index,
                    stage=self.stage, elapsed_wall=round(self.previous_wall + wall, 3), segment_wall=wall,
                    start_epoch=self.begin_epoch, epoch=self.machine.quanta if self.machine else None,
                    expected_bytes=self.plan.get('expected_bytes', CASES[self.plan['case']][0]), **self.wire.stats,
                    unique_groups=len(self.wire.groups), segment_sizes=list(self.wire.sizes.values()),
                    wire_end=offsets[max(offsets)][1] if offsets else None,
                    wsp_state=self.machine.read(0x0331AB80, 1)[0] if self.machine else None,
                    latest_checkpoint=str(self.pair) if self.pair else None, updated=utc())

    def capture_end(self, reason):
        self.final_status = self.status()
        if 'cap' in reason and self.stop_reason is None:
            self.diagnose(reason, self.final_status)

    def publish(self, status=None):
        status = self.status() if status is None else status
        write_json(self.directory / 'status.json', status)
        write_json(self.root / 'status.json', status)
        typing = status.get('native_typing')
        typing_text = f" | text {typing['completed']}/{typing['queued']}" if typing else ''
        print(f"{status['stage']} | {status['elapsed_wall']:.0f}s | epoch {status['epoch']} | "
              f"UDP out/in {status['datagrams_out']}/{status['datagrams_in']} | "
              f"body {status['received_bytes']}/{status['expected_bytes']} | "
              f"ACKs {status['groups_acknowledged']} | retries {status['retransmissions']} | "
              f"TID {status['last_transaction_id']} | WSP {status['wsp_state']}{typing_text}", flush=True)

    def checkpoint(self):
        if not self.active or self.replied or self.post or self.adapter.callback is not None:
            return False
        epoch = self.machine.quanta
        directory = self.root / 'checkpoints'
        dest = directory / f'pair-{self.index:04d}-{epoch:012d}'
        if dest == self.pair:
            return True
        # Neither endpoint sends concurrently. Preserve both unread queues.
        self.wire.collect()
        self.adapter.advance()
        pending = directory / f'.pending-{self.index:04d}-{epoch:012d}'
        pending.mkdir()
        transport = dict(epoch=epoch, receiver=self.wire.snapshot(), route=route_to_json(self.adapter.route),
                         poll_until=self.adapter.receive_poll_until, counts=self.adapter.counts,
                         ingress=[[route_to_json(route), None if data is None else data.hex()]
                                  for route, data in self.adapter.ingress])
        self.save(self.machine, pending / 'guest.ppst')
        write_json(pending / 'transport.json', transport)
        write_json(pending / 'pair.json', dict(epoch=epoch, guest_sha256=digest(pending / 'guest.ppst'),
                                              transport_sha256=digest(pending / 'transport.json'))
                   | self.checkpoint_metadata(pending))
        pending.rename(dest)
        self.pair = dest
        rotate(directory, self.plan['keep_checkpoints'])
        self.next_save = monotonic() + self.plan['checkpoint_seconds']
        return True

    def stop(self, reason):
        self.stop_reason = reason
        self.checkpoint()
        status = self.status()
        self.diagnose(reason, status)
        self.publish(status)
        print('Resume:', self.resume_command(), flush=True)
        raise CampaignStop(reason)

    def checkpoint_metadata(self, directory):
        return {}

    def resume_command(self):
        return command('resume', self.root)

    def diagnose(self, reason, status):
        write_json(self.directory / 'diagnosis.json', dict(
            reason=reason, epoch=status['epoch'], wsp_state=status['wsp_state'],
            request_queue=self.session.browser_schedule() if self.session else None,
            datagrams=list(self.wire.last_wire), pair=status['latest_checkpoint']))

    def check(self, stage, machine, **_details):
        self.stage = stage
        if self.active and self.smoke_stop and self.checkpoint():
            self.stop('smoke pause')
        self.wire.pump(machine.quanta)
        if self.wire.post_tid is not None and self.post is None:
            for path in self.wire.receiver.output.glob('post-*/receipt.json'):
                receipt = read_json(path)
                parts = receipt['parts']
                first = next((part for part in parts if part['filename']), parts[0] if parts else None)
                self.session.expected = (wap.upload_page(first['bytes'], first['sha256']) if first
                                         else wap.upload_page(0, sha256(b'').hexdigest()))
                self.post = dict(receipt=receipt, path=str(path))
                break
        now = monotonic()
        if now >= self.next_status:
            self.publish()
            self.next_status = now + self.plan['progress_seconds']
        if self.stop_requested:
            self.stop('Ctrl-C')
        if now - self.started + self.previous_wall >= self.plan['total_seconds']:
            self.stop('total wall cap')
        if self.stall.expired(self.adapter.counts['sent'], self.adapter.counts['received'],
                              self.wire.stats['received_bytes'], deferred='deferred Select' in stage):
            self.stop('stall')
        if now >= self.next_save and not self.checkpoint():
            self.save_diagnostic(machine)
            self.next_save = now + self.plan['checkpoint_seconds']

    def save_diagnostic(self, machine):
        diagnostic = self.directory / 'periodic.tmp.ppst'
        self.save(machine, diagnostic)
        diagnostic.replace(self.directory / 'periodic-diagnostic.ppst')
        print('Saved a diagnostic guest checkpoint. Resume uses a verified pair or the F2 seed.', flush=True)


def classify(status):
    if not status.get('post_seen'):
        progressed = status.get('datagrams_out') or status.get('datagrams_in') or status.get('received_bytes')
        return ('INCONCLUSIVE' if 'cap' in status.get('stop', '') and not progressed else 'NOT_DELIVERED'), []
    size, entity, part_size, part = CASES[status['case']]
    checks = ((status.get('entity_bytes') == size, f'entity length {status.get("entity_bytes")} != {size}'),
              (status.get('entity_sha256') == entity, 'entity SHA-256 differs'),
              (status.get('part_bytes') == part_size, f'attachment length {status.get("part_bytes")} != {part_size}'),
              (status.get('part_sha256') == part, 'attachment SHA-256 differs'),
              (status.get('reply_displayed'), 'receiver reply display unverified'))
    differences = [message for passed, message in checks if not passed]
    return ('DELIVERED_WITH_DIFFERENCES' if differences else 'DELIVERED'), differences


def make_summary(status, segments):
    outcome, differences = classify(status)
    sizes = Counter(status.get('segment_sizes', []))
    typical = ','.join(str(size) for size in sorted(sizes) if sizes[size] == max(sizes.values())) if sizes else 'Unknown'

    def value(key):
        return status[key] if status.get(key) is not None else 'Unknown'

    lines = [
        f'Outcome: {outcome}', f'Case: {status["case"]} / L3', f'Commit: {value("commit")}',
        f'Stage reached: {value("reached")}', f'Stop: {value("stop")}', f'Caps hit: {value("caps_hit")}',
        f'Elapsed wall seconds: {value("elapsed_wall")}',
        f'UDP datagrams out/in (current branch): {value("datagrams_out")}/{value("datagrams_in")}',
        f'First datagram UTC: {value("first_datagram")}', f'Last datagram UTC: {value("last_datagram")}',
        f'Body bytes received: {value("received_bytes")}/{CASES[status["case"]][0]}',
        f'Entity SHA-256: {value("entity_sha256")}', f'Attachment SHA-256: {value("part_sha256")}',
        f'Native reply displayed: {value("reply_displayed")}', f'Last transaction ID: {value("last_transaction_id")}',
        f'WSP state: {value("wsp_state")}',
        f'Group ACKs / unique groups: {value("groups_acknowledged")}/{value("unique_groups")}',
        f'POST retries (RID or duplicate PSN): {value("retransmissions")}',
        f'Accepted segment payload bytes min/max/mode: {min(sizes, default="Unknown")}/'
        f'{max(sizes, default="Unknown")}/{typical}',
        'Native body reader calls, largest requested offset and short chunks: not checked (hook cost Unknown)',
        f'Largest contiguous entity offset from wire (exclusive): {value("wire_end")}',
        f'Accepted wire segments below maximum payload: {sum(sizes.values()) - sizes[max(sizes)] if sizes else 0}',
        'Java installer check: not checked (hook cost Unknown)',
        f'Errors: {value("error")}', f'Differences: {"; ".join(differences) or "none recorded"}',
        f'Segments (wall seconds, absolute epochs, last 32 of {len(segments)}):',
    ]
    lines += [f'  {s["segment"]}: {s.get("segment_wall", "?")}s {s.get("start_epoch", "?")}->{s.get("epoch", "?")}'
              for s in segments[-32:]]
    return ('\n'.join(' '.join(line.splitlines()) for line in lines) + '\n').encode('ascii', 'backslashreplace').decode('ascii')


def summarize(root, *, stopped=False):
    segments = [read_json(path) for path in sorted(root.glob('segments/*/status.json'))]
    status = read_json(root / 'status.json')
    if stopped and not status.get('stop'):
        status.update(stop='crash', reached=status.get('stage'), error='run ended without a final status',
                      caps_hit='none observed')
    summary = make_summary(status, segments)
    (root / 'summary.txt').write_text(summary, encoding='ascii')
    return summary


def driver_argv(plan, directory, checkpoint, paired):
    _, body, _, part = CASES[plan['case']]
    args = [
        '--firmware', plan['firmware'], '--checkpoint', str(checkpoint), '--profile', plan['profile'],
        '--out', str(directory), '--seconds', str(plan['total_seconds']), '--prepare-epochs', str(plan['prepare_epochs']),
        '--staged-sha256', body, '--part-sha256', part, '--expect-document', str(directory / 'expected.xhtml'),
        '--receiver-output', str(directory / 'received'), '--wap-udp-adapter', f'{GATEWAY[0]}:{GATEWAY[1]}',
    ]
    if plan['case'] == 'U3':
        args.append('--u3')
    if paired:
        args.append('--resume-after-handoff')
    elif plan['case'] == 'U2':
        args.append('--warm-post-session')
    if plan['observation_epochs']:
        args += ['--observation-epochs', str(plan['observation_epochs'])]
    return args


@contextmanager
def keep_awake(enabled):
    if enabled:
        if os.name != 'nt':
            raise ValueError('--keep-awake requires Windows')
        if not ctypes.windll.kernel32.SetThreadExecutionState(0x80000001):
            raise OSError('Windows refused the keep-awake request')
    try:
        yield
    finally:
        if enabled:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


@contextmanager
def run_lock(root):
    with (root / 'active.lock').open('a+b') as file:
        if file.tell() == 0:
            file.write(b'0')
            file.flush()
        file.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Tee:
    def __init__(self, console, log):
        self.console, self.log = console, log

    def write(self, content):
        self.log.write(content)
        return self.console.write(content)

    def flush(self):
        self.log.flush()
        self.console.flush()


def loopback_socket():
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if os.name == 'nt':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(GATEWAY)
        listener.setblocking(False)
    except BaseException:
        listener.close()
        raise
    return listener


def run_segment(root, plan, smoke_stop=False, *, policy=None):
    from check_ot756_wap_udp import main as driver, save_state

    attempts = sorted((root / 'segments').iterdir())
    pair = newest_pair(root / 'checkpoints')
    if policy:
        pair = policy.select_pair(pair, plan)
    previous_wall = sum(read_json(path).get('segment_wall', 0) for attempt in attempts
                        if (path := attempt / 'status.json').exists())
    if previous_wall >= plan['total_seconds']:
        raise ValueError('Total wall cap exhausted. Supply a larger --total-seconds value to resume.')
    index = len(attempts) + 1
    directory = root / 'segments' / f'{index:04d}'
    directory.mkdir()
    checkpoint = pair / 'guest.ppst' if pair else Path(plan['checkpoint'])
    argv = (policy.driver_argv(plan, directory, checkpoint, pair) if policy
            else driver_argv(plan, directory, checkpoint, bool(pair)))
    resume = policy.resume_command() if policy else command('resume', root)
    (root / 'RESUME.txt').write_text(resume + '\n', encoding='utf-8')
    _, _, part_size, part_digest = CASES[plan['case']]
    (directory / 'expected.xhtml').write_bytes(wap.upload_page(plan.get('part_size', part_size),
                                                              plan.get('part_digest', part_digest)))
    print('Driver (managed in-process):', argv_text([sys.executable, ROOT / 'scripts/check_ot756_wap_udp.py', *argv]))
    driver_log, receiver_log = policy.logs() if policy else (root / 'driver.log', root / 'receiver.log')
    print('Logs:', driver_log, 'and', receiver_log)
    with loopback_socket() as listener, closing(logging.FileHandler(receiver_log, encoding='utf-8')) as handler:
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        wap.LOG.setLevel(logging.INFO)
        wap.LOG.addHandler(handler)
        receiver = (policy.receiver(directory / 'received') if policy
                    else wap.Receiver(directory / 'received', 3, 309248, True,
                                      sar_idle_timeout=plan['stall_seconds']))
        wap.LOG.info('listening UDP %s:%d, segment %d, SAR group size 3, Server SDU %d',
                     *GATEWAY, index, receiver.server_sdu)
        segment_type = policy.segment if policy else Segment
        segment = segment_type(root, plan, index, directory, Loopback(listener, receiver), save_state,
                               pair, smoke_stop, previous_wall)
        fallback = segment.status()
        old_handler = signal.signal(signal.SIGINT, lambda *_: setattr(segment, 'stop_requested', True))
        error_text = 'none'
        try:
            segment.publish(fallback)
            driver(argv, managed=segment)
        except CampaignStop:
            pass
        except Exception as error:
            segment.stop_reason = 'crash'
            error_text = f'{type(error).__name__}: {error}'
            print(error_text, flush=True)
        finally:
            signal.signal(signal.SIGINT, old_handler)
            wap.LOG.removeHandler(handler)
        status = getattr(segment, 'final_status', fallback)
        receipt_path = directory / 'receipt.json'
        receipt = read_json(receipt_path) if receipt_path.exists() else {}
        status['stop'] = segment.stop_reason or receipt.get('stop', 'crash')
        status['caps_hit'] = status['stop'] if 'cap' in status['stop'] else 'none'
        status['error'] = error_text
        status['reply_displayed'] = bool(receipt.get('document', {}).get('matched_browser_paint'))
        if segment.post:
            path = Path(segment.post['path']).parent
            parts = segment.post['receipt']['parts']
            part = next((item for item in parts if item['filename']), parts[0] if parts else None)
            entity = path / 'entity.bin'
            status.update(post_seen=True, entity_sha256=digest(entity), entity_bytes=entity.stat().st_size)
            if part:
                attachment = path / part['file']
                status.update(part_sha256=digest(attachment), part_bytes=attachment.stat().st_size)
        status['reached'] = ('reply painted' if status['reply_displayed'] else 'receiver saved POST' if segment.post
                             else 'partial body' if status['received_bytes'] else 'handshake only'
                             if status['datagrams_out'] else 'before first datagram' if status['epoch'] else 'never started')
        status['outcome'] = classify(status)[0]
        if policy:
            policy.finish(segment, status, receipt)
        offsets = segment.wire.wire_offsets()
        write_json(directory / 'post-segments.json',
                   [item | {'entity_range': offsets.get(item['psn']) if item['tid'] == segment.wire.post_tid else None}
                    for item in segment.wire.segments])
        segment.publish(status)
        if not policy:
            summarize(root)
        print('Summary:', root / 'summary.txt')
        return status


def preflight(plan, root):
    import check_ot756_wap_udp

    print('Python:', sys.version.split()[0], sys.executable)
    print('Git commit:', plan['commit'])
    if read_git('status', '--porcelain'):
        print('Warning: working tree is dirty.')
    inputs = {}
    for field in ('checkpoint', 'profile', 'firmware'):
        path = Path(plan[field])
        if not path.is_file():
            raise ValueError(f'Missing {field}: {path}')
        inputs[field] = digest(path)
        if field == 'checkpoint':
            size = path.stat().st_size
            actual = inputs[field]
            print(f'F2 loaded checkpoint: {size} bytes, SHA-256 {actual}')
            if actual != LOADED_SHA:
                print(f'Warning: checkpoint differs from the recorded loaded form {LOADED_SHA}. Verify its lineage.')
        if field == 'firmware' and inputs[field] != FIRMWARE_SHA:
            raise ValueError('Firmware SHA-256 does not match TH42V-3EALRU1')
    print('Reference receiver import:', wap.__file__)
    print('Checkpoint driver import:', check_ot756_wap_udp.__file__)
    with loopback_socket():
        print('Loopback UDP 9201 is available.')
    root.mkdir(parents=True, exist_ok=True)
    required = 3 * size + 1024**3
    free = shutil.disk_usage(root).free
    print(f'Disk available {free} bytes; recommended free {required} bytes.')
    if free < required:
        print('Warning: disk space is below the checkpoint and capture allowance.')
    plan['input_sha256'] = inputs


DEFAULTS = dict(total_seconds=21600, stall_seconds=1800, checkpoint_seconds=1200,
                progress_seconds=60, keep_checkpoints=3, prepare_epochs=4096, observation_epochs=None)
U3_TOTAL_SECONDS = 12 * 60 * 60


def paths(args):
    root = args.directory
    if root is None and args.action in ('resume', 'status', 'summarize'):
        matches = sorted(path for path in OUTPUT.glob('*') if (path / 'plan.json').is_file())
        if matches:
            root = matches[-1]
        elif not args.dry_run:
            raise ValueError('No campaign found. Supply --directory.')
    return (root or OUTPUT / datetime.now().strftime('%Y%m%d-%H%M%S-%f')).resolve()


def settings(args, root):
    if args.action == 'resume' and (root / 'plan.json').is_file():
        plan = read_json(root / 'plan.json')
        if args.checkpoint or args.profile or args.firmware:
            raise ValueError('Resume uses the firmware, profile and seed checkpoint in the campaign plan')
    else:
        checkpoint = (args.checkpoint or Path(os.environ.get('OGYGIA_U3_CHECKPOINT',
                      'C:/tmp/ot756-forms-clean-20261225-143919-113/F2/loaded.ppst'))).resolve()
        firmware = (args.firmware or Path(os.environ.get('OT756_FIRMWARE', 'C:/firmware/ot756.bin'))).resolve()
        profile = (args.profile or checkpoint.parent.parent / 'fixtures-ready.json').resolve()
        plan = dict(case='U2' if args.action == 'smoke' else 'U3', checkpoint=str(checkpoint),
                    firmware=str(firmware), profile=str(profile), keep_awake=False, **DEFAULTS,
                    commit='shown during execution' if args.dry_run else read_git('rev-parse', 'HEAD'))
        if plan['case'] == 'U3':
            plan['total_seconds'] = U3_TOTAL_SECONDS
    plan.update({key: getattr(args, key) for key in DEFAULTS if getattr(args, key) is not None})
    if args.keep_awake:
        plan['keep_awake'] = True
    return plan


def main(argv=None):
    if sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 15):
        print('Error: CPython 3.15 is required', file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'smoke', 'run', 'resume', 'status', 'summarize'))
    for flag in ('directory', 'checkpoint', 'profile', 'firmware'):
        parser.add_argument('--' + flag, type=Path)
    for key in DEFAULTS:
        parser.add_argument('--' + key.replace('_', '-'), type=int)
    parser.add_argument('--keep-awake', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    if any(getattr(args, key) is not None and getattr(args, key) <= 0 for key in DEFAULTS):
        parser.error('Caps and checkpoint count must be positive')
    try:
        root = paths(args)
        plan = settings(args, root) if args.action not in ('status', 'summarize') else None
        print('Command:', argv_text([sys.executable, '-u', Path(__file__).resolve(), *(argv or sys.argv[1:])]))
        print('Logs:', root / 'driver.log', 'and', root / 'receiver.log')
        print('Confirmed design:', LIMITATION)
        if args.action in ('preflight', 'smoke', 'run', 'resume'):
            print('Plan:', json.dumps(plan, sort_keys=True))
        if args.dry_run:
            if args.action in ('smoke', 'run', 'resume'):
                directory = root / 'segments' / '<next>'
                print('Planned driver (managed in-process):',
                      argv_text([sys.executable, ROOT / 'scripts/check_ot756_wap_udp.py',
                                 *driver_argv(plan, directory, plan['checkpoint'], False)]))
                if args.action in ('resume', 'smoke'):
                    print('Paired driver when available:',
                          argv_text([sys.executable, ROOT / 'scripts/check_ot756_wap_udp.py',
                                     *driver_argv(plan, directory, root / 'checkpoints/<pair>/guest.ppst', True)]))
            elif args.action == 'preflight':
                print('Git checks: git rev-parse HEAD; git status --porcelain')
            else:
                print('Read:', root / 'status.json')
            print('Dry run. No child processes, sockets, or file writes.')
            return 0
        if args.action == 'status':
            print(json.dumps(read_json(root / 'status.json'), indent=2))
            return 0
        if args.action == 'summarize':
            try:
                with run_lock(root):
                    summary = summarize(root, stopped=True)
            except BlockingIOError:
                summary = summarize(root)
            print(summary, end='')
            return 0
        if args.action != 'resume':
            preflight(plan, root)
        if args.action == 'preflight':
            return 0
        if args.action == 'resume' and not (root / 'plan.json').exists():
            raise ValueError('Missing campaign plan')
        with run_lock(root), keep_awake(plan['keep_awake']):
            if args.action == 'resume':
                if plan['commit'] != read_git('rev-parse', 'HEAD'):
                    raise ValueError('Resume requires the commit recorded in the campaign plan')
                for field, expected in plan.get('input_sha256', {}).items():
                    if digest(Path(plan[field])) != expected:
                        raise ValueError(f'The recorded {field} changed since preflight')
                status_path = root / 'status.json'
                if status_path.exists() and read_json(status_path).get('outcome') == 'DELIVERED':
                    print('This campaign already delivered. Summary:', root / 'summary.txt')
                    return 0
            else:
                if (root / 'plan.json').exists():
                    raise ValueError('Campaign already exists. Use resume or choose a new directory.')
                (root / 'checkpoints').mkdir(exist_ok=True)
                (root / 'segments').mkdir(exist_ok=True)
            write_json(root / 'plan.json', plan)
            with (root / 'driver.log').open('a', encoding='utf-8', buffering=1) as log:
                with redirect_stdout(Tee(sys.stdout, log)), redirect_stderr(Tee(sys.stderr, log)):
                    print(LIMITATION, flush=True)
                    status = run_segment(root, plan, smoke_stop=args.action == 'smoke')
                    if args.action == 'smoke' and status['stop'] == 'smoke pause':
                        print('Smoke: resuming the paired handoff checkpoint in a fresh receiver.', flush=True)
                        status = run_segment(root, plan)
        return 0 if status['outcome'] == 'DELIVERED' else 1
    except ImportError as error:
        print(f'Error: {sys.executable} cannot import the U3 driver ({error}). '
              'Use run_u3_l3.bat to select a compatible Python.', file=sys.stderr)
        return 1
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
