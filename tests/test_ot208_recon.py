"""External scanner orchestration must verify evidence, not infer a platform."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'recon_ot208.py'
spec = importlib.util.spec_from_file_location('recon_ot208', SCRIPT)
recon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recon)


@pytest.fixture
def inputs(tmp_path):
    firmware = tmp_path / 'arbitrary.name'
    firmware.write_bytes(b'Synthetic test input, not phone firmware')
    reference = tmp_path / 'reference.c'
    reference.write_text('void synthetic(void) {}\n', encoding='utf-8')
    scanner = tmp_path / 'scanner.py'
    scanner.write_text('''import argparse, csv, hashlib, json, sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--firmware',type=Path);p.add_argument('--c',type=Path)
p.add_argument('--out',type=Path);a=p.parse_args();a.out.mkdir()
manifest={}
for name,path in [('firmware',a.firmware),('decompiler_c',a.c)]:
    manifest[name]={'path':str(path.resolve()),'size':path.stat().st_size,
                    'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
(a.out/'manifest.json').write_text(json.dumps(manifest))
for name in CSV_NAMES:
    with (a.out/name).open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['pattern','width_bytes','count'])
        w.writerow(['HALFWORD_CAST','2','3'])
        w.writerow(['MEMORY_INDEX','','1'])
print(sys.executable)
'''.replace('CSV_NAMES', repr(recon.CSV_FILES)), encoding='utf-8')
    return dict(scanner=scanner, firmware=firmware, c_path=reference)


def test_verified_intake_is_reproducible_and_preserves_inputs(inputs, tmp_path):
    before = {name: path.read_bytes() for name, path in inputs.items()}
    first = recon.run_recon(**inputs, output=tmp_path / 'first')
    second = recon.run_recon(**inputs, output=tmp_path / 'second')
    assert first == second
    assert {name: path.read_bytes() for name, path in inputs.items()} == before
    assert first['confidence']['gui_frame'] == 'UNKNOWN'
    assert first['inventories']['c_absolute_memory_accesses.csv']['rows'] == 2
    assert first['inventories']['c_absolute_memory_accesses.csv']['categories'] == {
        'pattern': {'HALFWORD_CAST': 1, 'MEMORY_INDEX': 1},
        'width_bytes': {'2': 1, 'UNSPECIFIED': 1}}
    assert json.loads((tmp_path / 'first' / 'summary.json').read_text()) == first
    assert sys.executable in (tmp_path / 'first' / 'scanner.stdout.txt').read_text()
    assert (tmp_path / 'first' / 'report.md').is_file()


@pytest.mark.parametrize('replacement', [
    "manifest['firmware']['sha256']='0'*64",
    "manifest['firmware']['size']+=1",
    "manifest['decompiler_c']['path']='wrong-input.c'",
])
def test_manifest_disagreement_never_produces_accepted_summary(inputs, tmp_path, replacement):
    scanner = inputs['scanner']
    text = scanner.read_text()
    scanner.write_text(text.replace("(a.out/'manifest.json').write_text", replacement + "\n(a.out/'manifest.json').write_text"))
    with pytest.raises(recon.ReconError, match='mismatch'):
        recon.run_recon(**inputs, output=tmp_path / 'failed')
    assert not (tmp_path / 'failed' / 'summary.json').exists()


def test_input_mutation_is_rejected_even_when_manifest_was_correct(inputs, tmp_path):
    scanner = inputs['scanner']
    scanner.write_text(scanner.read_text() + "\na.firmware.write_bytes(b'changed')\n")
    with pytest.raises(recon.ReconError, match='Input changed'):
        recon.run_recon(**inputs, output=tmp_path / 'failed')


def test_missing_inventory_and_failed_scanner_are_diagnostic(inputs, tmp_path):
    scanner = inputs['scanner']
    scanner.write_text(scanner.read_text() + "\n(a.out/'binary_strings.csv').unlink()\n")
    with pytest.raises(recon.ReconError, match='Missing scanner inventories'):
        recon.run_recon(**inputs, output=tmp_path / 'missing')
    scanner.write_text('raise SystemExit(7)\n')
    with pytest.raises(recon.ReconError, match='exited 7'):
        recon.run_recon(**inputs, output=tmp_path / 'failed')


def test_source_tree_output_and_inputs_are_rejected_before_execution(inputs, tmp_path):
    with pytest.raises(recon.ReconError, match='output must be outside'):
        recon.run_recon(**inputs, output=recon.REPOSITORY / 'artifacts' / 'bad-intake')
    with pytest.raises(recon.ReconError, match='firmware must be outside'):
        recon.run_recon(**(inputs | {'firmware': SCRIPT}), output=tmp_path / 'bad')


def test_nonempty_output_cannot_reuse_stale_manifest(inputs, tmp_path):
    output = tmp_path / 'existing'
    output.mkdir()
    (output / 'unrelated.txt').write_text('preserve')
    with pytest.raises(recon.ReconError, match='new or empty'):
        recon.run_recon(**inputs, output=output)
    assert (output / 'unrelated.txt').read_text() == 'preserve'
