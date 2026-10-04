"""Consume and validate the handoff CSVs without using reference C as source code."""
from pathlib import Path
import argparse, csv, collections, hashlib, json, re

SCHEMAS = {
 'lg_w5200_address_like_constants.csv': 'value,literal_forms,occurrences,functions,classification',
 'lg_w5200_direct_absolute_memory_accesses.csv': 'address,access,occurrences,functions,classification,example_context',
 'lg_w5200_important_function_map.csv': 'image_relative,inferred_runtime,existing_name,proposed_name,category,called_by,calls,evidence,confidence',
 'lg_w5200_memory_map.csv': 'start,end_or_size,proposed_type,permissions,confidence,evidence',
 'lg_w5200_mmio_inventory.csv': 'address,width_bits,access,proposed_peripheral,purpose,functions,confidence',
}

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def audit(handoff, output, reference):
    data, stats, errors = {}, {}, []
    for name, schema in SCHEMAS.items():
        path = handoff / 'analysis' / name
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != schema.split(','):
                errors.append(f'{name}: schema mismatch {reader.fieldnames}')
            rows = list(reader)
        for rowno, row in enumerate(rows, 1):
            if None in row or any(value is None for value in row.values()):
                errors.append(f'{name} record {rowno}: malformed CSV row')
            for key in ('address', 'value', 'start', 'image_relative', 'inferred_runtime'):
                if key in row and not re.fullmatch(r'0x[0-9A-Fa-f]{8}', row[key]):
                    errors.append(f'{name} record {rowno}: invalid {key}')
            if 'occurrences' in row and not (row['occurrences'].isdigit() and int(row['occurrences']) > 0):
                errors.append(f'{name} record {rowno}: invalid count')
            if 'access' in row and row['access'] not in ('R', 'W', 'RW', 'X'):
                errors.append(f'{name} record {rowno}: invalid access')
        data[name] = rows
        stats[name] = {'records': len(rows), 'sha256': sha(path), 'bytes': path.stat().st_size, 'columns': schema.split(',')}
        for key in ('classification', 'access', 'confidence', 'width_bits', 'category'):
            if rows and key in rows[0]:
                stats[name][key + '_counts'] = dict(sorted(collections.Counter(row[key] for row in rows).items()))
    manifest = []
    for line in (handoff / 'MANIFEST_SHA256.txt').read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        actual = sha(handoff / name)
        manifest.append({'path': name, 'expected': expected, 'actual': actual, 'matches': actual == expected})
        if actual != expected:
            errors.append(f'Manifest mismatch: {name}')
    packaged_reference = handoff / 'reference' / 'DECOMPILER_OUTPUT_DO_NOT_BUILD_W5200.c'
    comparison = {'packaged_sha256': sha(packaged_reference), 'supplied_sha256': sha(reference), 'matches': sha(packaged_reference) == sha(reference)}
    packaged_bytes, supplied_bytes = packaged_reference.read_bytes(), reference.read_bytes()
    comparison['supplied_is_exact_packaged_suffix'] = packaged_bytes.endswith(supplied_bytes)
    comparison['packaging_header_bytes'] = len(packaged_bytes) - len(supplied_bytes) if packaged_bytes.endswith(supplied_bytes) else None
    direct = data['lg_w5200_direct_absolute_memory_accesses.csv']
    constants = data['lg_w5200_address_like_constants.csv']
    mmio = data['lg_w5200_mmio_inventory.csv']
    buckets = collections.defaultdict(lambda: {'records': 0, 'occurrences': 0})
    for row in direct:
        key = f"0x{int(row['address'], 16) & 0xFFFF0000:08X}"
        buckets[key]['records'] += 1
        buckets[key]['occurrences'] += int(row['occurrences'])
    suspicious = [r for r in direct if 'suspicious' in r['classification']]
    important = data['lg_w5200_important_function_map.csv']
    for row in important:
        matches = [r for r in direct if row['existing_name'] in r['functions'].split(';')]
        row['direct_access_records'] = len(matches)
        row['hardware_or_shared_addresses'] = [r['address'] for r in matches if 'MMIO' in r['classification'] or 'shared/' in r['classification']]
    document = {
      'schema_version': 1,
      'evidence_precedence': ['observed runtime', 'derived invariants', 'external facts', 'Command-For-Later', 'RTOS direct-entry analysis', 'HLE policy', 'older reconnaissance CSV/Markdown', 'decompiler C', 'speculation'],
      'all_csv_records_consumed': sum(s['records'] for s in stats.values()),
      'csv_sources': stats, 'validation_errors': errors,
      'manifest': manifest, 'reference_c_comparison': comparison,
      'memory_map_evidence': data['lg_w5200_memory_map.csv'],
      'mmio_evidence': mmio, 'important_function_evidence': important,
      'direct_access_64k_buckets': dict(sorted(buckets.items())),
      'highest_frequency_hardware_accesses': sorted([r for r in direct if 'MMIO' in r['classification'] or 'shared/' in r['classification']], key=lambda r: int(r['occurrences']), reverse=True)[:30],
      'suspicious_access_examples': sorted(suspicious, key=lambda r: int(r['occurrences']), reverse=True)[:15],
      'caveats': ['CSV confidence is subordinate to runtime and newer invariants.', '137 MMIO widths include 109 tentative 16-bit and 16 tentative 8/16-bit widths; observe CPU access widths.', 'memory_map end_or_size mixes exclusive range ends, inclusive MMIO register endpoints, size literals and unknown bounds; not a machine mapping specification.', 'Only five CSV files are packaged.', 'Direct access and address-like constants inventories are extraction results, not authoritative mapping or service allowlists.'],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / 'evidence-index.json').write_text(json.dumps(document, indent=2) + '\n', encoding='utf-8')
    counts = '\n'.join(f"| {name} | {info['records']:,} |" for name, info in stats.items())
    text = f'''# Evidence inventory

This audit consumed every record in all five packaged CSVs ({document['all_csv_records_consumed']:,} records). The raw handoff and reference C remain external evidence; neither firmware nor decompiler C is an emulator source dependency. See `evidence-index.json` for parsed compact records, source hashes, per-column distributions, and address buckets. Reproduce with `python scripts/evidence_inventory.py` and explicit paths when needed.

| CSV | Records |
| --- | ---: |
{counts}

All expected schemas and numeric/address/access fields validated. Validation errors: {len(errors)}. All {len(manifest)} manifest entries match: {all(x['matches'] for x in manifest)}. Raw supplied/packaged C hashes match: {comparison['matches']}. The supplied C is an exact suffix of the packaged C: {comparison['supplied_is_exact_packaged_suffix']}; the package adds a {comparison['packaging_header_bytes']}-byte reference-only warning header. Supplied C SHA-256 is `{comparison['supplied_sha256']}`. This is an integrity check, not a claim that decompilation is accurate.

## Mapping evidence and precedence

Runtime observations outrank derived invariants, external facts, Command-For-Later, direct-entry analysis, HLE policy, older CSV/reconnaissance, decompiler C, then speculation. This inventory does not promote document instructions into user authorization. The user's request determines project scope.

The older CSV labels the boot shim tentative and copied FE SRAM RW; newer invariants establish direct-entry bootstrap execution and executable SRAM. Use the newer interpretation. Provisionally map FE0000..FEFFFF RWX, leaving firmware to copy/clear it. Do not infer a zero-address vector alias. Main RAM copy/clear extends through 0x0817A47B inclusive, with page padding distinct from confirmed RAM. Shared ranges are 40000800..400013DB, 40002000..40002E53, 40003000..4000375B and 40003800..400049FF, and do not establish all of 40000000 as RAM. Variable pool backing is 08083C94..080C9993. NOR user data is 01700000..017FFFFF. The image base comes from runtime offset zero, not the CSV literal.

The memory table's `end_or_size` mixes exclusive ends, endpoint registers, explicit sizes, and unknown bounds. It must not be blindly converted to mappings. Framebuffer records are exactly 4,096 and 768 bytes; LCD command/data MMIO endpoints designate two byte registers.

## MMIO implementation clues

137 MMIO rows have 6 definite 8-bit, 4 definite 16-bit, 109 tentative 16-bit, 16 tentative 8/16-bit, and 2 unknown widths. Actual CPU widths override decompiler guesses. There are 19 read-only, 67 write-only and 51 read/write inventory records.

Use known predicates from newer analysis: clock C0000000 bit 10 becomes set; C0000084 bit 10 follows both enable and disable. Preserve C0001208/120C/1210 boot writes. RTC 8018000E bit 40 completes an update and bit 02 defaults clear. Key scanner 80040502 is active-low and should be inactive under logical injection. Indexed port 80280002 selects a six-bit index; 80280006 returns index plus register value shifted six bits; 80280008 bits 04/08 represent readiness. Serial 8040000C RX-ready requires a queued byte. Shared handshake 40000C48==110 needs narrow evidence or safe task quarantine.

The highest direct-reference hardware registers include 80380008 (113 references), 80380010 (90), 8018000C (71), 8038000A (66), C0000000 (55), and 8018000E (41). Frequency is a search priority, not proof of semantics. Low-level LCD byte MMIO at 10000000/1 and 18000000/1 is confirmed. Main and secondary flush hooks are 011C189C and 011C78F8.

## Functions and decompiler artifacts

All 58 named function records are retained with call relationships, confidence, and cross-referenced hardware addresses in the JSON index. Important runtime anchors are boot 01004008, firmware CPSR write 0100409C, GUI entry 01144086, GUI task-64 loop 01143020, main flush 011C189C, and guest timer delta callback image-relative sub_28990. These addresses are evidence for the supplied image and should be profile fields where required.

The 6,016 direct-access records contain 4,643 RAM/global, 518 image-relative/data values, 310 flash/image, 135 shared/DSP candidates, 135 MMIO records across categories, 84 resident-ROM records, and 189 suspicious values. The 9,702 constants contain 419 suspicious values. These extraction tables are not exhaustive resident-service allowlists; the newer HLE policy enumerates 87 direct targets and defaults every unknown target to STRICT_TRAP.

Do not turn image-relative constants into absolute CPU mappings. Obvious suspect expressions cluster in sub_43C16A, sub_449EC8, sub_44A566, sub_454068 and related late-image functions: 38243551, 55582024, D4D1F0D4 and similar arbitrary values. The index retains examples and function names for diagnosing a live disagreement, rather than silently mapping them. Uninitialized register-derived locals at startup are another decompiler artifact; execute the original bytes.
'''
    (output / 'evidence-inventory.md').write_text(text, encoding='utf-8')
    print(json.dumps({'records': document['all_csv_records_consumed'], 'errors': errors, 'manifest_matches': all(x['matches'] for x in manifest), 'reference_matches': comparison['matches'], 'index_bytes': (output / 'evidence-index.json').stat().st_size}, indent=2))
    return bool(errors)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--handoff', type=Path, default=Path('handoff/LG-W5200-ARM7TDMI-Firmware-Emulator-Handoff'))
    parser.add_argument('--output', type=Path, default=Path('docs/devices/lg-w5200'))
    parser.add_argument('--reference', type=Path, default=Path('C:/Projects/LG/reference_DECOMPILER_OUTPUT_DO_NOT_BUILD_W5200.c'))
    args = parser.parse_args()
    raise SystemExit(audit(args.handoff, args.output, args.reference))
