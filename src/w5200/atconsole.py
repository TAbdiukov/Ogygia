"""Host AT transport using the firmware's original task-29 command parser.

The host creates input through original allocator/send wrappers. It observes
original task-28 TX messages; it never substitutes command handlers or OK replies.
"""
from collections import deque
from pathlib import Path
from queue import Queue, Empty
import json
import sys
import threading
import weakref
from unicorn import UC_HOOK_CODE
from .trace import Trap


class NativeATConsole:
    RX_EVENT = 0x5B08
    TX_EVENT = 0x5B07
    OPEN_EVENT = 0x5C01
    TASK = 29
    TX_TASK = 28
    ALLOC_OFFSET = 0x29740
    SEND_OFFSET = 0x296D8
    QUEUE_TABLE = 0x08038C48
    TERMINATOR = 0x0811B556
    MAX_COMMAND = 250

    def __init__(self, machine, *, transcript_path=None, output=None,
                 timeout_quanta=500, sentinel=None):
        if timeout_quanta <= 0:
            raise ValueError('AT timeout_quanta must be positive')
        self.machine, self.cpu = machine, machine.cpu
        memory = machine.config['memory']
        self.sentinel = sentinel if sentinel is not None else memory['hle_base'] + memory['hle_size'] - 16
        if not memory['hle_base'] <= self.sentinel < memory['hle_base'] + memory['hle_size']:
            raise ValueError('AT return sentinel must lie inside the synthetic aperture')
        self.timeout_quanta = timeout_quanta
        self.output = output
        self.transcript_path = Path(transcript_path) if transcript_path else None
        if self.transcript_path:
            self.transcript_path.parent.mkdir(parents=True, exist_ok=True)
            self.transcript_path.write_text('', encoding='utf8')
        self.commands = deque()
        self.active = None
        self.waiting = None
        self.session_open = False
        self.closed = False
        self.completed = 0
        self.sequence = 0
        self.records = []
        self._saved_context = None
        self._stdin = Queue()
        self._stdin_thread = None
        self._stdin_target = [weakref.ref(self)]
        self._io_lock = threading.Lock()
        self._io_enabled = machine.config.get('at', {}).get('enabled', True)
        self._stdin_generation = 0
        self._response = bytearray()
        self.hooks = [machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                                         begin=self.sentinel, end=self.sentinel)]
        target = (machine.code_base + 0xFFFEBCE4) & 0xffffffff
        self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._observe_tx,
                                             begin=target, end=target))

    def _record(self, origin, direction, text='', **fields):
        row = dict(sequence=len(self.records) + 1, origin=origin, direction=direction,
                   text=text, quanta=self.machine.quanta, **fields)
        self.records.append(row)
        if self.transcript_path:
            with self.transcript_path.open('a', encoding='utf8') as stream:
                stream.write(json.dumps(row, ensure_ascii=True) + '\n')
        self.machine.trace('at', direction, origin=origin, text=text, **fields)
        if self.output and self.enabled:
            self.output(row)
        return row

    def submit(self, command):
        """Queue one ASCII AT line; colon commands are explicitly host-owned."""
        if not isinstance(command, str):
            raise ValueError('AT command must be a string')
        command = command.rstrip('\r\n')
        if not command:
            return False
        if command.startswith(':'):
            if command == ':help':
                self._record('emulator', 'control', ':help, :status, :quit; all AT lines go to the original firmware parser.')
            elif command == ':status':
                self._record('emulator', 'control', json.dumps(self.snapshot(), default=str))
            elif command == ':quit':
                self.closed = True
                self.commands.clear()
                self._record('emulator', 'control', 'AT stdin console closed; enable AT IO in Emulation to reopen it.')
                self.set_io_enabled(False)
            else:
                self._record('emulator', 'error', 'Unknown host command: ' + command)
            return True
        if self.closed:
            raise ValueError('AT console is closed')
        try:
            encoded = command.encode('ascii')
        except UnicodeEncodeError as error:
            raise ValueError('AT command must contain ASCII only') from error
        if len(encoded) > self.MAX_COMMAND or any(byte < 32 or byte > 126 for byte in encoded):
            raise ValueError('AT line must contain at most 250 printable ASCII characters')
        self.sequence += 1
        self.commands.append(dict(id=self.sequence, command=command, raw=encoded))
        self._record('host', 'queued', command, command_id=self.sequence)
        return True

    def load_script(self, path):
        path = Path(path)
        text = path.read_text(encoding='utf8')
        commands = json.loads(text) if path.suffix.lower() == '.json' else [
            line for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')]
        if not isinstance(commands, list) or any(not isinstance(line, str) for line in commands):
            raise ValueError('AT script must be a JSON string array or one command per text line')
        for line in commands:
            self.submit(line)
        return len(commands)

    @property
    def enabled(self):
        """Whether terminal input/output is enabled; native/script work is separate."""
        return self._io_enabled

    def set_io_enabled(self, enabled):
        """Toggle terminal IO without interrupting native commands or script work.

        Complete lines already waiting in the reader queue expire on a state
        change. A line is accepted according to the state when readline returns;
        an unfinished terminal line cannot be inspected portably.
        """
        if not isinstance(enabled, bool):
            raise ValueError('AT IO enabled must be a boolean')
        with self._io_lock:
            if enabled == self._io_enabled:
                return False
            self._io_enabled = enabled
            self._stdin_generation += 1
            if enabled:
                self.closed = False
        self.machine.config.setdefault('at', {})['enabled'] = enabled
        return True

    def _queue_stdin(self, line):
        # The reader never touches guest state. State/generation and enqueue are
        # atomic with respect to menu toggles, so disabled input cannot replay.
        with self._io_lock:
            if self._io_enabled:
                self._stdin.put((self._stdin_generation, line))

    def start_stdin(self, stream=None):
        """Start one persistent reader; all guest interaction stays on main thread."""
        if self._stdin_thread is not None:
            return
        stream = stream if stream is not None else sys.stdin
        target = self._stdin_target
        def deliver(line):
            reference = target[0]
            console = reference() if reference else None
            if console is not None:
                console._queue_stdin(line)
        def reader():
            try:
                for line in stream:
                    deliver(line)
            except (OSError, ValueError) as error:
                deliver(error)
        self._stdin_thread = threading.Thread(target=reader, name='w5200-at-stdin', daemon=True)
        self._stdin_thread.start()

    def adopt_stdin(self, previous):
        """Retarget the existing reader after reset without retaining an old CPU."""
        if self._stdin_thread is not None:
            raise ValueError('Replacement AT console already has a stdin reader')
        previous.set_io_enabled(False)
        self._stdin_thread = previous._stdin_thread
        self._stdin_target = previous._stdin_target
        self._stdin_target[0] = weakref.ref(self)
        previous._stdin_thread = None
        previous._stdin_target = [None]

    def detach_stdin(self):
        """Stop routing lines to this runtime; a blocking daemon reader may remain."""
        self.set_io_enabled(False)
        self._stdin_target[0] = None

    def poll_stdin(self):
        while True:
            try:
                generation, line = self._stdin.get_nowait()
            except Empty:
                break
            if not self.enabled or generation != self._stdin_generation:
                continue
            try:
                if isinstance(line, Exception):
                    raise ValueError(str(line))
                self.submit(line)
            except ValueError as error:
                self._record('emulator', 'error', str(error))

    def _safe(self):
        m = self.machine
        if m.callbacks is None or m.callbacks.active or m.kernel:
            return None
        info = m.callbacks._safe_context()
        if info is None or info['logical_id'] in (self.TASK, self.TX_TASK):
            return None
        if not m.u32(self.QUEUE_TABLE + self.TASK * 4):
            return None
        # Original task initialization owns S3. A zero byte means not initialized.
        if not self.session_open and m.read(self.TERMINATOR, 1) != b'\r':
            return None
        return info

    def maybe_start(self):
        self.poll_stdin()
        if self.active is not None:
            return False
        if self.waiting:
            if self.machine.quanta - self.waiting['start_quanta'] >= self.timeout_quanta:
                self._record('emulator', 'timeout', 'No terminal firmware response within the AT quantum budget.',
                             command_id=self.waiting['id'], command=self.waiting['command'])
                self.waiting = None
                self._response.clear()
            else:
                return False
        if not self.commands:
            return False
        info = self._safe()
        if info is None:
            return False
        if not self.session_open:
            work = dict(kind='open', event=self.OPEN_EVENT, payload=b'\x01\x00\x00\x00', size=4)
        else:
            command = self.commands.popleft()
            line = command['raw'] + self.machine.read(self.TERMINATOR, 1)
            work = dict(kind='command', event=self.RX_EVENT,
                        payload=bytes([len(line)]) + line, size=260,
                        command=command['command'], id=command['id'])
            self.waiting = dict(id=command['id'], command=command['command'], start_quanta=self.machine.quanta)
            self._response.clear()
        sp = self.cpu.reg(13)
        scratch = (sp - 32) & ~7
        self._saved_context = self.cpu.save()
        self.active = dict(work, stage='allocate', tcb=info['tcb'], task=info['logical_id'],
                           origin_sp=sp, scratch=scratch, original_scratch=self.machine.read(scratch, sp - scratch),
                           saved_cpu=self.cpu.snapshot())
        self.machine.write(scratch, bytes(sp - scratch))
        self.cpu.set_reg(13, scratch)
        self._call(self.ALLOC_OFFSET, [work['event'], work['size'], scratch])
        return True

    def _call(self, offset, args):
        for n, value in enumerate(args):
            self.cpu.set_reg(n, value)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch((self.machine.code_base + offset) | 1)

    def _returned_hook(self, uc, address, size, user):
        self.machine.pending = ('at_return', None) if self.active else ('trap', 'Unexpected AT callback return')
        uc.emu_stop()

    def on_return(self):
        work = self.active
        if not work or self._saved_context is None or self.cpu.reg(15) != self.sentinel:
            raise Trap('AT callback return without matching saved context/sentinel')
        current = self.machine.native.current()
        if current is None or current['tcb'] != work['tcb'] or self.cpu.reg(13) != work['scratch']:
            raise Trap('AT callback returned on a different native task or stack')
        if work['stage'] == 'allocate':
            descriptor = self.machine.u32(work['scratch'])
            payload = self.machine.u32(work['scratch'] + 4)
            if not descriptor or payload != descriptor + 2:
                raise Trap('Original AT message allocation returned an invalid descriptor')
            if int.from_bytes(self.machine.read(descriptor, 2), 'little') != work['event']:
                raise Trap('Original AT allocation returned a different message identifier')
            self.machine.write(payload, work['payload'] + bytes(work['size'] - len(work['payload'])))
            work['stage'] = 'send'
            self._call(self.SEND_OFFSET, [self.TASK, work['scratch']])
            return False
        self.machine.write(work['scratch'], work['original_scratch'])
        self.cpu.restore(self._saved_context)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('AT callback CPU context restoration failed')
        self.active, self._saved_context = None, None
        if work['kind'] == 'open':
            self.session_open = True
            self._record('host', 'session', 'Original AT session-open event sent to task29.')
        else:
            self._record('host', 'sent', work['command'], command_id=work['id'])
        return True

    def _observe_tx(self, uc, address, size, user):
        if not self.session_open and not self.active:
            return
        try:
            pointer = self.machine.u32(self.cpu.reg(1))
            header = self.machine.read(pointer, 12)
            if header[5] != self.TX_TASK or int.from_bytes(header[10:12], 'little') != self.TX_EVENT:
                return
            length = self.machine.read(pointer + 12, 1)[0]
            capacity = int.from_bytes(header[8:10], 'little')
            if length + 1 > capacity:
                raise Trap('Original AT TX length exceeds its message payload')
            data = self.machine.read(pointer + 13, length)
            self._record('firmware', 'tx', data.decode('ascii', errors='replace'), raw_hex=data.hex(),
                         command_id=self.waiting['id'] if self.waiting else None)
            if self.waiting:
                self._response.extend(data)
                lines = [line.strip() for line in bytes(self._response).decode('ascii', errors='replace').splitlines()]
                terminal = any(line in {'OK', 'ERROR', 'NO CARRIER', 'NO DIALTONE', 'BUSY', 'NO ANSWER', '0', '1', '3', '4', '6', '7', '8'}
                               or line.startswith(('+CME ERROR:', '+CMS ERROR:', 'CONNECT')) for line in lines)
                if terminal:
                    self.completed += 1
                    self.waiting = None
                    self._response.clear()
        except Trap as error:
            self.machine.pending = ('trap', str(error))
            uc.emu_stop()

    def snapshot(self):
        active = None if self.active is None else {k:v for k,v in self.active.items()
            if k not in {'payload', 'original_scratch', 'saved_cpu'}}
        return dict(session_open=self.session_open, active=active, waiting=self.waiting,
                    queued=[{'id':x['id'], 'command':x['command']} for x in self.commands],
                    completed=self.completed, closed=self.closed, enabled=self.enabled, sentinel=self.sentinel,
                    mechanism='original task29 parser, native allocation/send, observed task28 TX')