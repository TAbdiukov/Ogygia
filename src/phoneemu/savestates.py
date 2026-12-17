"""Versioned, non-executable whole-phone state archives and five host slots.

Only classes explicitly registered by a machine adapter can appear in the data
graph. Host handles, code hooks and callbacks are rebuilt by a fresh machine;
they are never deserialized. A failed load cannot mutate the running phone.
"""
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from enum import Enum
from hashlib import sha256
import importlib
import json
import math
import os
from pathlib import Path
import tempfile
import uuid
import zipfile
from types import MappingProxyType

import unicorn
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR, UC_ARM_REG_PC, UC_ARM_REG_CP_REG
from unicorn.unicorn_py3.unicorn import UcContext
from .cpu import REGS
from .errors import MissingSaveStateError, SaveStateIdentityError
from .timing import HostTickClock

FORMAT = 'phoneemu-savestate'
VERSION = 1
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_NODES = 100000
HARD_MAX_GRAPH_NODES = 500000
MODES = (0x10, 0x11, 0x12, 0x13, 0x17, 0x1b, 0x1f)
# Supported backend system state. Both configured cores lack VFP. These CP15
# words are accessible through Unicorn's typed coprocessor API; arbitrary raw
# context bytes/pointers and unimplemented CP registers are never loaded.
CP15 = {name: (15, 0, 0, crn, 0, 0, opc2) for name, crn, opc2 in (
    ('sctlr', 1, 0), ('ttbr0', 2, 0), ('ttbr1', 2, 1), ('ttbcr', 2, 2),
    ('dacr', 3, 0), ('dfsr', 5, 0), ('ifsr', 5, 1), ('dfar', 6, 0),
    ('contextidr', 13, 1))}
COMMON_CLASSES = (
    'phoneemu.display.PixelFormat', 'phoneemu.display.ScreenDescriptor',
    'phoneemu.display.Frame', 'phoneemu.sim_card.SimCard',
    'phoneemu.timing.HostTickClock',
    'phoneemu.audio.smaf_score.SmafNote', 'phoneemu.audio.smaf_score.SmafLevel',
    'phoneemu.audio.smaf_score.SmafTrack', 'phoneemu.audio.smaf_score.SmafScore',
)
# These are infrastructure, not guest data. Device adapters add model fields.
HOST_FIELDS = frozenset(('uc', 'cpu', 'trace', 'firmware', 'memory', 'profile',
    'stop_at', 'recent_blocks', 'host_clock', 'output', 'output_dir',
    'path', 'wav_path', 'transcript_path', 'hook', 'hooks', '_hook', '_hooks',
    'loop_hook', '_gui_hook', 'return_hooks', 'flash_restore_hook',
    '_gui_code_hooks',
    '_restore_gate', '_stream_digest', '_mixer', '_owns_mixer', '_writer',
    'driver', 'backend', 'adapter_factory', 'handlers',
    '_stdin', '_stdin_thread', '_stdin_target', '_io_lock', '_stdin_generation',
    'image', 'frames', '_captured_screens', '_route_cache'))
CPU_FIELDS = ('unaligned_loads', 'unaligned_halfword_loads', 'thumb_bx_pc_branches',
    'last_compatibility_event', 'last_stop_reason', 'last_exception')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('utf8')


class RestoredHostClock(HostTickClock):
    """Retain fractional/pending ticks, reanchor at the first resumed quantum."""
    def __init__(self, data, *, clock_ns=None):
        if (type(data.get('armed')) is not bool or any(type(data.get(field)) is not int
                or data[field] < 0 for field in ('elapsed_ns', 'emitted_ticks', 'clock_anomalies'))):
            raise ValueError('Invalid saved host-clock phase')
        super().__init__(data['tick_hz'], clock_ns=clock_ns)
        self.emitted_ticks = data['emitted_ticks']
        self.clock_anomalies = data['clock_anomalies']
        self._restore_elapsed = data['elapsed_ns'] if data['armed'] else None

    @property
    def armed(self):
        return self._restore_elapsed is not None or super().armed

    @property
    def elapsed_ns(self):
        return self._restore_elapsed if self._restore_elapsed is not None else super().elapsed_ns

    def advance(self, ready=False):
        if ready and self._restore_elapsed is not None:
            now = self.clock_ns()
            self.anchor_ns = now - self._restore_elapsed
            self.high_water_ns = now
            self._restore_elapsed = None
        return super().advance(ready)


def export_context(context, cpu=None):
    """Read all ARM mode banks from a private context, without touching live CPU."""
    cpsr = context.reg_read(UC_ARM_REG_CPSR)
    shared = [context.reg_read(reg) for reg in REGS[:8]]
    pc = context.reg_read(UC_ARM_REG_PC)
    banks = {}
    for mode in MODES:
        context.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x1f) | mode)
        banks[str(mode)] = dict(registers=[context.reg_read(reg) for reg in REGS[8:15]],
                               spsr=context.reg_read(UC_ARM_REG_SPSR))
    context.reg_write(UC_ARM_REG_CPSR, cpsr)
    result = dict(cpsr=cpsr, pc=pc, shared=shared, banks=banks)
    if cpu is not None:
        previous = cpu.save()
        try:
            cpu.restore(context)
            result['cp15'] = {name: cpu.uc.reg_read(UC_ARM_REG_CP_REG, register)
                              for name, register in CP15.items()}
        finally:
            cpu.restore(previous)
    return result


def validate_context(data):
    if not isinstance(data, dict) or set(data) not in (
            {'cpsr', 'pc', 'shared', 'banks'}, {'cpsr', 'pc', 'shared', 'banks', 'cp15'}):
        raise ValueError('Invalid ARM context')
    if set(data['banks']) != {str(mode) for mode in MODES}:
        raise ValueError('Invalid ARM bank set')
    numbers = [data['cpsr'], data['pc'], *data['shared']]
    if 'cp15' in data:
        if set(data['cp15']) != set(CP15): raise ValueError('Invalid backend CP15 register set')
        numbers.extend(data['cp15'].values())
    if len(data['shared']) != 8:
        raise ValueError('Invalid ARM shared registers')
    for bank in data['banks'].values():
        if set(bank) != {'registers', 'spsr'} or len(bank['registers']) != 7:
            raise ValueError('Invalid ARM bank registers')
        numbers.extend([bank['spsr'], *bank['registers']])
    if any(type(value) is not int or not 0 <= value <= 0xffffffff for value in numbers):
        raise ValueError('ARM registers must be unsigned words')
    if data['cpsr'] & 0x1f not in MODES or data['cpsr'] & (1 << 24):
        raise ValueError('Unsupported saved CPU mode')
    if data['pc'] % (2 if data['cpsr'] & 32 else 4):
        raise ValueError('Saved PC does not match ARM/Thumb state')


def import_context(cpu, data):
    validate_context(data)
    if bool(data['cpsr'] & 0x200) != (cpu.model.endianness == 'big'):
        raise ValueError('Saved CPU endianness differs from the backend')
    # Unicorn's context PC write can invoke a live translation-cache operation
    # on some releases. Build through the stopped CPU's public register API,
    # then capture and immediately restore its previous complete context.
    previous = cpu.save()
    try:
        for name, value in data.get('cp15', {}).items():
            cpu.uc.reg_write(UC_ARM_REG_CP_REG, (*CP15[name], value))
        for mode in MODES:
            cpu.uc.reg_write(UC_ARM_REG_CPSR, (data['cpsr'] & ~0x1f) | mode)
            for register, value in zip(REGS[8:15], data['banks'][str(mode)]['registers']):
                cpu.uc.reg_write(register, value)
            if mode not in (0x10, 0x1f):
                cpu.uc.reg_write(UC_ARM_REG_SPSR, data['banks'][str(mode)]['spsr'])
        for register, value in zip(REGS[:8], data['shared']):
            cpu.uc.reg_write(register, value)
        cpu.uc.reg_write(UC_ARM_REG_PC, data['pc'])
        cpu.uc.reg_write(UC_ARM_REG_CPSR, data['cpsr'])
        return cpu.save()
    finally:
        cpu.restore(previous)


def _graph_node_limit(adapter):
    """Only the trusted device adapter can select a larger bounded graph."""
    limit = getattr(adapter, 'MAX_GRAPH_NODES', MAX_NODES)
    if type(limit) is not int or not 1 <= limit <= HARD_MAX_GRAPH_NODES:
        raise ValueError('Invalid adapter state graph node limit')
    return limit


class StateGraph:
    """Explicitly registered model objects, identity-preserving data containers."""
    def __init__(self, adapter):
        self.adapter = adapter
        self.max_nodes = _graph_node_limit(adapter)
        self.classes = {}
        for name in (*COMMON_CLASSES, *adapter.CLASSES):
            module, attribute = name.rsplit('.', 1)
            self.classes[name] = getattr(importlib.import_module(module), attribute)
        self.names = {value: key for key, value in self.classes.items()}
        self.nodes, self.blobs, self.seen = [], {}, {}
        self.cpu = None

    def omitted(self, owner, field, value):
        if field in getattr(self.adapter, 'INCLUDED', {}).get(type(owner).__name__, ()):
            return False
        return (field in HOST_FIELDS or field in self.adapter.EXCLUDED.get(type(owner).__name__, ())
                or (field == 'config' and type(owner).__name__ != 'InterruptController')
                or (field in ('channels', '_channel_transitions', '_fading_channels', '_pcm_streams',
                              '_pcm_output', '_pcm_output_checked',
                              '_sample_transitions', '_sample_transitions_checked',
                              '_oscillators', '_oscillators_checked')
                    and type(owner).__name__ in ('W5200Audio', 'HostAudio'))
                # Registered callable devices own guest state too. Plain host
                # functions/methods remain fresh constructor resources.
                or (callable(value) and type(value) not in self.names))

    def encode(self, value, path=()):
        if value is None or type(value) in (bool, int, str):
            return value
        if isinstance(value, Enum):
            return {'enum': self.names[type(value)], 'value': value.value}
        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError('Non-finite state data')
            return value
        if isinstance(value, (bytes, bytearray)):
            name = f'blobs/{len(self.blobs):06d}.bin'
            self.blobs[name] = bytes(value)
            return {'blob': name, 'mutable': isinstance(value, bytearray)}
        if isinstance(value, UcContext):
            return {'context': export_context(value, self.cpu)}
        known = self.seen.get(id(value))
        if known is not None:
            return {'ref': known}
        index = len(self.nodes)
        if index >= self.max_nodes:
            raise ValueError('State graph exceeds supported size')
        self.seen[id(value)] = index
        node = {'path': list(path)}
        self.nodes.append(node)
        if isinstance(value, (dict, MappingProxyType)):
            node['kind'] = ('counter' if isinstance(value, Counter) else
                            'defaultdict' if isinstance(value, defaultdict) else
                            'mappingproxy' if isinstance(value, MappingProxyType) else 'dict')
            if isinstance(value, defaultdict):
                factory = value.default_factory
                if factory not in (int, list, set, dict, None):
                    raise ValueError('Unregistered state default factory')
                node['factory'] = None if factory is None else factory.__name__
            node['items'] = [[self.encode(key), self.encode(item, (*path, ['key', self.encode(key)]))]
                             for key, item in value.items()]
        elif isinstance(value, (list, tuple, set, frozenset, deque)):
            node['kind'] = type(value).__name__
            if isinstance(value, deque):
                node['maxlen'] = value.maxlen
            node['items'] = [self.encode(item, (*path, ['index', n])) for n, item in enumerate(value)]
        elif type(value) in self.names:
            node.update(kind='object', cls=self.names[type(value)], attrs={})
            for field, item in vars(value).items():
                if not self.omitted(value, field, item):
                    node['attrs'][field] = self.encode(item, (*path, ['attr', field]))
        else:
            raise ValueError(f'Unregistered state object {type(value).__module__}.{type(value).__name__} at {path}')
        return {'ref': index}

    def capture(self, machine):
        self.cpu = machine.cpu
        root = self.encode(machine)
        return dict(root=root, nodes=self.nodes)

    def restore(self, machine, graph, blobs):
        nodes = graph['nodes']
        if not isinstance(nodes, list) or len(nodes) > self.max_nodes:
            raise ValueError('Invalid state graph size')
        objects = [None] * len(nodes)
        claimed_objects = set()

        def at_path(path):
            current = machine
            for kind, key in path:
                if kind == 'attr': current = getattr(current, key)
                elif kind == 'index': current = current[key]
                elif kind == 'key': current = current[decode(key)]
                else: raise ValueError('Invalid object path')
            return current

        def decode(value):
            if not isinstance(value, dict): return value
            if 'ref' in value: return build(value['ref'])
            if 'blob' in value:
                return bytearray(blobs[value['blob']]) if value['mutable'] else blobs[value['blob']]
            if 'context' in value: return import_context(machine.cpu, value['context'])
            if 'enum' in value:
                cls = self.classes[value['enum']]
                if not issubclass(cls, Enum): raise ValueError('Invalid enum class')
                return cls(value['value'])
            raise ValueError('Invalid state value')

        def build(index):
            if objects[index] is not None: return objects[index]
            node = nodes[index]
            kind = node['kind']
            if kind == 'object':
                cls = self.classes[node['cls']]
                try: obj = at_path(node['path'])
                except (KeyError, AttributeError, TypeError, IndexError): obj = None
                # Constructor aliases can split during guest execution (for
                # example, a display's active LCD and former RAM descriptor).
                # Distinct saved nodes must not collapse back onto one fresh
                # object. Same-node aliases still use objects[index] above;
                # only the adapter's registered data records may be allocated.
                if type(obj) is not cls or id(obj) in claimed_objects:
                    obj = self.adapter.new_object(cls, machine)
                objects[index] = obj
                claimed_objects.add(id(obj))
                for field, value in node['attrs'].items():
                    allowed = set(vars(obj)) | set(getattr(cls, '__dataclass_fields__', {}))
                    if field not in allowed or self.omitted(obj, field, vars(obj).get(field)):
                        raise ValueError('Archive attempts to restore a host resource')
                    obj.__dict__[field] = decode(value)
            elif kind in ('dict', 'counter', 'defaultdict', 'mappingproxy'):
                obj = Counter() if kind == 'counter' else defaultdict(
                    {'int': int, 'list': list, 'set': set, 'dict': dict, None: None}[node['factory']]
                    ) if kind == 'defaultdict' else {}
                objects[index] = obj
                # Counter.update would count the serialized pairs as keys.
                dict.update(obj, ((decode(key), decode(value)) for key, value in node['items']))
                if kind == 'mappingproxy':
                    obj = MappingProxyType(obj)
                    objects[index] = obj
            elif kind in ('list', 'deque', 'set'):
                obj = deque(maxlen=node['maxlen']) if kind == 'deque' else set() if kind == 'set' else []
                objects[index] = obj
                items = [decode(item) for item in node['items']]
                obj.update(items) if kind == 'set' else obj.extend(items)
            elif kind in ('tuple', 'frozenset'):
                obj = tuple(decode(item) for item in node['items'])
                if kind == 'frozenset': obj = frozenset(obj)
                objects[index] = obj
            else: raise ValueError('Invalid state node kind')
            return objects[index]

        result = decode(graph['root'])
        if result is not machine:
            raise ValueError('Invalid state graph root')
        return machine


def adapter_for(machine):
    from .device_definition import load_device_entrypoint
    model = getattr(machine, 'model_id', None)
    if model is None:
        raise ValueError('This machine has no complete save-state adapter')
    return load_device_entrypoint(model, 'state_adapter')()


def _identity(machine, adapter):
    configuration = adapter.configuration(machine)
    return dict(machine=adapter.MODEL, firmware_sha256=machine.firmware.sha256,
                backend='unicorn', backend_version=unicorn.__version__,
                cpu=machine.cpu.model.backend_model,
                configuration_sha256=sha256(_json(configuration)).hexdigest(),
                adapter_version=adapter.VERSION)


def _matches_identity(machine, adapter, saved):
    expected = _identity(machine, adapter)
    if saved == expected:
        return True
    variants = getattr(adapter, 'configuration_variants', None)
    if variants is not None:
        for configuration in variants(machine):
            compatible = dict(expected, configuration_sha256=sha256(_json(configuration)).hexdigest())
            if saved == compatible:
                return True
    return False


def save_state(machine, path, *, slot=1, protected_inputs=()):
    if type(slot) is not int or not 1 <= slot <= 5:
        raise ValueError('Save-state slot must be 1..5')
    path = Path(path)
    _protected_path(machine, path, protected_inputs)
    clock = getattr(machine, 'host_clock', None)
    sampled_clock = None if clock is None else clock.snapshot()
    try:
        return _capture_state(machine, path, slot, protected_inputs)
    finally:
        # Saving pauses guest execution. Preserve its sampled fractional phase
        # and tick debt while excluding graph/copy/compression work from elapsed
        # realtime delivery, including an unsuccessful archive write.
        if clock is not None and getattr(machine, 'host_clock', None) is clock:
            machine.host_clock = RestoredHostClock(sampled_clock, clock_ns=clock.clock_ns)


def _capture_state(machine, path, slot, protected_inputs):
    adapter = adapter_for(machine)
    adapter.before_save(machine)
    graph = StateGraph(adapter)
    state = graph.capture(machine)
    context = export_context(machine.cpu.save(), machine.cpu)
    regions = []
    read_archive = getattr(adapter, 'read_memory_for_archive', None)
    for region in machine.memory.descriptors:
        name = f'memory/{region.base:08x}.bin'
        data = (machine.read(region.base, region.size) if read_archive is None else
                read_archive(machine, region.base, region.size))
        if not isinstance(data, (bytes, bytearray)) or len(data) != region.size:
            raise ValueError('Invalid model archive memory extent')
        graph.blobs[name] = bytes(data)
        regions.append(dict(region.snapshot(), blob=name))
    manifest = dict(format=FORMAT, version=VERSION, identity=_identity(machine, adapter),
                    created_utc=datetime.now(timezone.utc).isoformat(), slot=slot,
                    cpu=context, cpu_adapter={name: getattr(machine.cpu, name) for name in CPU_FIELDS},
                    graph=state, memory=regions,
                    host_clock=(machine.host_clock.snapshot() if getattr(machine, 'host_clock', None) else None),
                    blobs={name: dict(bytes=len(data), sha256=sha256(data).hexdigest())
                           for name, data in graph.blobs.items()})
    path.parent.mkdir(parents=True, exist_ok=True)
    _protected_path(machine, path, protected_inputs)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name+'.', suffix='.tmp', delete=False) as handle:
            temporary = Path(handle.name)
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            archive.writestr('manifest.json', _json(manifest))
            for name, data in graph.blobs.items(): archive.writestr(name, data)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists(): temporary.unlink()
    return manifest


def _protected_path(machine, path, protected_inputs=()):
    if path.is_symlink(): raise ValueError('Save-state target must not be a symbolic link')
    for protected in (machine.firmware.path, getattr(machine.flash, 'path', None), *protected_inputs):
        if protected is None: continue
        protected = Path(protected)
        if path.resolve() == protected.resolve() or (path.exists() and protected.exists() and path.samefile(protected)):
            raise ValueError('Save-state target aliases a protected firmware, NVRAM or configuration input')


def _read_archive(machine, path, adapter):
    graph_limit = _graph_node_limit(adapter)
    with zipfile.ZipFile(path, 'r') as archive:
        entries = archive.infolist()
        if (len(entries) > MAX_NODES or len({item.filename for item in entries}) != len(entries)
                or sum(item.file_size for item in entries) > MAX_ARCHIVE_BYTES):
            raise ValueError('Save-state archive exceeds safe bounds or contains duplicate names')
        if any(item.flag_bits & 1 for item in entries):
            raise ValueError('Encrypted save states are unsupported')
        def reject_constant(value): raise ValueError(f'Non-finite saved numeric value: {value}')
        manifest = json.loads(archive.read('manifest.json'), parse_constant=reject_constant)
        if manifest.get('format') != FORMAT or manifest.get('version') != VERSION:
            raise ValueError('Unsupported save-state format/version')
        if not _matches_identity(machine, adapter, manifest.get('identity')):
            raise SaveStateIdentityError(
                'Save state belongs to a different device, firmware, CPU/backend version or configuration')
        validate_context(manifest['cpu'])
        graph = manifest['graph']
        if not isinstance(graph['nodes'], list) or len(graph['nodes']) > graph_limit:
            raise ValueError('Invalid state graph size')
        registry = StateGraph(adapter)
        for node in graph['nodes']:
            if node.get('kind') == 'object' and node.get('cls') not in registry.classes:
                raise ValueError('Save state names an unregistered object class')
        expected = {'manifest.json', *manifest['blobs']}
        if {item.filename for item in entries} != expected:
            raise ValueError('Unexpected save-state archive members')
        blobs = {}
        for name, metadata in manifest['blobs'].items():
            if not name.startswith(('blobs/', 'memory/')) or '..' in name or '\\' in name:
                raise ValueError('Invalid state blob name')
            data = archive.read(name)
            if len(data) != metadata['bytes'] or sha256(data).hexdigest() != metadata['sha256']:
                raise ValueError('Corrupt save-state memory/blob')
            blobs[name] = data
        return manifest, blobs


def load_state(machine, path):
    """Construct and validate a replacement; callers commit only on success."""
    adapter = adapter_for(machine)
    try:
        manifest, blobs = _read_archive(machine, path, adapter)
    except FileNotFoundError as error:
        raise MissingSaveStateError(error.errno, error.strerror, error.filename) from error
    except (zipfile.BadZipFile, KeyError, TypeError, IndexError, UnicodeDecodeError,
            json.JSONDecodeError, RecursionError) as error:
        raise ValueError(f'Invalid save-state archive: {error}') from error
    replacement = adapter.construct(machine)
    try:
        validate_archive = getattr(adapter, 'validate_archive', None)
        if validate_archive is not None:
            validate_archive(replacement, manifest, blobs)
        adapter.prepare_memory(replacement, manifest)
        declared = {region.base: region.snapshot() for region in replacement.memory.descriptors}
        saved = {region['base']: {key: value for key, value in region.items() if key != 'blob'}
                 for region in manifest['memory']}
        if declared != saved:
            raise ValueError('Saved memory mappings do not match this machine')
        for region in manifest['memory']:
            data = blobs[region['blob']]
            if len(data) != region['size']: raise ValueError('Invalid saved memory extent')
            replacement.memory.write_code(region['base'], data)
        StateGraph(adapter).restore(replacement, manifest['graph'], blobs)
        replacement.cpu.restore(import_context(replacement.cpu, manifest['cpu']))
        if set(manifest['cpu_adapter']) != set(CPU_FIELDS): raise ValueError('Invalid CPU adapter state')
        for field, value in manifest['cpu_adapter'].items(): setattr(replacement.cpu, field, value)
        adapter.after_load(replacement)
        if manifest.get('host_clock') is not None:
            replacement.host_clock = RestoredHostClock(manifest['host_clock'])
        return replacement
    except Exception as error:
        try: adapter.dispose(replacement)
        except Exception: pass
        if isinstance(error, (ValueError, OSError)): raise
        raise ValueError(f'Invalid saved guest state: {error}') from error


class SlotStore:
    def __init__(self, machine, directory='savestates', slot=1, *, protected_inputs=()):
        self.machine, self.directory = machine, Path(directory)
        self.select_slot(slot)
        self.protected_inputs = tuple(Path(path) for path in protected_inputs if path is not None)

    @property
    def path(self):
        adapter = adapter_for(self.machine)
        return self.directory / adapter.MODEL / self.machine.firmware.sha256 / f'slot{self.slot}.ppst'

    def occupied_slots(self):
        """List this firmware's slots with an archive on disk."""
        directory = self.path.parent
        return frozenset(slot for slot in range(1, 6)
                         if os.path.isfile(directory / f'slot{slot}.ppst'))

    def save(self): return save_state(self.machine, self.path, slot=self.slot,
                                    protected_inputs=self.protected_inputs)
    def load(self):
        replacement = load_state(self.machine, self.path)
        self.machine = replacement
        return replacement
    def cycle_slot(self):
        return self.select_slot(self.slot % 5 + 1)

    def select_slot(self, slot):
        if type(slot) is not int or not 1 <= slot <= 5:
            raise ValueError('Save-state slot must be 1..5')
        self.slot = slot
        return self.slot
