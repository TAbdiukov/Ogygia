"""Read-only CLI checks against the pinned JBlend metadata."""

from pathlib import Path
import subprocess
import sys

import pytest

from test_ot756_machine import firmware  # noqa: F401


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_ot756_jblend.py'


def inspect(firmware_path, class_name, method, cwd):
    return subprocess.run([sys.executable, str(SCRIPT), str(firmware_path), class_name, method],
                          cwd=cwd, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize(('class_name', 'method', 'rows'), [
    ('java.lang.String', 'indexOf', [
        '(I)I\t0x02F12480\tnative Thumb (pointer 0x02F12481)',
        '(II)I\t0x02F12490\tnative Thumb (pointer 0x02F12491)',
        '(Ljava/lang/String;)I\t0x02F7F6C4\tJBlend bytecode',
        '(Ljava/lang/String;I)I\t0x02F7F6CC\tJBlend bytecode',
    ]),
    ('java/lang/System', 'getProperty', [
        '(Ljava/lang/String;)Ljava/lang/String;\t0x02F68F94\tJBlend bytecode',
    ]),
    ('java/lang/Object', 'toString', [
        '()Ljava/lang/String;\t0x0329C0E9\tJBlend bytecode',
    ]),
    ('java.io.InputStream', 'read', [
        '()I\t-\tabstract (no implementation)',
        '([B)I\t0x02F705CC\tJBlend bytecode',
        '([BII)I\t0x02F705D8\tJBlend bytecode',
    ]),
])
def test_cli_reports_each_declared_overload(firmware, tmp_path, class_name, method, rows):
    result = inspect(firmware, class_name, method, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ''
    assert result.stdout.splitlines() == [
        f"{class_name.replace('.', '/')}.{method}", 'Signature\tAddress\tImplementation', *rows,
    ]


@pytest.mark.parametrize(('class_name', 'method', 'diagnostic'), [
    ('java.lang.MissingClass', 'getProperty', "class 'java/lang/MissingClass' was not found"),
    ('java.lang.System', 'read', "No method named 'read' in java/lang/System"),
])
def test_cli_distinguishes_missing_class_and_method(firmware, tmp_path, class_name, method, diagnostic):
    result = inspect(firmware, class_name, method, tmp_path)
    assert result.returncode == 1
    assert result.stdout == ''
    assert diagnostic in result.stderr


def test_cli_rejects_unsupported_firmware(tmp_path):
    image = tmp_path / 'other.bin'
    image.write_bytes(b'other firmware')
    result = inspect(image, 'java.lang.System', 'getProperty', tmp_path)
    assert result.returncode == 1
    assert result.stdout == ''
    assert 'Unsupported OT-756 image' in result.stderr
