"""Read-only comparison of coherent live OT208 machines, not state import.

No save/before_save, device snapshots, callback execution or guest stepping.
The graph follows the model adapter's exact serialization coverage. Node paths
and host reference numbers are replaced by canonical identities; guest order,
container kinds, shared references and deque capacities remain significant.
"""
from hashlib import sha256
import json


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _digest(value):
    return sha256(_json(value)).hexdigest()


def _bindings(machine):
    runtime, bsi = machine.dsp_runtime_request, machine.bsi
    mode = None if runtime is None else runtime._mode_binding_at_request
    timing = None if bsi is None else bsi._post_timed_timing_binding
    return dict(runtime_mode=mode is not None, bsi_timing=timing is not None,
        bfe_memory_guard=machine._bfe_setup_memory_hooks is not None,
        mode_binding_valid=(mode is None or mode is runtime._mode_callbacks),
        bsi_binding_valid=(timing is None or timing is bsi.tdma_timing_snapshot))


def canonical_graph(graph, blobs, *, root_overrides=None):
    """Relabel graph references after canonical object-attribute traversal.

    Dict/list/tuple order is guest state. Sets have semantic ordering; an
    ambiguous identity-bearing set fails explicitly rather than guessing an
    alias relation. Current OT208 sets contain scalar/tuple uncertainty data.
    """
    nodes, assigned, output = graph['nodes'], {}, []
    root_id = graph['root']['ref']
    overrides = root_overrides or {}

    def blob(value):
        data = blobs[value['blob']]
        return dict(binary_sha256=sha256(data).hexdigest(), bytes=len(data), mutable=value['mutable'])

    def sorted_set(items, active):
        pairs = [(_json(preview(item, active)), item) for item in items]
        pairs.sort(key=lambda pair: pair[0])
        if any(pairs[i - 1][0] == pairs[i][0] for i in range(1, len(pairs))):
            raise ValueError('Ambiguous structurally equal identity-bearing set members')
        return [item for _, item in pairs]

    def preview(value, active=frozenset()):
        if not isinstance(value, dict): return value
        if 'blob' in value: return blob(value)
        if 'ref' not in value: return value  # Typed context/enum records.
        index = value['ref']
        node = nodes[index]
        if index in active:
            return dict(cycle_kind=node['kind'], cls=node.get('cls'))
        active = active | {index}
        if node['kind'] == 'object':
            return dict(kind='object', cls=node['cls'], attrs=[
                [key, dict(inspection_value=overrides[key]) if index == root_id and key in overrides
                 else preview(node['attrs'][key], active)]
                for key in sorted(set(node['attrs']) | (set(overrides) if index == root_id else set()))])
        if node['kind'] in ('dict', 'counter', 'defaultdict', 'mappingproxy'):
            return dict(kind=node['kind'], factory=node.get('factory'),
                items=[[preview(k, active), preview(v, active)] for k, v in node['items']])
        items = node['items']
        if node['kind'] in ('set', 'frozenset'): items = sorted_set(items, active)
        return dict(kind=node['kind'], maxlen=node.get('maxlen'), items=[preview(v, active) for v in items])

    def encode(value):
        if not isinstance(value, dict): return value
        if 'blob' in value: return blob(value)
        if 'ref' not in value: return value
        old = value['ref']
        if old in assigned: return dict(ref=assigned[old])
        index = assigned[old] = len(output)
        output.append(None)
        node = nodes[old]
        kind = node['kind']
        result = dict(kind=kind)
        if kind == 'object':
            result['cls'] = node['cls']
            result['attrs'] = [[key, dict(inspection_value=overrides[key]) if old == root_id and key in overrides
                else encode(node['attrs'][key])]
                for key in sorted(set(node['attrs']) | (set(overrides) if old == root_id else set()))]
        elif kind in ('dict', 'counter', 'defaultdict', 'mappingproxy'):
            if kind == 'defaultdict': result['factory'] = node['factory']
            result['items'] = [[encode(k), encode(v)] for k, v in node['items']]
        else:
            if kind == 'deque': result['maxlen'] = node['maxlen']
            items = node['items']
            if kind in ('set', 'frozenset'): items = sorted_set(items, frozenset({old}))
            result['items'] = [encode(item) for item in items]
        output[index] = result
        return dict(ref=index)

    root = encode(graph['root'])
    return dict(root=root, nodes=output)


def fingerprint(machine):
    """Inspect all serialized guest state and live architectural time, purely.

    _state_native_meter and _state_bindings are save-time caches, potentially
    stale during a continuation. Their graph positions are normalized to live
    scalar/binding observations without assigning anything to the machine.
    Every other serialized guest field and identity is retained unchanged.
    """
    from phoneemu.savestates import StateGraph, adapter_for, export_context, CPU_FIELDS
    adapter = adapter_for(machine)
    meter = (machine.instruction_meter.meter_snapshot()
             if machine.instruction_meter is not None else None)
    bindings = _bindings(machine)
    graph = StateGraph(adapter)
    raw = graph.capture(machine)
    canonical = canonical_graph(raw, graph.blobs, root_overrides={
        '_state_native_meter': meter, '_state_bindings': bindings})
    regions = []
    for region in sorted(machine.memory.descriptors, key=lambda region: region.base):
        data = machine.diagnostic_memory_read(region.base, region.size)
        regions.append(dict(descriptor=region.snapshot(), bytes=len(data), sha256=sha256(data).hexdigest()))
    nor = getattr(machine, 'flash_bus', None)
    return dict(schema='ot208-live-state-comparison-v1',
        model=machine.model_id, firmware_sha256=machine.firmware.sha256,
        configuration=adapter.configuration(machine),
        cpu=export_context(machine.cpu.save(), machine.cpu),
        cpu_adapter={key: getattr(machine.cpu, key) for key in CPU_FIELDS},
        instruction_clock=machine.instruction_clock(), device_clock=machine.device_clock(),
        native_meter=meter, live_binding_relations=bindings,
        ordinary_memory=regions,
        nor_array=None if nor is None else dict(bytes=len(nor.baseline), sha256=sha256(nor.baseline).hexdigest()),
        graph_sha256=_digest(canonical), graph=canonical,
        normalization='canonical object attrs/ref IDs; node paths omitted; ordered guest containers retained; '
            'sets sorted; blobs hashed; only save-time meter/binding caches replaced by live inspection values')


def _differences(a, b, path='$', limit=24):
    if type(a) is not type(b): return [dict(path=path, reason='type', a=type(a).__name__, b=type(b).__name__)]
    if isinstance(a, dict):
        result = []
        for key in sorted(a.keys() | b.keys()):
            if key not in a or key not in b:
                result.append(dict(path=path + '.' + key, reason='missing', in_a=key in a, in_b=key in b))
            else: result.extend(_differences(a[key], b[key], path + '.' + key, limit - len(result)))
            if len(result) >= limit: break
        return result
    if isinstance(a, list):
        result = []
        if len(a) != len(b): result.append(dict(path=path, reason='length', a=len(a), b=len(b)))
        for index, (left, right) in enumerate(zip(a, b)):
            result.extend(_differences(left, right, f'{path}[{index}]', limit - len(result)))
            if len(result) >= limit: break
        return result
    return [] if a == b else [dict(path=path, reason='value', a=a, b=b)]


def compare(a, b):
    """Accept fingerprints or machines; return bounded, useful differences."""
    a = a if isinstance(a, dict) and a.get('schema') == 'ot208-live-state-comparison-v1' else fingerprint(a)
    b = b if isinstance(b, dict) and b.get('schema') == 'ot208-live-state-comparison-v1' else fingerprint(b)
    differences = _differences(a, b)
    return dict(equal=not differences, fingerprint_a_sha256=_digest(a), fingerprint_b_sha256=_digest(b),
        graph_nodes_a=len(a['graph']['nodes']), graph_nodes_b=len(b['graph']['nodes']), differences=differences)
