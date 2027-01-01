"""Host audit and staged L3 upload campaign for the installed OT-756 archive."""

import argparse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
from struct import unpack
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ot756_campaign import u3_campaign as u3
from ot756.view_names import format_view, view_name

ROOT = u3.ROOT
FIXTURES = ROOT / 'fixtures/openwave-forms'
INPUTS = ROOT / 'fixtures/ot756-states/u4'
LOCAL = ROOT / 'fixtures/ot756-wap-upload-jar-308970-bytes-u4'
OUTPUT = ROOT / 'out/u4'
STATE_MANIFESTS = {
    'slot2.ppst': INPUTS / 'u4-inputs.manifest.json',
    'slot3.ppst': INPUTS / 'u4-slot3-inputs.manifest.json',
    'slot2_193260.ppst': INPUTS / 'u4-slot2-193260-inputs.manifest.json',
}
DEFAULT_STATE = 'slot3.ppst'
BATCH = ROOT / 'scripts/ot756_campaign/run_u4_l3.bat'
ACTIONS = ('audit', 'preflight', 'prepare', 'small', 'full', 'all', 'resume', 'status', 'summarize')
STAGES = ('prepare', 'small', 'full')
FIXTURE_NAMES = ('F0.XHTML', 'F2.XHTML', 'FHUB.XHTML')
LIMITATION = ('Keep this console open. Transfer resume uses a verified guest/receiver pair. '
              'Before the POST handoff, the current UI sequence restarts from its verified stage seed.')
SERVER_SDU = 309248
PSNS = 256
GROUP_SIZE = 3
MULTIPART_RESIZE_FAILURE = 0x03ECBF2C
BROWSER_FREE_LIST = 0x03398638
SETTINGS = dict(prepare_seconds=86400, small_seconds=86400, full_seconds=86400, stall_seconds=7200,
                receiver_inactivity_seconds=14400, server_sdu=SERVER_SDU, checkpoint_seconds=1200,
                progress_seconds=60, keep_checkpoints=3)


def file_info(path):
    return dict(name=path.name, size=path.stat().st_size, sha256=u3.digest(path))


@contextmanager
def protect(paths):
    before = {path: file_info(path) for path in paths}
    try:
        yield before
    finally:
        for path, expected in before.items():
            if file_info(path) != expected:
                raise ValueError(f'An input changed while it was in use: {path.name}')


def verify(path, record):
    actual = file_info(path)
    for key in ('size', 'sha256'):
        if actual[key] != record[key]:
            raise ValueError(f'{path.name}: manifest {key} mismatch')
    return actual


def estimate(guest, sdu=SERVER_SDU):
    # U3 used a 30-byte disposition value (18 bytes plus the 12-byte leaf).
    # Cursor.value uses a length quote plus uintvar at 31 bytes and above.
    leaf = guest['path'].rsplit('/', 1)[1]
    leaf_size = len(leaf.encode('ascii'))
    disposition = 18 + leaf_size
    length_quote = len(u3.wap.uintvar(disposition)) if disposition >= 31 else 0
    headers = 60 + leaf_size - 12 + length_quote
    envelope = 1 + len(u3.wap.uintvar(headers)) + len(u3.wap.uintvar(guest['size'])) + headers
    entity = guest['size'] + envelope
    wsp = entity + 95  # U3 POST prefix, including the WSP method and headers.
    groups, tail = divmod(entity, 4115)  # U3 steady groups: 1401 + 1401 + 1313 body bytes.
    return dict(envelope=envelope, entity=entity, wsp=wsp, entity_headroom=sdu-entity, wsp_headroom=sdu-wsp,
                u3_pattern_segments=1+3*groups+math.ceil(tail / 1401),
                segments={str(size): math.ceil(wsp / size) for size in (1401, 1200, 1450)},
                capacity={str(size): min(size * PSNS, sdu) for size in (1000, 1200, 1450)})


def input_path(name):
    committed = INPUTS / name
    return committed if committed.is_file() else LOCAL / name


def read_manifest(args, prior):
    if prior:
        state_name = prior['manifest_inputs']['state']['name']
    elif args.state and args.state.name.lower() in STATE_MANIFESTS:
        state_name = args.state.name.lower()
    else:
        state_name = DEFAULT_STATE
    return u3.read_json(STATE_MANIFESTS[state_name])


def resume_command(root):
    batch, folder = [str(p).replace("'", "''") for p in (BATCH, root)]
    return f"& '{batch}' resume --directory '{folder}'"


def decode_nor(firmware, state):
    from ot756_campaign.storage_cost import snapshot_bank
    return snapshot_bank(firmware.read_bytes(), state)


def guest_files(firmware, state):
    from ot756_campaign.settle_and_compare import volume_inventory
    _, inventory = volume_inventory(decode_nor(firmware, state))
    return {path: {key: row[key] for key in ('size', 'sha256')}
            for path, row in inventory['files'].items()
            if path.startswith(('/UD/JAVA/', '/UD/HTML/'))}


def privacy_counts(state):
    """Scan archive member payloads and report counts without printing matching text."""
    name = os.environ.get('USERNAME') or os.environ.get('USER')
    paths = (rb'(?i)(?<![\w])([a-z]:[\\/](?:[^\x00-\x1f\x7f-\xff<>:"|?*]+[\\/])+[\x20-\x7e]{1,150})',
             rb'(?i)[a-z]\x00:\x00[\\/]\x00(?:[\x20-\x7e]\x00){3,180}')
    counts = dict(username_utf8=0, username_utf16le=0, paths_utf8=0, paths_utf16le=0,
                  username_in_paths=0, username_available=bool(name))
    with ZipFile(state) as archive:
        for item in archive.infolist():
            data = archive.read(item)
            for encoding, path in zip(('utf8', 'utf16le'), paths, strict=True):
                matches = re.findall(path, data)
                counts[f'paths_{encoding}'] += len(matches)
                if name:
                    if encoding == 'utf8':
                        token = rb'(?i)(?<![a-z0-9])' + re.escape(name.encode()) + rb'(?![a-z0-9])'
                    else:
                        token = (rb'(?i)(?<![a-z0-9]\x00)' + re.escape(name.encode('utf-16-le'))
                                 + rb'(?![a-z0-9]\x00)')
                    counts[f'username_{encoding}'] += len(re.findall(token, data))
                    counts['username_in_paths'] += sum(bool(re.search(token, match)) for match in matches)
    return counts


def audit(root, paths, manifest, files):
    archive, state, firmware = paths['archive'], paths['state'], paths['firmware']
    with ZipFile(archive) as jar:
        if jar.testzip() is not None:
            raise ValueError('Host JAR failed its ZIP CRC check')
    inventory = guest_files(firmware, state)
    guest = manifest['guest']
    row = inventory.get(guest['path'])
    if row != {key: guest[key] for key in ('size', 'sha256')}:
        raise ValueError('The committed guest file differs from the manifest')
    fixtures = {name: inventory.get('/UD/HTML/' + name) for name in FIXTURE_NAMES}
    report = dict(inputs=files, archive_valid_zip=True, guest=guest,
                  matches_host=row['sha256'] == files['archive']['sha256'], fixtures=fixtures,
                  inventory=inventory, prediction=estimate(guest), privacy=privacy_counts(state),
                  nvram_evidence=manifest['files']['state']['evidence'])
    u3.write_json(root / 'audit.json', report)
    summary = [
        'Confirmed: host JAR ZIP CRCs pass.',
        *(f"Confirmed: {info['name']} {info['size']} bytes SHA-256 {info['sha256']}"
          for info in files.values()),
        f"Confirmed: {guest['path']} {guest['size']} bytes; host hash match = {report['matches_host']}.",
        f"Confirmed: present HTML fixtures: {', '.join(n for n, v in fixtures.items() if v) or 'none'}.",
        'Confirmed: the save and stock firmware supply the NOR needed for restore.',
        f"Confirmed: privacy candidate counts {json.dumps(report['privacy'], sort_keys=True)}.",
        f"Inferred: {json.dumps(report['prediction'], sort_keys=True)}.",
        'Unknown: specification section for the PSN limit and U4 native delivery.',
    ]
    (root / 'audit.txt').write_text('\n'.join(summary) + '\n', encoding='ascii')
    print('\n'.join(summary))


def choose_profiles(manifest, state, supplied):
    from ot756 import state as ot_state
    from ot756.profile import OT756Profile, load_runtime_profile
    from ot756_campaign.epoch_policy import select_epoch_policy
    from phoneemu.savestates import _json
    with ZipFile(state) as archive:
        identity = json.loads(archive.read('manifest.json'))['identity']
    source = (OT756Profile(**u3.read_json(supplied)['profile']) if supplied
              else load_runtime_profile(**manifest['saved_profile_overrides']))
    proxy = SimpleNamespace(profile=source)
    configs = (ot_state.configuration(proxy), *ot_state.configuration_variants(proxy))
    if not any(sha256(_json(config)).hexdigest() == identity['configuration_sha256'] for config in configs):
        raise ValueError('The checkpoint configuration does not match the saved profile. Supply --profile.')
    runtime, _ = select_epoch_policy(replace(source, fast_nor=False), 'runtime-default')
    return source, runtime


def preflight(root, paths, manifest, files):
    import check_ot756_wap_udp

    source, runtime = choose_profiles(manifest, paths['state'], paths.get('profile'))
    print('Python:', sys.version.split()[0], sys.executable)
    print('Git commit:', u3.read_git('rev-parse', 'HEAD'))
    if u3.read_git('status', '--porcelain'):
        print('Warning: working tree is dirty.')
    for info in files.values():
        print(f"{info['name']}: {info['size']} bytes, SHA-256 {info['sha256']}")
    print('Receiver:', u3.wap.__file__, '| driver:', check_ot756_wap_udp.__file__)
    print(f'Archive uses fast NOR: {source.fast_nor}; continuation uses stock NOR and runtime-default.')
    with u3.loopback_socket():
        print('Loopback UDP 9201 is free.')
    free = shutil.disk_usage(root).free
    needed = 5 * files['state']['size'] + 1024 ** 3
    print(f'Disk available: {free} bytes; requested: {needed} bytes.')
    if free < needed:
        print('Warning: free space is below the checkpoint and capture allowance.')
    return source, runtime


def normalize_seed(work, firmware, source, runtime, state_name):
    from phoneemu.savestates import load_state, save_state
    from ot756.machine import OT756Machine
    from ot756.state import dispose

    seed, normalized = work / state_name, work / 'stock.ppst'
    if normalized.exists():
        return normalized
    shell = OT756Machine(firmware, source, output=work, nvram=work / 'initial.nv', fresh=True,
                         sim_inserted=True, audio_config={'enabled': False})
    try:
        machine = load_state(shell, seed)
    finally:
        dispose(shell)
    try:
        if machine.flash.pending is not None:
            raise ValueError('The seed has a pending NOR operation. Use an idle native checkpoint.')
        machine.set_fast_nor(False)
        machine.profile = runtime
        temp = normalized.with_suffix('.tmp.ppst')
        save_state(machine, temp)
        u3.write_json(normalized.with_suffix('.nvram.json'), dict(nvram_sha256=paired_nor(firmware, temp)))
        temp.replace(normalized)
    finally:
        dispose(machine)
    return normalized


def paired_nor(firmware, state):
    # The committed NOR reconstructed from the archived sectors is the paired NVRAM.
    return sha256(decode_nor(firmware, state)).hexdigest()


def valid_pair(pair):
    try:
        meta = u3.read_json(pair / 'pair.json')
        return (u3.digest(pair / 'guest.ppst') == meta['guest_sha256']
                and u3.digest(pair / 'transport.json') == meta['transport_sha256'])
    except (KeyError, ValueError, OSError):
        return False


def preserve_pair(pair, boundary):
    if valid_pair(boundary):
        return
    pending = boundary.parent / ('.pending-' + boundary.name)
    pending.mkdir(exist_ok=True)
    for name in ('guest.ppst', 'transport.json', 'pair.json'):
        shutil.copyfile(pair / name, pending / name)
    if not valid_pair(pending):
        raise ValueError(f'The {boundary.name} checkpoint copy failed verification')
    if boundary.exists():
        for name in ('guest.ppst', 'transport.json', 'pair.json'):
            (pending / name).replace(boundary / name)
        pending.rmdir()
    else:
        pending.rename(boundary)


def reuse_prepared(root, source, plan, runtime, *, keep_small=False):
    """Start a new revision at a verified pre-POST guest and receiver boundary."""
    if source.resolve() == root.resolve():
        raise ValueError('--prepared-from requires a different run directory')
    original = u3.read_json(source / 'plan.json')
    results = u3.read_json(source / 'stages.json')
    prepared = results['prepare']
    pair = source / 'boundaries/prepare'
    if (prepared.get('outcome') != 'READY' or prepared.get('wsp_state') != 2
            or prepared.get('post_seen') or not valid_pair(pair)):
        raise ValueError('The source run has no verified pre-POST preparation pair')
    for field in ('state', 'firmware'):
        if original['inputs'][field]['sha256'] != plan['inputs'][field]['sha256']:
            raise ValueError(f'The source preparation used a different {field}')
    if (original['server_sdu'] != plan['server_sdu']
            or u3.read_json(source / 'work/profile.json') != {'profile': runtime.snapshot()}):
        raise ValueError('The source preparation used a different receiver limit or runtime profile')
    meta = u3.read_json(pair / 'pair.json')
    transport = u3.read_json(pair / 'transport.json')
    if transport['epoch'] != meta['epoch'] or prepared['epoch'] != meta['epoch']:
        raise ValueError('Prepared guest, receiver and result epochs differ')
    receiver = transport['receiver']
    if receiver['post_tid'] is not None or receiver['stats']['received_bytes'] or not receiver['sessions']:
        raise ValueError('Prepared receiver must have an established session with no POST data')
    completed = {'prepare': prepared}
    if keep_small:
        small = results.get('small', {})
        entity_size, entity_sha, _, part_sha = u3.CASES['U2']
        if (small.get('outcome') != 'DELIVERED' or not small.get('post_seen') or not small.get('reply_displayed')
                or (small.get('entity_bytes'), small.get('entity_sha256'), small.get('part_sha256'))
                != (entity_size, entity_sha, part_sha)):
            raise ValueError('A full-only retry requires an exact small POST and a displayed reply in the source run')
        completed['small'] = small
    first = u3.read_json(pair / 'first-datagram.json')
    boundary = root / 'boundaries/prepare'
    boundary.parent.mkdir(exist_ok=True)
    preserve_pair(pair, boundary)
    u3.write_json(boundary / 'first-datagram.json', first)
    shutil.copyfile(boundary / 'guest.ppst', root / 'u4-ready.ppst')
    u3.write_json(root / 'stages.json', completed)
    plan['prepared_from'] = str(source.resolve())
    plan['prepared_commit'] = original['commit']
    print(f"Reusing verified preparation at epoch {meta['epoch']} from {source}", flush=True)
    if keep_small:
        print('Reusing the completed small POST comparison. Starting full from the prepared pair.', flush=True)


def stage_row(status):
    if status.get('stage_failed'):
        return 'STAGING_FAILED', []
    if status.get('post_seen'):
        differences = []
        if status.get('entity_bytes') != status.get('staged_bytes'):
            differences.append('entity length differs from staging')
        if status.get('entity_sha256') != status.get('staged_sha256') or not status.get('staged_sha256'):
            differences.append('entity SHA-256 differs from staging or staging hash missing')
        if status.get('part_sha256') != status.get('guest_sha256') or not status.get('guest_sha256'):
            differences.append('attachment SHA-256 differs from guest')
        if not status.get('reply_displayed'):
            differences.append('native reply paint unobserved')
        return ('DELIVERED_WITH_DIFFERENCES' if differences else 'DELIVERED'), differences
    if status.get('caps_hit', 'none') != 'none' and not status.get('datagrams_out') and not status.get('staged_bytes'):
        return 'INCONCLUSIVE', []
    return 'NOT_DELIVERED', []


def summary_text(plan, statuses):
    status = statuses.get('full') or statuses.get('small') or statuses.get('prepare') or {}
    format_values = lambda values: json.dumps(values, ensure_ascii=True, sort_keys=True)
    inputs = [f"Input {key}: {v['name']} {v['size']} bytes {v['sha256']}"
              for key, v in plan.get('inputs', {}).items() if key != 'firmware']
    inputs += [f"Manifest {key}: {v['name']} {v['size']} bytes {v['sha256']}"
               for key, v in plan.get('manifest_inputs', {}).items() if key not in plan.get('inputs', {})
               and key in ('nvram', 'archive')]
    state = plan.get('manifest_inputs', {}).get('state', {})
    guest = plan['guest']
    prediction = plan['prediction']
    negotiation = status.get('negotiation', {})
    limit = negotiation.get('server_sdu')
    measured = status.get('staged_bytes')
    accepted = status.get('segment_sizes', [])
    sizes = u3.Counter(accepted)
    transfer = (f'{min(sizes)}/{max(sizes)}/{sizes.most_common(1)[0][0]}' if sizes else '-')
    outcome = status.get('outcome', 'NOT_DELIVERED')
    if outcome == 'READY':
        outcome = 'NOT_DELIVERED'
    checks = statuses.get('small', {}).get('checks', {})
    first = status.get('first_datagram_hex') or {}
    lines = [f"Outcome: {outcome}",
             f"Case: U4 / L3 | commit: {plan['commit']}",
             f"Latest check: {status.get('campaign_stage', 'Unknown')}",
             f"Stage reached: {status.get('reached', 'never started')}",
             f"Stop: {status.get('stop', 'never started')} | caps: {status.get('caps_hit', 'none')}",
             *inputs,
             f"State needed: {state.get('name', 'checkpoint')} (saved CPU, RAM and committed NOR).",
             f"Guest: {guest['path']} {guest['size']} bytes {guest['sha256']}",
             f"Guest equals supplied host archive: {guest['sha256'] == plan['host_sha256']}",
             f"Predicted full entity/envelope: {prediction['entity']}/{prediction['envelope']}",
             f"Measured entity/envelope: {measured}/{status.get('envelope')}",
             f"Staged SHA-256: {status.get('staged_sha256')}",
             f"Entity SHA-256: {status.get('entity_sha256')}",
             f"Attachment SHA-256: {status.get('part_sha256')}",
             f"Received part equals host archive: {status.get('part_sha256') == plan['host_sha256'] if status.get('part_sha256') else 'Unknown'}",
             f"Native reply displayed: {status.get('reply_displayed', False)}",
             f"Received body bytes: {status.get('received_bytes', 0)}/{status.get('expected_bytes', prediction['entity'])}",
             f"First/last datagram UTC: {status.get('first_datagram')} / {status.get('last_datagram')}",
             f"Connect datagram (hex): {first.get('data', 'Unknown')}",
             f"UDP out/in: {status.get('datagrams_out', 0)}/{status.get('datagrams_in', 0)}",
             f"Last TID: {status.get('last_transaction_id')} | WSP state: {status.get('wsp_state')}",
             f"Group ACKs/unique: {status.get('groups_acknowledged', 0)}/{status.get('unique_groups', 0)}",
             f"POST retransmissions: {status.get('retransmissions', 0)}",
             f"Segment payload min/max/mode: {transfer} | count: {len(accepted)} | highest PSN: {status.get('highest_psn')}",
             f"Receiver Server SDU setting: {plan['server_sdu']} | negotiated client/server SDU: {negotiation.get('client_sdu')}/{limit}",
             f"WSP headroom (negotiated less measured wire size): {status.get('wsp_headroom')}",
             f"Receiver inactivity / sender stall (seconds): {plan['receiver_inactivity_seconds']}/{plan['stall_seconds']}",
             f"Wire contiguous body end: {status.get('wire_end')} | shorter segments: {sum(s < max(sizes) for s in accepted) if sizes else 0}",
             'Native body reader / Java installer: not checked (hook cost Unknown).',
             f"Staging: {status.get('staging_result', 'not observed')} | loader R0: {format_values(status.get('loader_returns', []))}",
             f"Screen capture: {status.get('screen', 'not captured')}",
             f"Errors: {status.get('error', 'none')}",
             f"Differences: {format_values(status.get('differences', []))}"]
    if plan.get('prepared_commit'):
        lines.append(f"Preparation commit: {plan['prepared_commit']}")
    if status.get('virtual_openwave_arena_bytes'):
        lines.append(f"Virtual Openwave arena bytes: {status['virtual_openwave_arena_bytes']}")
    if counts := status.get('typing_counts'):
        lines.append(f"Native typing counts: {format_values(counts)}")
    if failure := status.get('multipart_allocation_failure'):
        lines.append(f"Native multipart allocation failure: {format_values(failure)}")
    for name, result in checks.items():
        lines.append(f"{name}: {result['label']} | {result.get('outcome', result.get('source'))}")
    for name, item in statuses.items():
        lines.append(f"{name}: {item.get('elapsed_wall', 0):.3f}s | epoch {item.get('start_epoch')}->{item.get('epoch')} | {item.get('stop')}")
        if name == 'prepare':
            lines.append(f"WAP startup wall seconds: {item.get('wap_startup_wall', 'Unknown')}")
        for seg in item.get('segments', [])[-6:]:
            lines.append(f"  segment {seg['segment']}: {seg['segment_wall']:.3f}s {seg['start_epoch']}->{seg['epoch']}")
    return ('\n'.join(lines) + '\n').encode('ascii', 'backslashreplace').decode('ascii')


def summarize(root, plan, statuses):
    result = summary_text(plan, statuses)
    (root / 'summary.txt').write_text(result, encoding='ascii')
    return result


def home_view_on_native_stack(machine, home_views):
    """The native active GUI header identifies Home even between binding updates."""
    from ot756.text_targets import ACTIVE_COUNT, ACTIVE_IDS, ROOTS

    read = machine.read
    if read(0x032A6959, 1) != b'\x0c':
        return None
    count = read(ACTIVE_COUNT, 1)[0]
    if not 1 <= count <= 12:
        return None
    index = read(ACTIVE_IDS + count - 1, 1)[0]
    if index >= 12:
        return None
    header = machine.u32(ROOTS + 24 * index + 4)
    if header % 2 or not 0x03000000 <= header < 0x033CEB80:
        return None
    view = int.from_bytes(read(header, 2), 'little')
    return view if view in home_views else None


def storage_state(machine):
    from ot756_campaign.settle_and_compare import queue_state

    queue, reclaim = queue_state(machine)
    return dict(queue=queue, reclaim=reclaim, nor_pending=machine.flash.pending is not None)


def storage_idle(machine):
    state = storage_state(machine)
    # Native flush query 0x03B35174 treats all three reclaim states as idle.
    return state['queue'] == 0 and state['reclaim'] in (0, 5, 6) and not state['nor_pending']


def browser_free_block(machine, pools):
    """Read the allocator's free-list block sizes, including their headers."""
    from ot756.openwave_heap import owns_span

    if any(not (0x03000000 <= base < base + length <= 0x033CEBB8
                or owns_span(machine, base, length - 4)) for base, length in pools if length):
        return None
    largest, prior = 0, BROWSER_FREE_LIST
    entry = machine.u32(prior + 8)
    seen = set()
    while entry != BROWSER_FREE_LIST:
        if (entry in seen or entry % 4
                or not any(base <= entry <= base + length - 12 for base, length in pools)):
            return None
        seen.add(entry)
        size, previous, following = unpack('<3I', machine.read(entry, 12))
        if (size % 4 or size < 12 or previous != prior
                or not any(base <= entry < entry + size <= base + length for base, length in pools)):
            return None
        largest = max(largest, size)
        prior, entry = entry, following
    return largest if machine.u32(BROWSER_FREE_LIST + 4) == prior else None


def multipart_allocation_failure(machine, trace):
    """Recognize only the original form serializer's fatal resize failure."""
    uri = trace.get('path_probe')
    if uri is None or uri not in trace.get('lookup_urls', ()) or machine.cpu.reg(0) != 0:
        return None
    sp = machine.cpu.reg(13)
    if sp % 4 or not 0x03000000 <= sp <= 0x033CEBB8 - 40:
        return None
    frame = unpack('<10I', machine.read(sp, 40))
    requested, nonfatal = frame[1:3]
    # Both native return slots distinguish this resize from unrelated allocation failures.
    if requested == 0 or nonfatal or (frame[7], frame[9]) != (0x03EEA2CF, 0x03F3C4F3):
        return None
    main_base, main_bytes, extra_base, extra_bytes = unpack('<4I', machine.read(0x03398628, 16))
    pools = ((main_base, main_bytes), (extra_base, extra_bytes))
    if getattr(getattr(machine, 'profile', None), 'large_openwave_heap', False):
        from ot756.openwave_heap import BASE, SIZE
        pools += ((BASE, SIZE),)
    return dict(site='0x03ECBF2C', requested_bytes=requested, required_block_bytes=(requested + 15) & ~3,
                heap_region_bytes=[length for _, length in pools],
                largest_free_block_bytes=browser_free_block(machine, pools))


def forms_class():
    from ot756.text_input import NativeTextInput
    from ot756_campaign.openwave_forms import FormRun
    from unicorn import UC_HOOK_CODE

    class U4TextInput(NativeTextInput):
        drive_browser_dispatch = True
        wake_browser_from_nor = True

    class U4Form(FormRun):
        wall_only = True
        text_input_class = U4TextInput

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if self.handoff is not None:
                self.m.uc.hook_add(UC_HOOK_CODE, self.observe_failed_multipart_allocation,
                                   begin=MULTIPART_RESIZE_FAILURE, end=MULTIPART_RESIZE_FAILURE)

        def observe_failed_multipart_allocation(self, uc, _address, _width, _data):
            if self.trace is None or self.m.pending is not None:
                return
            if result := multipart_allocation_failure(self.m, self.trace):
                self.trace['multipart_allocation_failure'] = result
                self.m.pending = ('stop', 'forms-staging-failed')
                uc.emu_stop()

        def view_id(self):
            bound = super().view_id()
            return home_view_on_native_stack(self.m, self.home_views) if bound is None else bound

        def start_wap(self):
            self.row['wap_start_utc'] = u3.utc()
            super().start_wap()

        def await_homepage(self):
            super().await_homepage()
            self.row['wap_homepage_utc'] = u3.utc()

    return U4Form


def fixture_preparation(root, directories, plan, source, runtime):
    from ot756_campaign import openwave_forms as forms
    from ot756_campaign.epoch_policy import select_epoch_policy
    from audit_ot756_openwave_wap import MAIN_MENU
    from ot756.file_transfer import NativeFileTransfer
    from phoneemu.errors import Trap
    from phoneemu.savestates import save_state

    firmware = Path(plan['firmware'])
    work = root / 'work'
    stage = directories / 'fixtures'
    ready = stage / 'fixtures-ready.ppst'
    timing = stage / 'time.json'
    carried = u3.read_json(timing)['wall'] if timing.is_file() else 0
    if ready.is_file() and u3.read_json(stage / 'preparation.json').get('status') == 'READY':
        return ready, carried
    stage.mkdir(exist_ok=True)
    started = monotonic()
    form = forms_class()

    class U4DocumentTransfer(NativeFileTransfer):
        # The preparation wall budget owns waits for native work. The bridge
        # still validates the receive frame, stack, NOR completion and readback.
        MAX_WAIT = MAX_CALL = MAX_CREATE = MAX_FLUSH = float('inf')

    class PreparationBudget(forms.Budget):
        def check_limit(self, phase, _now):
            if monotonic() - started + carried >= plan['prepare_seconds']:
                raise forms.BudgetLimit(f'prepare stage wall cap during {phase}')

        def check(self, phase, machine, checkpoint=None, detail=None):
            if monotonic() - self.heartbeat >= plan['progress_seconds']:
                context = detail() if detail else {}
                storage = storage_state(machine)
                progress = dict(stage=phase, campaign_stage='prepare', elapsed_wall=monotonic()-started+carried,
                                epoch=machine.quanta, datagrams_out=0, datagrams_in=0, received_bytes=0,
                                expected_bytes=0, groups_acknowledged=0, retransmissions=0,
                                last_transaction_id=None, wsp_state=machine.read(0x0331AB80, 1)[0],
                                native_view=context.get('view'), **storage)
                progress['native_view_name'] = view_name(progress['native_view'])
                u3.write_json(root / 'status.json', progress)
                print(f"{phase} | {progress['elapsed_wall']:.0f}s | epoch {machine.quanta} | "
                      f"view {format_view(progress['native_view'])} | queue {storage['queue']} | reclaim {storage['reclaim']} | "
                      f"NOR pending {storage['nor_pending']} | UDP 0/0 | WSP {progress['wsp_state']}", flush=True)
                self.heartbeat = monotonic()
            if checkpoint and monotonic() >= self.next_save:
                checkpoint()
                self.next_save = monotonic() + plan['checkpoint_seconds']
            try:
                self.check_limit(phase, monotonic())
            except forms.BudgetLimit:
                if checkpoint:
                    checkpoint()
                u3.write_json(stage / 'diagnosis.json', dict(reason='prepare stage wall cap', epoch=machine.quanta,
                              wsp_state=machine.read(0x0331AB80, 1)[0], request_queue=detail() if detail else None,
                              datagrams=[]))
                raise

    budget = PreparationBudget(None, 'U4 fixture preparation', plan['prepare_seconds'])
    budget.next_save = started + plan['checkpoint_seconds']
    seed = normalize_seed(work, firmware, source, runtime, plan['manifest_inputs']['state']['name'])
    home = stage / 'pre-import-home.ppst'
    home_receipt = home.with_suffix('.nvram.json')
    if home.is_file() and home_receipt.is_file():
        if u3.digest(home) == u3.read_json(home_receipt).get('guest_sha256'):
            seed = home
    _, scheduler = select_epoch_policy(runtime, 'runtime-default')
    fixture_hashes = {name: u3.digest(FIXTURES / name) for name in FIXTURE_NAMES}

    def before_import(session):
        machine = session.m
        home_or_menu = session.home_views | {MAIN_MENU}

        def save_home():
            if session.view_id() not in session.home_views:
                return
            temp = home.with_suffix('.tmp.ppst')
            try:
                save_state(machine, temp)
            except (ValueError, Trap):
                return  # The next call can try at a complete native boundary.
            meta = dict(guest_sha256=u3.digest(temp), nvram_sha256=paired_nor(firmware, temp))
            temp.replace(home)
            u3.write_json(home_receipt, meta)

        session.hub_checkpoint = save_home
        try:
            if session.view_id() not in session.home_views:
                session.capture('before-leaving-application')
                view = session.wait('initial native view', session.bound_view_except, sample=16)
                if view not in home_or_menu:
                    session.press('deny')
                    # Give the firmware time to dispatch End before sending Back.
                    for _ in range(128):
                        session.step('let End dispatch')
                    if session.view_id() not in home_or_menu:
                        session.press('back')
            if session.view_id() == MAIN_MENU:
                session.press('back')
            session.wait('native Home', lambda: session.view_id() in session.home_views, sample=16)
            save_home()
            print('Native Home reached | storage:', json.dumps(storage_state(machine), sort_keys=True), flush=True)
            session.wait('idle native storage for XHTML import', lambda: storage_idle(machine), sample=16)
        except (KeyboardInterrupt, forms.BudgetLimit):
            save_home()
            raise
        finally:
            session.hub_checkpoint = None
            session.capture('home-before-import')

    def record_snapshot(path):
        u3.write_json(path.with_suffix('.nvram.json'), dict(nvram_sha256=paired_nor(firmware, path)))

    args = SimpleNamespace(out=stage, firmware=firmware, checkpoint=seed)
    try:
        result = forms.prepare(args, runtime, scheduler, firmware.read_bytes(), fixture_hashes, budget,
                               session_factory=form, before_import=before_import, snapshot_notice=record_snapshot,
                               storage_idle=storage_idle, transfer_factory=U4DocumentTransfer)
    except KeyboardInterrupt:
        print('Resume:', resume_command(root), flush=True)
        raise
    finally:
        elapsed = carried + monotonic() - started
        u3.write_json(timing, dict(wall=elapsed))
    return result, elapsed


class Policy:
    """Use the U3 driver, keeping each stage's receiver and checkpoints separate."""

    def __init__(self, root, name, plan):
        self.root, self.name, self.plan = root, name, plan
        self.boundaries = root / 'boundaries'

    def select_pair(self, candidate, _plan):
        if candidate or self.name == 'prepare':
            return candidate
        for name in (f'{self.name}-staged', 'prepare'):
            pair = self.boundaries / name
            if valid_pair(pair):
                return pair
        raise ValueError('No verified prepared or staged guest/receiver pair is available')

    def resume_command(self):
        return resume_command(self.root)

    def logs(self):
        return self.root / 'driver.log', self.root / 'receiver.log'

    def receiver(self, output):
        timeout = self.plan['receiver_inactivity_seconds']
        return u3.wap.Receiver(output, GROUP_SIZE, self.plan['server_sdu'], True,
                               sar_idle_timeout=timeout, transaction_timeout=timeout, session_timeout=timeout)

    def driver_argv(self, plan, directory, checkpoint, pair):
        resume = bool(pair and pair != self.boundaries / 'prepare')
        if self.name == 'full' and resume and self.plan.get('extra_openwave_heap'):
            profile = Path(plan['profile']).with_name('profile-openwave-arena.json')
            plan = plan | {'profile': str(profile)}
        args = u3.driver_argv(plan | {'case': 'U2'}, directory, checkpoint, resume)
        if not resume and self.name != 'prepare':
            args.remove('--warm-post-session')
        if self.name == 'full':
            index = args.index('--staged-sha256')
            del args[index:index+2]
        args[args.index('--part-sha256') + 1] = plan['part_digest']
        return args

    def segment(self, *args):
        return U4Segment(self, *args)

    def finish(self, segment, status, receipt):
        ready = self.boundaries / 'prepare'
        stage = segment.root
        status['campaign_stage'] = self.name
        status['guest_sha256'] = segment.plan['part_digest']
        status['screen'] = receipt.get('native_frame', {}).get('png', 'not captured')
        status['loader_returns'] = receipt.get('submission', {}).get('loader_returns', [])
        status['typing_counts'] = (receipt.get('submission', {}).get('input', {}).get('counts')
                                   or receipt.get('typing_interruption', {}).get('counts', {}))
        status['multipart_allocation_failure'] = receipt.get('submission', {}).get('multipart_allocation_failure')
        if status['multipart_allocation_failure']:
            status['reached'] = 'multipart allocation'
        status['staging_result'] = receipt.get('submission', {}).get('status', 'not observed')
        status['stage_failed'] = (status['staging_result'] in ('BUILD FAILED', 'STAGED ONLY', 'NO TRACE')
                                  or status['stop'] == 'native Submit returned before the POST handoff')
        status['highest_psn'] = max(segment.wire.sizes, default=None)
        status['negotiation'] = segment.negotiation()
        status['first_datagram_hex'] = segment.first_datagram()
        status['wsp_headroom'] = (status['negotiation']['server_sdu'] - sum(segment.wire.sizes.values())
                                  if status['negotiation'] and status.get('post_seen') else None)
        staging = stage / 'staging.json'
        if staging.is_file():
            record = u3.read_json(staging)
            status.update(staged_bytes=record['bytes'], staged_sha256=record['sha256'],
                          envelope=record['bytes']-segment.plan['part_size'], staging_result='staged')
        if self.name == 'prepare':
            status['outcome'] = ('READY' if (ready / 'pair.json').is_file() and status['stop'] ==
                                 'native GET and local F2 form painted' else stage_row(status)[0])
            status['reached'] = 'native GET and F2 painted' if status['outcome'] == 'READY' else status['reached']
        else:
            status['outcome'], status['differences'] = stage_row(status)
            if self.name == 'small':
                status['checks'] = {
                    'U4-1': dict(label='Confirmed' if status['negotiation'] and status['wsp_state'] == 2 else 'Unknown',
                                 wsp_state=status['wsp_state'], first_datagram=status['first_datagram_hex'],
                                 negotiated=status['negotiation'], source='prepare receiver/trace'),
                    'U4-2': dict(label='Confirmed' if status['outcome'] == 'DELIVERED' else 'Unknown',
                                 outcome=status['outcome'], reply_displayed=status['reply_displayed']),
                }
        end = segment.directory / 'end.ppst'
        staged = segment.directory / 'staged.ppst'
        if staged.is_file():
            u3.write_json(staged.with_suffix('.nvram.json'),
                          dict(nvram_sha256=paired_nor(Path(segment.plan['firmware']), staged)))
        if end.is_file():
            meta = dict(guest_sha256=u3.digest(end), nvram_sha256=paired_nor(Path(segment.plan['firmware']), end))
            u3.write_json(end.with_suffix('.nvram.json'), meta)
            if status['outcome'] in ('DELIVERED', 'DELIVERED_WITH_DIFFERENCES', 'STAGING_FAILED'):
                boundary = self.boundaries / self.name
                boundary.mkdir(exist_ok=True)
                shutil.copyfile(end, boundary / 'guest.ppst')
                u3.write_json(boundary / 'end.json', meta | {'epoch': status['epoch']})
        if self.name == 'prepare':
            status['elapsed_wall'] += segment.plan['fixture_wall']


class U4Segment(u3.Segment):
    def __init__(self, policy, *args):
        super().__init__(*args)
        self.policy = policy
        self.form_factory = forms_class()
        self.backing = policy.root / 'work'
        self.file_uri = ('file:' + policy.plan['guest']['path'] if policy.name == 'full'
                         else 'file:/UD/HTML/F0.XHTML')
        self.prepare_only = policy.name == 'prepare'
        self.extra_openwave_heap = policy.name == 'full' and policy.plan.get('extra_openwave_heap', False)
        self.ready_pair = self.pair == policy.boundaries / 'prepare' if self.pair else False
        if self.ready_pair:
            (self.root / 'staging.json').unlink(missing_ok=True)

    def negotiation(self):
        current = self.wire.receiver.sessions.get(self.wire.peer)
        if current:
            return dict(server_sdu=current.server_sdu, client_sdu=current.client_sdu, session_id=current.session_id)
        return {}

    def first_datagram(self):
        trace = self.policy.boundaries / 'prepare' / 'first-datagram.json'
        if trace.is_file():
            return u3.read_json(trace)
        for packet in self.wire.last_wire:
            if packet['direction'] == 'out':
                return packet
        return None

    def ready(self):
        if self.machine.read(0x0331AB80, 1) != b'\x02' or not self.negotiation():
            raise ValueError('Prepared F2 has no established native WSP session to carry into the POST')
        self.active = True
        self.stage = 'native GET and F2 painted'
        self.session.wait('safe prepared guest and receiver boundary', self.checkpoint)
        boundary = self.policy.boundaries / 'prepare'
        preserve_pair(self.pair, boundary)
        ready = self.policy.root / 'u4-ready.ppst'
        copy = ready.with_suffix('.tmp.ppst')
        shutil.copyfile(boundary / 'guest.ppst', copy)
        copy.replace(ready)
        u3.write_json(boundary / 'first-datagram.json', self.first_datagram())

    def record_staging(self, record):
        u3.write_json(self.root / 'staging.json', record)

    def before_submit(self):
        if not self.extra_openwave_heap:
            return
        from ot756 import openwave_heap
        from ot756_campaign.openwave_hub import dispatch_idle

        self.session.wait('idle F2 before extending Openwave heap',
                          lambda: self.session.browser_document() and dispatch_idle(self.session.browser_schedule()),
                          sample=16)
        openwave_heap.extend(self.machine)
        print(f'Openwave virtual arena added: {openwave_heap.SIZE} bytes at 0x{openwave_heap.BASE:08X}.',
              flush=True)

    def checkpoint_metadata(self, directory):
        return dict(nvram_sha256=paired_nor(Path(self.plan['firmware']), directory / 'guest.ppst'))

    def checkpoint(self):
        if self.active and self.extra_openwave_heap:
            from ot756.openwave_heap import validate

            try:
                validate(self.machine)
            except ValueError:
                return False
        return super().checkpoint()

    def save_diagnostic(self, machine):
        from ot756.text_input import pending_input_progress
        from phoneemu.errors import Trap

        if pending_input_progress(machine) is not None:
            print('Diagnostic checkpoint deferred while native typing is in progress.', flush=True)
            return
        try:
            super().save_diagnostic(machine)
        except (ValueError, Trap) as error:
            print(f'Diagnostic checkpoint deferred at an unsafe native boundary ({type(error).__name__}).',
                  flush=True)
        else:
            path = self.directory / 'periodic-diagnostic.ppst'
            u3.write_json(path.with_suffix('.nvram.json'),
                          dict(nvram_sha256=paired_nor(Path(self.plan['firmware']), path)))

    def resume_command(self):
        return self.policy.resume_command()

    def status(self):
        from ot756.text_input import pending_input_progress

        status = super().status()
        if self.machine is not None:
            if progress := pending_input_progress(self.machine):
                status['native_typing'] = progress
            if self.machine.profile.large_openwave_heap:
                from ot756.openwave_heap import SIZE
                status['virtual_openwave_arena_bytes'] = SIZE
        return status

    def publish(self, status=None):
        super().publish(status)
        latest = u3.read_json(self.root / 'status.json')
        u3.write_json(self.policy.root / 'status.json', latest | {'campaign_stage': self.policy.name})

    def begin_observation(self):
        # Preserve staging even after periodic rotation. The deliberate small pause
        # raises from the inherited call, so retain the same pair in its finally.
        try:
            super().begin_observation()
        finally:
            staging = self.policy.boundaries / f'{self.policy.name}-staged'
            if self.pair and self.pair.parent == self.root / 'checkpoints':
                preserve_pair(self.pair, staging)

    def check(self, stage, machine, **details):
        if self.prepare_only or not self.active:
            # Start the transport stall clock only after the native handoff.
            self.stall.changed = monotonic()
        # Native borrowed-stack and keypad-contact windows cannot be serialized.
        super().check(stage, machine, **details)


def run_stages(root, plan, manifest, source, runtime):
    reports = root / 'stages.json'
    statuses = u3.read_json(reports) if reports.is_file() else {}
    (root / 'boundaries').mkdir(exist_ok=True)
    (root / 'RESUME.txt').write_text(resume_command(root) + '\n', encoding='utf-8')
    for name in plan['stages']:
        if statuses.get(name, {}).get('outcome') in ('READY', 'DELIVERED'):
            continue
        stage = root / name
        for directory in (stage / 'checkpoints', stage / 'segments'):
            directory.mkdir(parents=True, exist_ok=True)
        if name == 'prepare':
            try:
                seed, used = fixture_preparation(root, stage, plan, source, runtime)
            except KeyboardInterrupt:
                return 1
            if not seed:
                journal = u3.read_json(stage / 'fixtures/preparation.json')
                reason = journal.get('diagnostic', journal.get('status'))
                statuses[name] = dict(outcome='INCONCLUSIVE' if journal.get('status') == 'CAPPED' else 'NOT_DELIVERED',
                                      stop=reason, caps_hit=reason if journal.get('status') == 'CAPPED' else 'none',
                                      elapsed_wall=used, reached='preparation',
                                      screen=str(stage / 'fixtures'))
                u3.write_json(reports, statuses)
                print(summarize(root, plan, statuses), end='')
                return 1
        else:
            seed, used = root / 'u4-ready.ppst', 0
            if not seed.is_file():
                raise ValueError('Run prepare in this directory before small or full.')
            if name == 'full' and statuses.get('small', {}).get('outcome') != 'DELIVERED':
                raise ValueError('Run small in this directory and verify delivery before full.')
        if used >= plan[name + '_seconds']:
            raise ValueError(f'The {name} wall cap is exhausted. Resume with a larger --{name}-seconds.')
        case = 'U3' if name == 'full' else 'U2'
        small = u3.CASES['U2']
        stage_plan = dict(case=case, firmware=plan['firmware'], profile=str(root / 'work/profile.json'),
                          checkpoint=str(seed), commit=plan['commit'], keep_checkpoints=plan['keep_checkpoints'],
                          checkpoint_seconds=plan['checkpoint_seconds'], stall_seconds=plan['stall_seconds'],
                          progress_seconds=plan['progress_seconds'],
                          total_seconds=int(plan[name + '_seconds'] - used),
                          observation_epochs=None, prepare_epochs=4096, fixture_wall=used,
                          expected_bytes=plan['prediction']['entity'] if name == 'full' else small[0],
                          part_digest=plan['guest']['sha256'] if name == 'full' else small[3],
                          part_size=plan['guest']['size'] if name == 'full' else small[2])
        policy = Policy(root, name, plan)
        stop = (name == 'small' and not any(
            u3.read_json(p).get('stop') == 'smoke pause' for p in (stage / 'segments').glob('*/status.json')))
        status = u3.run_segment(stage, stage_plan, smoke_stop=stop, policy=policy)
        if status['stop'] == 'smoke pause':
            print('Small: restoring the paired POST handoff into a fresh receiver.', flush=True)
            status = u3.run_segment(stage, stage_plan, policy=policy)
        status['segments'] = [u3.read_json(p) for p in sorted((stage / 'segments').glob('*/status.json'))]
        hub = stage / 'fixtures/hub-results.json'
        if name == 'prepare' and hub.is_file():
            observed = u3.read_json(hub)
            if observed.get('wap_start_utc') and observed.get('wap_homepage_utc'):
                start = datetime.fromisoformat(observed['wap_start_utc'])
                end = datetime.fromisoformat(observed['wap_homepage_utc'])
                status['wap_startup_wall'] = (end - start).total_seconds()
        statuses[name] = status
        u3.write_json(reports, statuses)
        summarize(root, plan, statuses)
        print('Summary:', root / 'summary.txt', flush=True)
        if status['outcome'] not in ('READY', 'DELIVERED'):
            return 1
    return 0


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=ACTIONS)
    for key in ('state', 'nvram', 'archive', 'profile', 'firmware', 'directory'):
        parser.add_argument('--' + key, type=Path)
    for key in SETTINGS:
        parser.add_argument('--' + key.replace('_', '-'), type=int)
    parser.add_argument('--keep-awake', action='store_true')
    parser.add_argument('--prepared-from', type=Path, help='Reuse a verified pre-POST pair from an earlier U4 run')
    parser.add_argument('--extra-openwave-heap', action='store_true',
                        help='Give only the full stage an opt-in virtual Openwave allocation arena')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    if args.prepared_from is not None and args.action not in ('all', 'full'):
        parser.error('--prepared-from requires all or full and a fresh run directory')
    if args.extra_openwave_heap and args.action not in ('all', 'full', 'resume'):
        parser.error('--extra-openwave-heap requires all, full, or an already-enabled resume')
    for key in SETTINGS:
        value = getattr(args, key)
        if value is not None:
            if key == 'stall_seconds' and value == 0:
                continue
            minimum = 3600 if key in ('prepare_seconds', 'small_seconds', 'full_seconds',
                                      'stall_seconds', 'receiver_inactivity_seconds') else 1
            if value < minimum:
                parser.error(f'--{key.replace("_", "-")} must be at least {minimum}')
    if args.server_sdu is not None and args.server_sdu > u3.wap.MAX_SDU:
        parser.error(f'--server-sdu must be at most {u3.wap.MAX_SDU}')
    return args


def select_root(args):
    if args.directory:
        return args.directory.resolve()
    if not args.prepared_from and args.action in ('small', 'full', 'resume', 'status', 'summarize'):
        if existing := sorted(p.parent for p in OUTPUT.glob('*/plan.json')):
            return existing[-1]
        if not args.dry_run:
            raise ValueError('No U4 campaign found. Supply --directory.')
    return OUTPUT / datetime.now().strftime('%Y%m%d-%H%M%S-%f')


def dry_run(args, root, paths, settings, guest):
    print('Plan:', json.dumps(settings, sort_keys=True))
    print('Inputs:', *(str(path) for path in paths.values()))
    if args.prepared_from:
        print('Reuse prepared pair:', args.prepared_from / 'boundaries/prepare')
    needed = list(STAGES) if args.action in ('all', 'resume') else [args.action]
    if args.prepared_from and args.action == 'all':
        needed.remove('prepare')
    for stage in needed:
        if stage in STAGES:
            if stage == 'full':
                print('Full form attachment:', 'file:' + guest['path'])
            policy = Policy(root, stage, settings)
            directory = root / stage / 'segments/<next>'
            checkpoint = (root / 'prepare/fixtures/fixtures-ready.ppst' if stage == 'prepare'
                          else root / 'boundaries/prepare/guest.ppst')
            example = dict(firmware=str(paths['firmware']), profile=str(root / 'work/profile.json'),
                           total_seconds=settings[stage + '_seconds'], prepare_epochs=4096,
                           observation_epochs=None, part_digest=guest['sha256'] if stage == 'full'
                           else u3.CASES['U2'][3])
            print('Planned driver, in process:', u3.argv_text(
                [sys.executable, ROOT / 'scripts/check_ot756_wap_udp.py',
                 *policy.driver_argv(example, directory, checkpoint, None)]))
            if stage != 'prepare':
                pair = root / stage / 'checkpoints/<verified-pair>'
                print('Paired driver, in process:', u3.argv_text(
                    [sys.executable, ROOT / 'scripts/check_ot756_wap_udp.py',
                     *policy.driver_argv(example, directory, pair / 'guest.ppst', pair)]))
    if args.action in ('resume', 'all'):
        print('Paired resume:', resume_command(root))
    print('Dry run. No emulator, sockets, subprocesses, or file writes.')


def main(argv=None):
    args = arguments(argv)
    try:
        root = select_root(args)
        print('Command:', u3.argv_text([sys.executable, '-u', Path(__file__).resolve(), *(argv or sys.argv[1:])]))
        print('Logs:', root / 'driver.log', 'and', root / 'receiver.log')
        print(LIMITATION)
        plan_path = root / 'plan.json'
        existing = plan_path.is_file() and not args.prepared_from and args.action in ('resume', 'small', 'full')
        prior = u3.read_json(plan_path) if existing else None
        if args.prepared_from:
            source_plan = args.prepared_from / 'plan.json'
            if source_plan.is_file() or not args.dry_run:
                prior = u3.read_json(source_plan)
        manifest = read_manifest(args, prior)
        state_name = manifest['files']['state']['name']
        prepared_state = prior.get('paths', {}).get('state') if args.prepared_from and prior else None
        seed = Path(prepared_state) if prepared_state else input_path(state_name)
        paths = dict(state=args.state or seed,
                     firmware=args.firmware or Path(os.environ.get('OT756_FIRMWARE', 'C:/firmware/ot756.bin')))
        if args.profile:
            paths['profile'] = args.profile
        if args.nvram:
            if 'nvram' not in manifest['files']:
                raise ValueError(f'{state_name} contains the needed NOR. Omit --nvram.')
            paths['nvram'] = args.nvram
        if args.action == 'audit':
            name = manifest['files']['archive']['name']
            companion = paths['state'].with_name(name)
            paths['archive'] = args.archive or (companion if companion.is_file() else LOCAL / name)
        if existing:
            paths = {k: Path(v) for k, v in prior['paths'].items()}
        overrides = {key: getattr(args, key) for key in SETTINGS if getattr(args, key) is not None}
        settings = SETTINGS | overrides | {'extra_openwave_heap': args.extra_openwave_heap}
        if args.dry_run:
            return dry_run(args, root, paths, settings, manifest['guest']) or 0
        if args.action == 'status':
            print(json.dumps(u3.read_json(root / 'status.json'), indent=2))
            return 0
        if args.action == 'summarize':
            stages = root / 'stages.json'
            statuses = u3.read_json(stages) if stages.is_file() else {}
            latest = root / 'status.json'
            if latest.is_file():
                row = u3.read_json(latest)
                if row.get('campaign_stage') not in statuses:
                    statuses[row['campaign_stage']] = row
            print(summary_text(u3.read_json(root / 'plan.json'), statuses), end='')
            return 0
        if sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 15):
            raise ValueError('CPython 3.15 is required')
        root.mkdir(parents=True, exist_ok=True)
        if args.action == 'resume' and not existing:
            raise ValueError('Missing campaign plan')
        if existing and any(getattr(args, f) for f in ('state', 'nvram', 'profile', 'firmware')):
            raise ValueError('Use the verified inputs from the campaign plan when continuing.')
        if existing:
            plan = prior | overrides
            if u3.read_git('rev-parse', 'HEAD') != plan['commit']:
                raise ValueError('Resume requires the commit recorded in the campaign plan')
            if args.extra_openwave_heap and not plan.get('extra_openwave_heap'):
                raise ValueError('Start a fresh full run with --prepared-from to enable the virtual heap')
        print('Plan:', json.dumps((plan if existing else settings), sort_keys=True), flush=True)
        with protect(paths.values()), u3.run_lock(root), (root / 'driver.log').open(
                'a', encoding='utf-8', buffering=1) as log:
            with redirect_stdout(u3.Tee(sys.stdout, log)), redirect_stderr(u3.Tee(sys.stderr, log)):
                files = {key: verify(path, manifest['files'][key]) if key in manifest['files'] else file_info(path)
                         for key, path in paths.items()}
                if args.action == 'audit':
                    audit(root, paths, manifest, files)
                    return 0
                source, runtime = preflight(root, paths, manifest, files)
                if args.action == 'preflight':
                    return 0
                if plan_path.is_file() and not existing:
                    raise ValueError('This directory already has a campaign. Use resume or a fresh directory.')
                if existing:
                    if files != plan['inputs']:
                        raise ValueError('Campaign inputs changed')
                    if args.action != 'resume':
                        plan['stages'] = [args.action]
                    plan['keep_awake'] |= args.keep_awake
                else:
                    plan = settings | dict(commit=u3.read_git('rev-parse', 'HEAD'), guest=manifest['guest'],
                                           host_sha256=manifest['files']['archive']['sha256'],
                                           manifest_inputs=manifest['files'],
                                           inputs=files, paths={k: str(v.resolve()) for k, v in paths.items()},
                                           firmware=str(paths['firmware'].resolve()), keep_awake=args.keep_awake,
                                           stages=list(STAGES) if args.action == 'all' else [args.action])
                plan['prediction'] = estimate(plan['guest'], plan['server_sdu'])
                work = root / 'work'
                work.mkdir(exist_ok=True)
                if not existing:
                    for key in ('state', 'nvram'):
                        if key in paths:
                            copy = work / manifest['files'][key]['name']
                            shutil.copyfile(paths[key], copy)
                            verify(copy, manifest['files'][key])
                    u3.write_json(work / 'profile.json', dict(profile=runtime.snapshot()))
                    if plan.get('extra_openwave_heap'):
                        extended = replace(runtime, large_openwave_heap=True)
                        u3.write_json(work / 'profile-openwave-arena.json', dict(profile=extended.snapshot()))
                verify(work / state_name, manifest['files']['state'])
                if args.prepared_from:
                    reuse_prepared(root, args.prepared_from.resolve(), plan, runtime, keep_small=args.action == 'full')
                u3.write_json(plan_path, plan)
                with u3.keep_awake(plan['keep_awake']):
                    return run_stages(root, plan, manifest, source, runtime)
    except (ValueError, OSError, ImportError, subprocess.CalledProcessError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
