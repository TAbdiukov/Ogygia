"""Host file import through original OT756 album and filesystem APIs.

This is an explicit native-API bridge, not an optical/cable protocol. The host
supplies arguments on a verified suspended GUI task stack. Original firmware
allocates, writes, closes and reads the file, creates media links where needed,
and queues its original Java installer for JARs. Original tasks, interrupts and
NOR commits continue through ordinary Machine.run.
"""
from collections import deque
from hashlib import sha256
from pathlib import Path
from weakref import WeakKeyDictionary, ref

from unicorn import UC_HOOK_CODE
from phoneemu.errors import Trap
from phoneemu.file_transfer import CANCELLED_AFTER_OPEN, CANCELLED_BEFORE_OPEN, check_source, read_phone_file
from .native_at import architecture
from .firmware import IMAGE_SHA256
from .gui_wake import (COPIED_TIMER_CODE, GUI_CHANNEL, GUI_ENTRY, GUI_TIMER, GUI_TIMER_ARGS,
                       WAKE_CODE, blocked_gui, timer_packet, timer_receipt_in_use,
                       timer_receipts_idle)
from .storage_status import RECLAIM_ACTIVE, read_storage_status

BOUNDARY = 0x1B930
RECEIVE_RETURN, GUI_POLL_RETURN = 0x03E3D6A3, 0x03DF5CBB
CREATE, WRITE, CLOSE = 0x03C43648, 0x03B2E80C, 0x03B2DD5C
OPEN, READ = 0x03B2DCC8, 0x03B2E53E
LOOKUP, FLUSH_QUERY, SLEEP = 0x03B31578, 0x03B35174, 0x03B7C0E8
FILESYSTEM_LOCK = 0x0316084C
# CREATE calls C41120, which closes the previous cached handle through CLOSE
# and may wait for the filesystem mutex held by the original NOR worker.
CREATE_WAIT_FRAME_SIZE = 0xE0
CREATE_WAIT_RETURNS = {
    0x24: 0x03B80F27, 0x2C: 0x03B81297, 0x34: 0x03B8126D,
    0x3C: 0x03B7FA87, 0x40: 0x03B7FA2D, 0x5C: 0x03B7BF37,
    0x64: 0x03B2DD77, 0x84: 0x03C41145, 0x94: 0x03C436CB, 0xDC: BOUNDARY | 1,
}
JAVA_INSTALL, JAVA_GLOBAL, JAVA_CONTEXT = 0x03B025BC, 0x033BE1AC, 0x033BE2F0
JAVA_MODULE, JAVA_MESSAGE = 0x5002, 0x5318
JAVA_CODE = ((JAVA_INSTALL, 0x36), (0x03CEEF5A, 0x28), (0x03CEEE96, 0x66),
             (0x03CEEFB2, 0x4E), (0x03B00162, 0x7C), (0x03B01960, 0xC),
             (0x03B012AC, 0x6B4), (0x03CF09DC, 0x36),
             (0x03B1BA0C, 0x50), (0x03B1B9FC, 8), (0x03B028E8, 8),
             (0x03CEF09C, 8), (0x03B002F8, 4), (0x03CF0A14, 4))
CODE = ((0x254, 0x14), (0x03C417DA, 0x568), (CREATE, 0x2EE),
        (0x03B2D6B0, 0x77A), (0x03B2E080, 0x61C), (WRITE, 0x10),
        (LOOKUP, 0x44), (FLUSH_QUERY, 0x3C), (0x03B3586C, 8),
        (0x03B71FEC, 0x28), (SLEEP, 0x88), (0x03E3D69A, 0x26),
        (0x03DF5C1E, 0x120), (0x03B848A8, 0x10),
        # Receive peeks; only post-write acknowledgement removes a job. These
        # original paths make native queue-empty a durability fence.
        (0x14C6C, 0xCC), (0x03B6EFBC, 0x280), (0x03B71F14, 0xD8))
CREATE_WAIT_CODE = ((0x03C41120, 0x40), (0x03C414CC, 8), (0x03B2E148, 4), (0x03B7BF28, 0x22),
                    (0x03B6A048, 0x20), (0x03B7FA2C, 0x8C),
                    (0x03B81240, 0x68), (0x03B80F0C, 0x24))
SCRATCH, RESERVE, CHUNK = 0x400, 0x1000, 512
WAKE_SCRATCH, WAKE_RESERVE = 8, 0x200
TCB_CURRENT, IRQ_EPILOGUE = 0x2D30, (0x254, 0x258, 0x25C, 0x260, 0x264)
MAX_BYTES = 1024 * 1024 - 1
DOCUMENT_IMPORT_DEFAULT = True
MAX_DOCUMENT_BYTES = 262_144
DOCUMENT_FORMATS = {'.XHTML': 37, '.WML': 38, '.WMLC': 39, '.WMLSC': 40}
DOCUMENT_STEM_TRANSLATION = str.maketrans(dict.fromkeys('*/.?":,\\><;|', '-'))
UPLOAD_GUIDANCE = 'Open the phone’s 12-entry main menu and press any D-pad direction there.'
STORAGE_PHASES = frozenset(('close', 'error_close', 'flush_query', 'flush_sleep'))
STORAGE_PROGRESS_PHASES = STORAGE_PHASES | {'write', 'verify_close'}
# Native media types from C417DA/C41D42. Unsupported types stay explicit.
FORMATS = {'.jpg': (9, 15, '.JPG', '/UD/PHO/IMA'),
           '.jpeg': (9, 15, '.JPG', '/UD/PHO/IMA'),
           '.gif': (9, 14, '.GIF', '/UD/PHO/IMA'),
           '.bmp': (9, 13, '.BMP', '/UD/PHO/IMA'),
           '.png': (9, 16, '.PNG', '/UD/PHO/IMA'),
           '.mid': (5, 4, '.MID', '/UD/SOUND/MELO'),
           '.midi': (5, 4, '.MID', '/UD/SOUND/MELO'),
           '.wav': (5, 7, '.WAV', '/UD/SOUND/MELO'),
           '.amr': (5, 3, '.AMR', '/UD/SOUND/MELO'),
           '.mp3': (5, 6, '.MP3', '/UD/SOUND/MELO'),
           '.jar': (28, 36, '.JAR', '/UD/JAVA')}
_owners, _borrowed, _unfinished = WeakKeyDictionary(), WeakKeyDictionary(), WeakKeyDictionary()


def describe_native_open(memory, operand):
    """Decode the original OPEN selector for host traces without dereferencing file IDs."""
    # Native preparation at 0x03B730D6 branches on bit 31 before any string read.
    if operand & 0x80000000:
        return {"file_id": f"0x{operand:08X}"}
    path = memory.peek_c_string(operand, 0x68)
    if path is None:
        return {"path_pointer": f"0x{operand:08X}"}
    return {"path": path.decode("ascii", "replace")}


def borrowed(machine):
    try:
        return machine in _borrowed
    except TypeError:
        return False


def before_save(machine):
    if machine in _borrowed or machine in _unfinished:
        raise ValueError('Finish sending the file before saving, or reboot the phone')
    owner = _owners.get(machine)
    owner = owner() if owner is not None else None
    if owner is not None:
        if owner._handoff is not None or owner._java_workflow is not None:
            raise ValueError('Finish sending the file before saving, or reboot the phone')
        if owner.requested is not None:
            owner._cancel_queued()


def prepare_document(source, name):
    stem, _, suffix = name.rpartition('.')
    suffix = '.' + suffix.upper()
    media = DOCUMENT_FORMATS.get(suffix)
    if media is None:
        raise ValueError('Choose an XHTML, WML, WMLC or WMLSC document name')
    stem = stem.translate(DOCUMENT_STEM_TRANSLATION)
    size = len(stem.encode('utf-8'))
    if '\0' in stem or not 1 <= size <= min(41, 45 - len(suffix)):
        raise ValueError('Choose a nonempty document stem within the native 41-byte and 45-byte filename limits')
    payload = read_phone_file(source, MAX_DOCUMENT_BYTES, name_validated=True)
    return dict(stem=stem, category=30, media=media, payload=payload,
                path='/UD/HTML/' + stem + suffix, sha256=sha256(payload).hexdigest())


def prepare_file(path, *, document_import=DOCUMENT_IMPORT_DEFAULT, document_name=None):
    """Read once, bound the input, and use an unambiguous native filename."""
    source = Path(path)
    if document_name is not None and not document_import:
        raise ValueError('Enable the experimental document import to choose a document name')
    if document_import and (document_name is not None or source.suffix.upper() in DOCUMENT_FORMATS):
        return prepare_document(source, source.name if document_name is None else document_name)
    kind = FORMATS.get(source.suffix.lower())
    if kind is None:
        raise ValueError('Choose a JPG, GIF, BMP, PNG, MIDI, WAV, AMR, MP3 or Java JAR file')
    stem = source.stem
    payload = read_phone_file(source, MAX_BYTES)
    category, media, suffix, directory = kind
    if suffix == '.JPG':
        from .jpeg_codec import decode
        try:
            decode(payload)
        except (ValueError, TypeError) as error:
            raise ValueError('Choose a supported baseline JPEG: '+str(error)) from error
    request = dict(stem=stem, category=category, media=media, payload=payload,
                   path=directory + '/' + stem + suffix, sha256=sha256(payload).hexdigest())
    if suffix == '.JAR':
        from .java_package import inspect_jar
        request['java_package'] = inspect_jar(payload)
    return request


class NativeFileTransfer:
    """One bounded asynchronous native import, with full CPU restoration."""
    MAX_WAIT = 131072
    MAX_CALL = 131072
    MAX_CREATE = 1048576  # Absolute host bound, even if storage is making progress.
    MAX_FLUSH = 1048576  # Host work limit across both native drain loops.
    STORAGE_SAMPLE_EPOCHS = 32

    def __init__(self, machine, *, document_import=DOCUMENT_IMPORT_DEFAULT):
        owner = _owners.get(machine)
        if owner is not None and owner() is not None:
            raise ValueError('This phone already has a file-transfer owner')
        if machine in _unfinished or machine in _borrowed:
            raise ValueError('File transfer was interrupted. Reboot the phone before trying again.')
        self.machine = machine
        self.document_import = document_import
        self.requested = self.active = self.hook = self.guard_hook = None
        self._handoff = None
        self._irq_exit = None
        self._begin_token, self._return_token = object(), object()
        self.last_result = None
        self.recent = deque(maxlen=16)
        self._java_observer = self._java_workflow = None
        self._display_request = None
        self._queue_length = self._reclaim = None
        self._next_storage_sample = 0
        self._queue_progress = self._nor_progress = self._sampled_operations = 0
        self._queue_admitted = False
        self._sequence = 0
        _owners[machine] = ref(self)

    @property
    def busy(self):
        return (self.requested is not None or self.active is not None
                or self._java_workflow is not None)

    @property
    def can_cancel(self):
        if self._handoff is not None or self._java_workflow is not None or self.machine.halted is not None:
            return False
        work = self.active
        if work is None:
            return self.requested is not None
        if work.get('cancel_requested'):
            return False
        return (work['phase'] in ('gui_wake', 'create')
                or work['phase'] == 'write' and len(work['request']['payload']) - work['offset'] > CHUNK)

    @property
    def progress(self):
        """Presentation facts sampled from existing work, without guest reads."""
        request = self._display_request
        if request is None:
            return None
        w = self.active
        receipt = self.last_result or {}
        workflow = self._java_workflow
        size = len(request['payload'])
        waiting_for_queue = (self.requested is not None and not self.requested['verify_only']
                             and self._queue_length != 0)
        row = dict(transfer_id=request['transfer_id'], filename=request['filename'], size=size,
                   accepted=0, verified=0, verification_complete=False, durable=False,
                   java=request['media'] == 36, java_install_requested=False, installed=False,
                   active=self.busy, can_cancel=self.can_cancel,
                   stage='queue' if waiting_for_queue else 'waiting',
                   queue_check=request['queue_check'], queue_length=self._queue_length,
                   finalize_step=True,
                   detail=('Use Hide if needed. ' + UPLOAD_GUIDANCE),
                   error=None, rejected=False, completed=[])
        if receipt:
            row.update({key: receipt[key] for key in ('accepted', 'verified', 'verification_complete',
                'durable', 'java_install_requested', 'installed', 'error', 'rejected') if key in receipt})
            if receipt.get('java_install_requested'):
                row['completed'] = ['sending', 'cleanup', 'verifying', 'finalizing']
        if workflow is not None:
            row.update(accepted=size, verified=size, verification_complete=True,
                       java_install_requested=True, durable=True, stage='installing',
                       installation_accepted=workflow['phase'] == 'verifying',
                       completed=['sending', 'cleanup', 'verifying', 'finalizing'],
                       detail='The phone is processing the app. Respond to any installation question on the phone.')
        if w is not None:
            phase = w['phase']
            post_install = w['request'].get('post_install', False)
            row.update(accepted=size if w['request']['verify_only'] else w['offset']+w.get('accepted_partial', 0),
                       verified=w['verified'], verification_complete=w.get('verification_complete', False),
                       stage='sending', detail='The phone is accepting file data.')
            if w['offset'] == size or w['request']['verify_only']:
                row['completed'] = ['sending']
            if row['verification_complete'] and (phase == 'verify_close' or phase in STORAGE_PHASES):
                row.update(stage='finalizing', completed=['sending', 'cleanup', 'verifying'],
                           detail='All bytes verified. Waiting for the phone to finish its final storage work.')
            elif phase in STORAGE_PHASES:
                busy = w.get('last_flush_busy') or 0
                reclaiming = bool(busy & 1 or self._reclaim in RECLAIM_ACTIVE)
                detail = ('The phone is reclaiming flash space and saving queued changes.'
                          if reclaiming and busy & 2 else
                          'The phone is reclaiming flash space.' if reclaiming else
                          'The phone is saving queued changes.')
                commits = getattr(self.machine.flash, 'completed_operations', 0) - w['cleanup_start']
                row.update(stage='cleanup', detail=detail, storage_commits=commits//64*64)
                if (not w['request']['verify_only'] and w['offset'] == size
                        and not (w.get('cancel_requested') or w.get('error'))):
                    percent = 100 * commits // (2 * size)
                    if w.get('reclaim_seen'):
                        percent = max(50, percent)
                    row.update(storage_phase='Reclaiming' if reclaiming else 'Saving',
                               storage_percent=min(99, percent))
            elif phase == 'gui_wake':
                row.update(stage='waiting', detail='Waking the phone’s file service with a native timer.')
            elif phase == 'create':
                row.update(stage='waiting', detail='The phone is opening the file.')
                if w['create_storage_wait']:
                    commits = w['create_nor_count']-w['storage_start']
                    row.update(detail='The phone is finishing earlier storage work before opening the file.',
                               storage_commits=commits//64*64)
            elif phase in ('verify_lookup', 'verify_open', 'read'):
                row.update(stage='verifying', completed=['sending', 'cleanup'],
                           detail='Reading back the original bytes and checking the end of the file.')
            elif phase == 'java_install':
                row.update(stage='installing', durable=True,
                           completed=['sending', 'cleanup', 'verifying', 'finalizing'],
                           detail='Sending the installation request to the phone’s Java service.')
            if post_install:
                row.update(stage='installing', verified=size, verification_complete=True,
                           completed=['sending', 'cleanup', 'verifying', 'finalizing'],
                           detail='The app was accepted. The phone is confirming that it was saved.')
            if w.get('error'):
                row.update(rejected=w.get('rejected', False),
                           detail=w['error']+' The phone is closing the file and finishing storage cleanup.')
            if w.get('cancel_requested'):
                row['cancelling'] = True
                if phase in ('gui_wake', 'create', 'write'):
                    row['detail'] = 'Waiting for the current phone call to return.'
        elif workflow is None and receipt:
            if receipt['status'] == 'CANCELLED':
                row.update(stage='cancelled', active=False, detail=receipt['detail'])
            else:
                row.update(stage='done' if receipt['status'] == 'PASS' else 'error', active=False,
                           detail=(receipt.get('error') or 'The file could not be confirmed.'
                                   if receipt['status'] != 'PASS' else
                                   "Open JBlend's All view to run the installed app." if receipt.get('installed') else
                                   'The file was saved and its original bytes were verified.'))
        elif self.requested is not None and self.requested['wake_timer_id'] is not None:
            row['detail'] = 'Waiting for the phone to receive its wake timer. ' + UPLOAD_GUIDANCE
        if row['queue_check'] and (self._queue_admitted or self.requested is not None
                                  and self._queue_length == 0):
            row['completed'].insert(0, 'queue')
        if self.machine.halted is not None and self.busy:
            row.update(stage='error', active=False, can_cancel=False, cancelling=False, error=str(self.machine.halted),
                       detail='Reboot the phone or load a state before trying again.')
        return row

    def request(self, path, *, document_name=None):
        self._queue(path, verify_only=False, document_name=document_name)

    def verify_existing(self, path):
        """Drain and verify an existing native file against newly supplied bytes.

        This starts a distinct read-only verification request. It neither
        reconstructs a previous import request nor claims to have created it.
        """
        self._queue(path, verify_only=True)

    def _queue(self, path, *, verify_only, document_name=None):
        if self.busy:
            raise ValueError('Wait for the current file transfer to finish')
        m = self.machine
        if m.halted is not None or m.milestones.get('POWER_OFF'):
            raise ValueError('Start the phone before sending a file')
        if m.flash.read_only or m.flash.path is None:
            raise ValueError('Sending a file requires writable persistent phone storage')
        source = Path(path)
        check_source(source, m.flash.path, getattr(getattr(m, 'firmware', None), 'path', None))
        request = prepare_file(path, document_import=self.document_import, document_name=document_name)
        self._code()
        if request['media'] == 36 and not verify_only:
            self._java_code()
            self._java_ready()
        self._sequence += 1
        filename = request['path'].rsplit('/', 1)[-1] if request['category'] == 30 else source.name
        request.update(transfer_id=self._sequence, filename=filename, queue_check=not verify_only)
        self._display_request = request
        self.last_result = None
        self._queue_prepared(request, verify_only=verify_only)

    def _queue_prepared(self, request, *, verify_only, post_install=False):
        """Queue a fresh request, retaining the originally selected immutable bytes."""
        m = self.machine
        self.requested = dict(request, queued=m.quanta, verify_only=verify_only,
                              post_install=post_install, wake_timer_id=None)
        if not post_install:
            self._queue_admitted = False
        self._queue_progress = self._nor_progress = m.quanta
        self._sampled_operations = getattr(m.flash, 'completed_operations', 0)
        self._sample_storage(force=True)
        if self.hook is None:
            self.hook = m.uc.hook_add(UC_HOOK_CODE, self._boundary, begin=BOUNDARY, end=BOUNDARY)
        m.trace('host', 'file_transfer_queued', path=request['path'], size=len(request['payload']),
                operation='verify-existing' if verify_only else 'import',
                policy='host native-API import; firmware owns filesystem and NOR')

    def _sample_storage(self, *, force=False):
        work = self.active
        quanta = self.machine.quanta
        if not force and quanta < self._next_storage_sample:
            return
        queue, self._reclaim = read_storage_status(self.machine.read)
        if queue is not None and queue != self._queue_length:
            self._queue_progress = quanta
        self._queue_length = queue
        operations = getattr(self.machine.flash, 'completed_operations', 0)
        if operations > self._sampled_operations:
            self._nor_progress = quanta
            self._sampled_operations = operations
        if work is not None and 'cleanup_start' in work and self._reclaim in RECLAIM_ACTIVE:
            work['reclaim_seen'] = True
        self._next_storage_sample = quanta + self.STORAGE_SAMPLE_EPOCHS

    def cancel(self):
        if not self.can_cancel:
            return False
        if self.active is None:
            self._cancel_queued()
        else:
            self.active['cancel_requested'] = True
        return True

    def _cancel_queued(self):
        request, self.requested = self.requested, None
        row = dict(status='CANCELLED', path=request['path'], size=len(request['payload']),
                   sha256=request['sha256'], accepted=0, verified=0, durable=False,
                   verification_complete=False, rejected=False, error=None, detail=CANCELLED_BEFORE_OPEN,
                   operation='verify-existing' if request['verify_only'] else 'import')
        self.last_result = row
        self.recent.append(row)
        self.machine.trace('host', 'file_transfer_finished', **row)

    def _read(self, address, size):
        if (type(address) is not int or type(size) is not int or not 0 < size <= 0x100000
                or not any(r.base <= address < address + size <= r.base + r.size
                           and 'r' in r.permissions and 'w' in r.permissions
                           for r in self.machine.memory.descriptors)):
            raise ValueError('Native file import requires bounded writable task RAM')
        value = self.machine.read(address, size)
        if len(value) != size:
            raise ValueError('Short file-transfer task RAM read')
        return value

    def _word(self, address):
        return int.from_bytes(self._read(address, 4), 'little')

    def _code(self):
        m = self.machine
        from phoneemu.firmware import FirmwareImage
        from .board import Board
        from .rom_library import RomLibrary
        if (type(m.board) is not Board or m.board.machine is not m
                or type(m.rom_library) is not RomLibrary or m.rom_library.machine is not m):
            raise ValueError('Native file transfer requires its own original library and board')
        image = m.firmware
        if (type(image) is not FirmwareImage or type(image.data) is not bytes
                or image.data is not image.file_data or image.sha256 != IMAGE_SHA256):
            raise ValueError('File transfer requires the supported original OT756 image')
        m.rom_library._image()
        for address, count in CODE:
            m.rom_library._original(address, count)
        if m.read(0x1B838, 0x128) != image.data[0xFDAD94:0xFDAEBC]:
            raise ValueError('Native file-transfer receive code differs')
        request = self.active['request'] if self.active is not None else self.requested
        if request is not None and request['media'] == 36 and not request['verify_only']:
            self._java_code()

    def _java_code(self):
        for address, size in JAVA_CODE:
            self.machine.rom_library._original(address, size)

    def _java_ready(self):
        """Require the original constructed service and a registered channel."""
        g, context = JAVA_GLOBAL, JAVA_CONTEXT
        if (self._word(g) != 0x03B1BA0C or self._word(context) != 0x03B1B9FC
                or tuple(self._word(context+4*i) for i in range(1, 6))
                    != (g+0xC, g+0x190, g+0x10, g+0xF8, g+0x22C)
                or self._read(g+576, 1) != b'\0'):
            raise ValueError('Wait for JBlend to be idle. ' + UPLOAD_GUIDANCE)
        count = self._read(0x033BBBD4, 1)[0]
        if not 1 <= count <= 8:
            raise ValueError('Native JBlend module registry is unavailable')
        channels = [int.from_bytes(self._read(0x033BBBDC+8*i, 2), 'little')
                    for i in range(count) if self._word(0x033BBBD8+8*i) == JAVA_MODULE]
        if len(channels) != 1 or not 0 < channels[0] <= 255:
            raise ValueError('Native JBlend installation channel is unavailable')
        return channels[0]

    def _wake_code(self):
        m = self.machine
        for start, end in WAKE_CODE:
            m.rom_library._original(start, end-start)
        address, offset, size = COPIED_TIMER_CODE
        if m.read(address, size) != m.firmware.data[offset:offset+size]:
            raise ValueError('Native file-transfer timer booking code differs')

    def _owner(self):
        m, c = self.machine, self.machine.cpu
        from .native_at import borrowed as at_borrowed
        from .text_input import _borrowed as typing_borrowed
        if (at_borrowed(m) or m in typing_borrowed or m.remapped is not True
                or m.halted is not None or m.pending is not None or m.device_transaction is not None
                or c.cpsr & 0x3F != 0x33 or c.reg(15) != BOUNDARY
                or self._read(0x2D34, 2) != b'\0\0' or m.board.interrupts.depth):
            return None
        pool, count, stride = (self._word(a) for a in (0x660, 0x664, 0x668))
        tcb, sp = self._word(TCB_CURRENT), c.reg(13)
        if ((pool, count, stride) != (0x1A3C, 50, 0x40)
                or not pool <= tcb < pool + count * stride or (tcb-pool) % stride or sp & 3):
            return None
        base, size = self._word(tcb+0x18), self._word(tcb+0x1C)
        if not 0 < size <= 0x100000 or base & 3:
            return None
        entry = self._word(base)
        is_gui = entry == GUI_ENTRY
        scratch = SCRATCH if is_gui else WAKE_SCRATCH
        reserve = RESERVE if is_gui else WAKE_RESERVE
        low = sp-scratch-reserve
        if not base <= low < sp < sp+32 <= base+size:
            return None
        self._read(base, size)
        if is_gui and (sp & 7 or self._word(base+size-12) != 0x03B80EF3):
            return None
        if not is_gui and (self.requested['wake_timer_id'] is not None
                           or not timer_receipts_idle(self._read)):
            return None
        from .machine import COPY_RANGES
        if any(low < a+n and a < sp+32 for a, _, n in COPY_RANGES):
            return None
        output, channel = c.reg(7), c.reg(4)
        descriptor = m.read(0x03B848A8, 16)
        limit, first = int.from_bytes(descriptor[:2], 'little'), int.from_bytes(descriptor[8:12], 'little')
        frame = self._read(sp, 32)
        if (channel < first or (channel-first) % 0x28 or (channel-first)//0x28 > limit
                or int.from_bytes(frame[:4], 'little') != output
                or int.from_bytes(frame[8:12], 'little') != channel+12
                or not (output+12 <= low or output >= sp+32)):
            return None
        self._read(channel, 0x28)
        original_output = self._read(output, 12)
        if original_output[0] not in (0, 1, 2):
            return None
        channel_index = (channel-first)//0x28
        packet, gui = None, None
        wrapper_size = 12
        if is_gui:
            if (int.from_bytes(frame[28:32], 'little') != RECEIVE_RETURN
                    or output != sp+32 or self._word(output+12) != GUI_POLL_RETURN
                    or channel_index != int.from_bytes(self._read(GUI_CHANNEL, 2), 'little')):
                return None
            packet = timer_packet(self._read, original_output, low, sp+32)
            if packet is not None and packet['matched']:
                return None  # An original animation timer keeps its native handler.
            wrapper_size = 16
        else:
            gui = blocked_gui(self._read, descriptor, pool, count, stride)
            if gui is None:
                return None
        self._read(TCB_CURRENT, 6)
        return dict(tcb=tcb, sp=sp, base=base, size=size, frame=frame,
                    entry=entry, output=output, scratch=sp-scratch, scratch_size=scratch,
                    reserve=reserve, wrapper=self._read(output, wrapper_size),
                    channel_index=channel_index, gui=gui, timer_packet=packet,
                    tcb_bytes=tcb.to_bytes(4, 'little'))

    def _boundary(self, uc, address, width, data):
        m, c = self.machine, self.machine.cpu
        if width != 2 or m.pending is not None:
            return
        if self.active is not None:
            owner = self.active['owner']
            if self._word(0x2D30) != owner['tcb'] or c.reg(13) != owner['scratch']:
                return
            if self._read(0x2D34, 2) != b'\0\0' or m.board.interrupts.depth or c.cpsr & 0x3F != 0x33:
                self._fail('Native file API returned in a foreign mode/gate')
            self._handoff = 'return'
            m.pending = ('stop', self._return_token)
            uc.emu_stop()
        elif self.requested is not None and (self.requested['verify_only'] or self._queue_length == 0):
            try:
                owner = self._owner()
            except (ValueError, OverflowError):
                return
            if owner is not None:
                self._handoff = 'begin'
                m.pending = ('stop', self._begin_token)
                uc.emu_stop()

    def _fail(self, reason):
        _unfinished[self.machine] = reason
        self.machine.halted = reason
        raise Trap(reason)

    def _guard(self, uc, address, width, data):
        work = self.active
        if work is None:
            return
        owner, m = work['owner'], self.machine
        # These fixed, prevalidated low-RAM bytes are live. Most storage work
        # runs on other tasks and needs no host CPU register access.
        gate = m.read(TCB_CURRENT, 6)
        gui = owner['gui']
        if gui is not None and int.from_bytes(gate[:4], 'little') == gui['tcb']:
            self._fail('Native GUI scheduled before file-transfer wake restored; reboot required')
        if self._irq_exit is not None or address in IRQ_EPILOGUE:
            if self._irq_stack_return(address, width):
                return
        if (gate[5] == 0 and gate[:4] == owner['tcb_bytes']
                and not (0x03B80F14 <= address < 0x03B80F26 or 0x03B69FC0 <= address < 0x03B69FD0)
                and m.cpu.cpsr & 31 == 0x13
                and not owner['scratch']-owner['reserve'] <= m.cpu.reg(13) <= owner['scratch']):
            self._fail('Native file API exceeded its owned task stack reserve')

    def _irq_stack_return(self, address, width):
        """Observe the original outer IRQ's depth-store/SP-restore interval.

        ARM258 publishes native depth zero before ARM264 restores task SP.
        Only the continuously observed original five-instruction epilogue can
        therefore retain IRQ-workspace SP while the ordinary depth is zero.
        The complete root save frame must still belong to this borrowed call.
        """
        sequence = IRQ_EPILOGUE
        m, c, o = self.machine, self.machine.cpu, self.active['owner']
        if (address not in sequence or width != 4 or c.cpsr & 0xBF != 0x93
                or self._word(0x2D30) != o['tcb'] or c.reg(4) != 0x2D35
                or c.reg(5) != 0 or c.reg(7) != 0x06002800
                or c.reg(8) != 0x3C2FC or c.reg(13) != 0x3C2F8):
            self._irq_exit = None
            return False
        m.rom_library._original(0x254, 0x14)
        root = self._word(0x3C3F8)
        if not o['scratch']-o['reserve'] <= root < root+0x34 <= o['scratch']:
            self._irq_exit = None
            return False
        frame = self._read(root, 0x34)
        expected_depth = 1 if address in (0x254, 0x258) else 0
        if self._read(0x2D35, 1) != bytes((expected_depth,)):
            self._irq_exit = None
            return False
        if address == 0x254:
            saved_cpsr, saved_pc = int.from_bytes(frame[:4], 'little'), int.from_bytes(frame[0x30:], 'little')
            if saved_cpsr & 0x9F != 0x13:
                self._irq_exit = None
                return False
            m.rom_library._original(saved_pc, 2 if saved_cpsr & 0x20 else 4)
            self._irq_exit = dict(next=0x258, root=root, frame=frame)
            return False
        witness = self._irq_exit
        if witness is None or witness != dict(next=address, root=root, frame=frame):
            self._irq_exit = None
            return False
        self._irq_exit = (dict(next=sequence[sequence.index(address)+1], root=root, frame=frame)
                          if address != sequence[-1] else None)
        return address >= 0x25C

    def _put(self, offset, value):
        if type(value) is int:
            value = value.to_bytes(4, 'little')
        if offset < 0 or offset+len(value) > self.active['owner']['scratch_size']:
            self._fail('File-transfer argument exceeds its owned scratch extent')
        self.machine.write(self.active['owner']['scratch']+offset, value)

    def _call(self, phase, address, args, stacked=()):
        work, m = self.active, self.machine
        self._code()
        work['phase'], work['call_started'] = phase, m.quanta
        if phase in STORAGE_PHASES and 'cleanup_start' not in work:
            work['cleanup_start'] = getattr(m.flash, 'completed_operations', 0)
            work['reclaim_seen'] = self._reclaim in RECLAIM_ACTIVE
        if phase == 'create':
            work.update(create_storage_wait=False, create_progress=m.quanta,
                        create_nor_count=getattr(m.flash, 'completed_operations', 0))
        for i, value in enumerate(stacked):
            self._put(i*4, value)
        for i, value in enumerate(args):
            m.cpu.set_reg(i, value)
        m.cpu.set_reg(13, work['owner']['scratch'])
        m.cpu.set_reg(14, BOUNDARY | 1)
        m.cpu.branch(address | 1)

    def _creator_waits_for_storage(self, owner):
        """Identify the original storage mutex wait within this create call."""
        try:
            task = self._read(owner['tcb']+0x14, 0x16)
            sp = int.from_bytes(task[:4], 'little')
            if (task[0x15] != 4 or sp != owner['scratch']-CREATE_WAIT_FRAME_SIZE
                    or int.from_bytes(task[0x10:0x14], 'little') != FILESYSTEM_LOCK+4
                    or self._word(TCB_CURRENT) == owner['tcb']):
                return False
            frame = self._read(sp, CREATE_WAIT_FRAME_SIZE)
            words = {offset: int.from_bytes(frame[offset:offset+4], 'little')
                     for offset in (*CREATE_WAIT_RETURNS, 0, 4, 0x30, 0x48)}
            return (all(words[offset] == address for offset, address in CREATE_WAIT_RETURNS.items())
                    and words[0] == words[0x48] == owner['tcb']
                    and words[4] == FILESYSTEM_LOCK and words[0x30] == FILESYSTEM_LOCK+4
                    and self._word(FILESYSTEM_LOCK+4) == sp+0x44)
        except ValueError:
            return False

    def _observe_creator(self, work):
        m = self.machine
        waiting = self._creator_waits_for_storage(work['owner'])
        if waiting and not work['create_storage_wait']:
            for address, count in CREATE_WAIT_CODE:
                m.rom_library._original(address, count)
            m.trace('host', 'file_transfer_creator_wait', path=work['request']['path'],
                    quanta=m.quanta, nor=m.flash.completed_operations)
        commits = getattr(m.flash, 'completed_operations', 0)
        if waiting and work['create_storage_wait'] and commits > work['create_nor_count']:
            work['create_progress'] = m.quanta
        work.update(create_storage_wait=waiting, create_nor_count=commits)

    def _next_write(self):
        w = self.active
        data = w['request']['payload'][w['offset']:w['offset']+CHUNK]
        self._put(256, data)
        self._put(136, 0)
        self._call('write', WRITE, (w['handle'], w['owner']['scratch']+256, len(data), w['owner']['scratch']+136))

    def _next_read(self):
        w = self.active
        count = min(CHUNK, len(w['request']['payload'])-w['verified']+1)
        self._put(136, 0)
        self._call('read', READ, (w['handle'], w['owner']['scratch']+256, count, w['owner']['scratch']+136))

    def _begin_flush(self, following):
        w = self.active
        if w['flush_started'] is None:
            w['flush_started'] = self.machine.quanta
        w['flush_following'] = following
        w['last_flush_busy'] = None
        w['flush_history'].append(dict(started=self.machine.quanta, following=following,
                                      queries=0, sleeps=0, busy={0: 0, 1: 0, 2: 0, 3: 0}))
        self._query_flush()

    def _query_flush(self):
        w = self.active
        self._put(136, b'\xFF')
        self._call('flush_query', FLUSH_QUERY, (w['owner']['scratch']+136,))

    def _begin_verify(self):
        w = self.active
        s = w['owner']['scratch']
        self._put(64, w['request']['path'].encode('utf-8')+b'\0')
        self._put(128, b'\xFF')
        if w['request']['verify_only'] and w.get('file_id') is None:
            self._put(132, 0xFFFFFFFF)
            self._call('verify_lookup', LOOKUP, (s+64, s+132))
        else:
            self._call('verify_open', OPEN, (s+64, s+128, 1, 0o700))

    def _retained(self):
        w, m = self.active, self.machine
        o = w['owner']
        if (self._word(o['tcb']+0x18) != o['base'] or self._word(o['tcb']+0x1C) != o['size']
                or self._word(o['base']) != o['entry']
                or self._read(o['sp'], 32) != o['frame']
                or self._read(o['output'], len(o['wrapper'])) != o['wrapper']
                or (o['gui'] is None and (self._word(o['base']+o['size']-12) != 0x03B80EF3
                    or int.from_bytes(self._read(GUI_CHANNEL, 2), 'little') != o['channel_index']))):
            self._fail('Native file-transfer retained receive frame/output changed')
        packet = o['timer_packet']
        if packet is not None and (self._read(packet['address'], 24) != packet['signature']
                                   or timer_receipt_in_use(self._read, packet['timer_id'])):
            self._fail('Native file-transfer GUI timer packet changed or matched an animation receipt')

    def _restore_call(self):
        w, m = self.active, self.machine
        self._retained()
        self.machine.write(w['owner']['scratch'], w['scratch_before'])
        m.cpu.restore(w['saved'])
        if architecture(m.cpu) != w['architecture']:
            self._fail('Native file-transfer CPU/banks/CP15 restoration differs')
        del _borrowed[m]
        m.uc.hook_del(self.guard_hook)
        self.guard_hook = None
        self.active = None

    def _wake_returned(self, timer_id):
        w, m = self.active, self.machine
        gui = w['owner']['gui']
        self._wake_code()
        if (not 0 <= timer_id < 0xFFFF
                or not timer_receipts_idle(self._read)
                or self._word(gui['tcb']+0x14) != gui['saved']
                or self._word(gui['tcb']+0x18) != gui['base']
                or self._word(gui['tcb']+0x1C) != gui['size']
                or self._read(gui['saved'], len(gui['chain'])) != gui['chain']):
            self._fail('Native file-transfer wake timer or blocked GUI frame changed; reboot required')
        self._restore_call()
        self.requested['wake_timer_id'] = timer_id
        m.trace('host', 'file_transfer_gui_wake', timer_id=timer_id,
                full_cpu_restored=True, path=self.requested['path'])
        if w.get('cancel_requested'):
            self._cancel_queued()

    def _finish(self, error=None):
        w, m = self.active, self.machine
        self._restore_call()
        cancelled = not error and w.get('cancel_requested')
        row = dict(status='FAIL' if error else 'CANCELLED' if cancelled else 'PASS', path=w['request']['path'],
                   size=len(w['request']['payload']), sha256=w['request']['sha256'],
                   file_id=w.get('file_id'), verified=w['verified'], error=error,
                   full_cpu_restored=True, native_call_opportunities=m.quanta-w['started'],
                   native_irq_entries=m.irq_entries-w['irqs'], policy='host native-API import')
        row.update(operation='verify-existing' if w['request']['verify_only'] else 'import',
                   durable=not (error or cancelled) or w.get('storage_verified', False),
                   native_flush_history=w['flush_history'],
                   accepted=w['offset']+w.get('accepted_partial', 0),
                   verification_complete=w.get('verification_complete', False),
                   rejected=w.get('rejected', False), native_error=w.get('native_error'))
        if cancelled:
            row['detail'] = CANCELLED_AFTER_OPEN
        package = w['request'].get('java_package')
        if package is not None:
            row.update(java_install_requested=w.get('java_install_requested', False),
                       java_name=package['name'], java_vendor=package['vendor'],
                       java_version=package['version'])
            if w.get('java_install_requested'):
                row.update(java_channel=w['java_channel'], java_message=JAVA_MESSAGE,
                           java_request_return=w['java_request_return'])
        if w['request'].get('post_install'):
            workflow = self._java_workflow
            terminal = dict(workflow['receipt'], status=row['status'], error=error,
                            installed=not error, persistence_confirmed=not error,
                            durable=not error, native_installer=workflow['event'],
                            post_install_verification=row)
            if error:
                terminal['error'] = 'The app was accepted, but its saved file could not be confirmed: '+error
            row = terminal
            self._java_workflow = None
        elif w.get('java_install_requested'):
            self._java_workflow = dict(observer=self._java_observer, request=w['request'],
                                       receipt=row, phase='waiting')
            self._java_observer = None
        elif self._java_observer is not None:
            self._java_observer.close()
            self._java_observer = None
        self.last_result = row
        self.recent.append(row)
        self.requested = None
        m.trace('host', 'file_transfer_finished', **row)

    def _poll_java(self):
        """Consume passive terminal evidence only after the validated producer return."""
        flow = self._java_workflow
        if flow is None or flow['phase'] != 'waiting':
            return
        event = flow['observer'].result
        if event is None:
            return
        flow['observer'].close()
        event = dict(event, producer_return_confirmed=True)
        flow['event'] = event
        if event['status'] == 'native-installer-succeeded':
            flow['phase'] = 'verifying'
            # A distinct native read/drain request proves the bytes survived
            # installer work. No second install, old age, or source reread.
            self._queue_prepared(flow['request'], verify_only=True, post_install=True)
            return
        rejected = event['status'] == 'native-installer-rejected'
        error = (f"The phone rejected the Java app (firmware reason {event['reason']:#x})."
                 if rejected else 'The phone’s installation result could not be verified. Check JBlend on the phone.')
        row = dict(flow['receipt'], status='FAIL', error=error, rejected=rejected,
                   installed=False, persistence_confirmed=False, durable=False,
                   native_installer=event)
        self.last_result = row
        self.recent.append(row)
        self._java_workflow = None
        self.machine.trace('host', 'java_install_finished', **row)

    def _returned(self):
        w, m = self.active, self.machine
        self._code()
        result, phase = m.cpu.reg(0), w['phase']
        if phase == 'gui_wake':
            self._wake_returned(result)
            return
        self._retained()
        s = w['owner']['scratch']
        if result != 0 and phase not in ('flush_sleep', 'java_install'):
            error = f'Phone file {phase} failed ({result:#x})'
            w.update(rejected=True, native_error=dict(operation=phase, result=result))
            if phase in ('close', 'verify_close', 'error_close'):
                self._fail(error+'; native handle ownership is unresolved, reboot required')
            if w.get('handle') is not None and phase not in ('close', 'verify_close', 'error_close'):
                w['error'] = error
                self._call('error_close', CLOSE, (w['handle'],))
            else:
                self._finish(error)
            return
        if phase == 'create':
            w['handle'], w['file_id'] = self._read(s+128, 1)[0], self._word(s+132)
            if w['handle'] >= 20 or w['file_id'] in (0, 0xFFFFFFFF):
                self._fail('Native file creator returned an invalid handle/identity')
            if w.get('cancel_requested'):
                self._call('close', CLOSE, (w['handle'],))
            else:
                self._next_write()
        elif phase == 'write':
            count = min(CHUNK, len(w['request']['payload'])-w['offset'])
            actual = self._word(s+136)
            if actual != count:
                w.update(rejected=True, native_error=dict(operation=phase, accepted=actual, expected=count))
                w['accepted_partial'] = actual if 0 <= actual < count else 0
                w['error'] = f'Phone storage accepted {actual} of {count} bytes; partial file may remain'
                self._call('error_close', CLOSE, (w['handle'],))
                return
            w['offset'] += actual
            if w.get('cancel_requested') or w['offset'] == len(w['request']['payload']):
                self._call('close', CLOSE, (w['handle'],))
            else:
                self._next_write()
        elif phase == 'close':
            w['handle'] = None
            self._begin_flush('finish' if w.get('cancel_requested') else 'verify_open')
        elif phase == 'flush_query':
            busy = self._read(s+136, 1)[0]
            if busy not in (0, 1, 2, 3):
                self._fail('Native filesystem query returned an unknown busy mask')
            record = w['flush_history'][-1]
            w['last_flush_busy'] = busy
            if busy & 1:
                w['reclaim_seen'] = True
            record['queries'] += 1
            record['busy'][busy] += 1
            if busy:
                record['sleeps'] += 1
                # Same original Sleep(100) used by B351B0 and shutdown's
                # B5CAF4 native drain loops. Guest timer/scheduling work runs.
                self._call('flush_sleep', SLEEP, (100,))
            else:
                if getattr(m.flash, 'pending', None) is not None or getattr(m.flash, 'phase', None) is not None:
                    self._fail('Native filesystem idle query retains unfinished NOR work')
                record['finished'] = m.quanta
                following = w['flush_following']
                if following == 'verify_open':
                    self._begin_verify()
                elif (following == 'finish' and w['request']['media'] == 36
                      and not w['request']['verify_only'] and not w.get('cancel_requested')):
                    w['storage_verified'] = True
                    try:
                        w['java_channel'] = self._java_ready()
                    except ValueError as error:
                        self._finish('File saved, but installation was not requested: '+str(error))
                    else:
                        # The original producer allocates an owned24-byte
                        # packet and posts5318 to the actual Java service.
                        from .java_install_status import create
                        try:
                            self._java_observer = create(m, w['file_id'], w['java_channel'])
                        except ValueError as error:
                            self._finish('File saved, but installation status is unavailable: '+str(error))
                        else:
                            self._call('java_install', JAVA_INSTALL, (w['file_id'], 28, 36))
                else:
                    self._finish(w.get('error') if following == 'error_finish' else None)
        elif phase == 'flush_sleep':
            self._query_flush()  # Sleep has no file status result to interpret.
        elif phase == 'verify_lookup':
            w['file_id'] = self._word(s+132)
            if w['file_id'] in (0, 0xFFFFFFFF):
                self._fail('Native existing-file lookup returned an invalid identity')
            if w['request'].get('post_install'):
                expected = self._java_workflow['receipt']['file_id']
                if w['file_id'] != expected:
                    w['native_error'] = dict(operation='verify_lookup',
                        expected_file_id=expected, file_id=w['file_id'])
                    self._finish('The file identity changed during installation; the saved app could not be confirmed.')
                    return
            self._begin_verify()
        elif phase == 'verify_open':
            w['handle'] = self._read(s+128, 1)[0]
            if w['handle'] >= 20:
                self._fail('Native file reader returned an invalid handle')
            self._next_read()
        elif phase == 'read':
            count = self._word(s+136)
            expected = w['request']['payload'][w['verified']:w['verified']+CHUNK]
            if count != len(expected) or count > CHUNK or (count and self._read(s+256, count) != expected):
                w['error'] = 'Phone readback differs from the sent file'
                self._call('error_close', CLOSE, (w['handle'],))
                return
            w['verified'] += count
            if count == 0:
                w['verification_complete'] = True
                self._call('verify_close', CLOSE, (w['handle'],))
            else:
                self._next_read()
        elif phase == 'verify_close':
            w['handle'] = None
            self._begin_flush('finish')
        elif phase == 'error_close':
            w['handle'] = None
            self._begin_flush('error_finish')
        elif phase == 'java_install':
            channel = w['java_channel']
            if result != (channel | (channel << 16)) or m.cpu.reg(1) != JAVA_MESSAGE:
                self._fail('Native Java request producer returned an unexpected message envelope; reboot required')
            w['java_install_requested'] = True
            w['java_request_return'] = (result, m.cpu.reg(1))
            # Queued is not installed. The native worker, confirmation UI,
            # registry, catalogue and VM execute after the GUI resumes.
            self._finish()

    def after_run(self, result):
        m = self.machine
        self._poll_java()
        if result is not self._begin_token and (self.requested is not None or self.active is not None):
            self._sample_storage()
        if (self.active is not None and self.active['flush_started'] is not None
                and m.quanta-self.active['flush_started'] >= self.MAX_FLUSH):
            self._fail('Native filesystem drain exceeded its total bounded work allowance; reboot required')
        if result is self._begin_token:
            if self._handoff != 'begin' or m.pending is not None or self.requested is None:
                self._fail('File-transfer start handoff changed')
            self._handoff = None
            # The last scheduled slice can publish new work. Recheck before
            # borrowing a task, including after a timer-assisted wake.
            self._sample_storage(force=True)
            if not self.requested['verify_only'] and self._queue_length != 0:
                return 'budget_exhausted'
            self._code()
            owner = self._owner()
            if owner is None:
                return 'budget_exhausted'
            if owner['gui'] is not None:
                self._wake_code()
            saved = m.cpu.save()
            self.active = dict(owner=owner, saved=saved, architecture=architecture(m.cpu, saved),
                               scratch_before=self._read(owner['scratch'], owner['scratch_size']),
                               request=self.requested,
                               started=m.quanta, irqs=m.irq_entries, offset=0, verified=0, handle=None,
                               storage_start=getattr(m.flash, 'completed_operations', 0),
                               flush_started=None, flush_history=[])
            _borrowed[m] = True
            self.guard_hook = m.uc.hook_add(UC_HOOK_CODE, self._guard)
            s = owner['scratch']
            packet = owner['timer_packet']
            if owner['gui'] is not None:
                self._call('gui_wake', GUI_TIMER, GUI_TIMER_ARGS[:4], GUI_TIMER_ARGS[4:])
            elif self.requested['verify_only']:
                self._begin_flush('verify_open')
            else:
                self._queue_admitted = True
                self._put(64, self.requested['stem'].encode('utf-8')+b'\0')
                self._put(128, b'\xFF')
                self._put(132, 0xFFFFFFFF)
                self._call('create', CREATE, (s+64, self.requested['category'], 0, self.requested['media']),
                           (0, s+128, s+132))
            if packet is not None and packet['timer_id'] == self.requested['wake_timer_id']:
                m.trace('host', 'file_transfer_gui_wake_received', timer_id=packet['timer_id'],
                        path=self.requested['path'])
            return 'budget_exhausted'
        if result is self._return_token:
            if self._handoff != 'return' or m.pending is not None or self.active is None:
                self._fail('File-transfer return handoff changed')
            self._handoff = None
            self._returned()
            return 'budget_exhausted'
        if self.active is not None:
            self._check_call_budget(self.active)
        if self.requested is not None and self.active is None:
            self._expire_queued()
        return result

    def _call_progress(self, work):
        progress = max(work['call_started'], self._queue_progress)
        if work['phase'] == 'create':
            return max(progress, work['create_progress'])
        if (work['phase'] in STORAGE_PROGRESS_PHASES
                and (self._queue_length or self._reclaim in RECLAIM_ACTIVE)):
            return max(progress, self._nor_progress)
        return progress

    def _check_call_budget(self, work):
        quanta = self.machine.quanta
        phase, started = work['phase'], work['call_started']
        if phase == 'create':
            self._observe_creator(work)
            if quanta - started >= self.MAX_CREATE:
                self._fail('Opening the file exceeded the total storage wait allowance; reboot required')
        progress = self._call_progress(work)
        if quanta - progress >= self.MAX_CALL:
            self._sample_storage(force=True)
            progress = self._call_progress(work)
        if quanta - progress >= self.MAX_CALL or quanta - started >= 8 * self.MAX_CALL:
            queue = self._queue_length if self._queue_length is not None else 'unknown'
            self._fail(f'Native file operation exceeded its bounded work allowance '
                       f'({phase}, queue {queue}); reboot required')

    def _expire_queued(self):
        requested = self.requested
        quanta = self.machine.quanta
        if quanta - self._queue_progress >= self.MAX_WAIT:
            self._sample_storage(force=True)
        if quanta - self._queue_progress < self.MAX_WAIT and quanta - requested['queued'] < 8 * self.MAX_WAIT:
            return
        if self._java_workflow is not None:
            row = dict(self._java_workflow['receipt'], status='FAIL',
                       error='The app was accepted, but final storage verification could not start. '
                             + UPLOAD_GUIDANCE,
                       native_installer=self._java_workflow['event'], installed=False,
                       persistence_confirmed=False, java_install_requested=True)
            self._java_workflow = None
        else:
            reason = ('The storage queue did not reach zero.' if not requested['verify_only']
                      and self._queue_length != 0 else 'The phone file service did not become ready.')
            row = dict(status='FAIL', error=reason + ' ' + UPLOAD_GUIDANCE,
                       path=requested['path'], size=len(requested['payload']),
                       accepted=0, verified=0, durable=False, rejected=False)
        self.last_result = row
        self.requested = None

    def close(self):
        if self._java_observer is not None:
            self._java_observer.close()
            self._java_observer = None
        if self._java_workflow is not None:
            self._java_workflow['observer'].close()
            self._java_workflow = None
        if self.active is not None:
            _unfinished[self.machine] = 'Native file operation interrupted before restoration'
            if self.machine.halted is None:
                self.machine.halted = 'File transfer interrupted; reboot required'
        for hook in (self.hook, self.guard_hook):
            if hook is not None:
                self.machine.uc.hook_del(hook)
        self.hook = self.guard_hook = None
        self.requested = None
        owner = _owners.get(self.machine)
        if owner is not None and owner() is self:
            del _owners[self.machine]
