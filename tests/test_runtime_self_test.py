"""Actual launcher/native decoder smoke, without any firmware or source env."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_source_runtime_self_test_without_pythonpath_or_firmware(tmp_path):
    from ot715.vox_codec import _load_library, ENGINE_POLICY, PACKING
    try:
        _load_library()
    except OSError as error:
        pytest.skip(str(error))
    environment = os.environ.copy()
    for name in ('PYTHONPATH', 'OT715_FIRMWARE', 'W5200_FIRMWARE'):
        environment.pop(name, None)
    process = subprocess.run([sys.executable, str(ROOT/'run.py'), '--runtime-self-test'],
                             cwd=tmp_path, env=environment, text=True,
                             capture_output=True, timeout=60)
    assert process.returncode == 0, process.stdout + process.stderr
    result = json.loads(process.stdout)
    assert result['runtime_self_test'] == 'passed' and result['frozen'] is False
    assert result['python'].startswith('3.15.')
    assert result['python_jit_available'] == sys._jit.is_available()
    assert result['python_jit_enabled'] == sys._jit.is_enabled()
    assert result['python_jit_active'] == result['python_jit_enabled']
    assert result['quanta'] == 12 and result['instructions'] == 1200000
    assert result['copied_bytes'] == 0x100000
    assert result['vox_decoder']['codec'] == 'GSM-HR'
    assert result['vox_decoder']['sample_rate'] == 8000
    assert result['vox_decoder']['sample_count'] == 160
    assert result['vox_decoder']['engine_policy'] == ENGINE_POLICY
    assert result['vox_decoder']['packing'] == PACKING


def test_release_runtime_self_test_rejects_disabled_python_jit():
    environment = os.environ | {'PYTHON_JIT': '0'}
    process = subprocess.run([sys.executable, str(ROOT/'run.py'), '--runtime-self-test',
                              '--require-python-jit'], env=environment, text=True,
                             capture_output=True, timeout=60)
    assert process.returncode == 1, process.stdout + process.stderr
    assert 'The CPython JIT did not execute' in process.stderr
