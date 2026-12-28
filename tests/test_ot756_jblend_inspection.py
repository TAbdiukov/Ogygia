"""Read-only CLI checks against the pinned JBlend metadata."""

from pathlib import Path
import subprocess
import sys

import pytest

from test_ot756_machine import firmware  # noqa: F401


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_ot756_jblend.py'


def inspect(firmware_path, cwd, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(firmware_path), *args],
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
    result = inspect(firmware, tmp_path, class_name, method)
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
    result = inspect(firmware, tmp_path, class_name, method)
    assert result.returncode == 1
    assert result.stdout == ''
    assert diagnostic in result.stderr


def test_cli_rejects_unsupported_firmware(tmp_path):
    image = tmp_path / 'other.bin'
    image.write_bytes(b'other firmware')
    result = inspect(image, tmp_path, 'java.lang.System', 'getProperty')
    assert result.returncode == 1
    assert result.stdout == ''
    assert 'Unsupported OT-756 image' in result.stderr


def test_list_bytecodes_includes_all_preloaded_bodies(firmware, tmp_path):
    result = inspect(firmware, tmp_path, '--list-bytecodes')
    assert result.returncode == 0, result.stderr
    header, *lines = result.stdout.splitlines()
    assert header == 'Class\tMethod\tSignature\tAddress\tLength'
    assert len(lines) == 3099
    assert 'java/lang/Object\ttoString\t()Ljava/lang/String;\t0x0329C0E9\t35' in lines
    assert 'java/lang/String\tindexOf\t(Ljava/lang/String;I)I\t0x02F7F6CC\t7' in lines
    assert all(not line.startswith(('java/lang/System\tarraycopy\t', 'java/io/InputStream\tread\t()I\t'))
               for line in lines)


def test_list_bytecodes_filters_by_class(firmware, tmp_path):
    result = inspect(firmware, tmp_path, '--list-bytecodes', 'java.lang.String', 'indexOf')
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[1:] == [
        'java/lang/String\tindexOf\t(Ljava/lang/String;)I\t0x02F7F6C4\t7',
        'java/lang/String\tindexOf\t(Ljava/lang/String;I)I\t0x02F7F6CC\t7',
    ]


def test_list_bytecodes_can_print_original_copied_bytes(firmware, tmp_path):
    result = inspect(firmware, tmp_path, 'java/lang/Object', '<init>', '--list-bytecodes', '--show-bytes')
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        'Class\tMethod\tSignature\tAddress\tLength\tBytes',
        'java/lang/Object\t<init>\t()V\t0x0329C0E8\t1\tb1',
    ]
