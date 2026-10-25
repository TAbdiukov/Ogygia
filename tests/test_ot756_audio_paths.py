"""New audio capture cannot overwrite an input or the selected NOR file."""
import os

import pytest

from ot756.cli import validate_paths


@pytest.mark.parametrize('protected', ('firmware', 'nvram', 'config', 'host_config'))
def test_capture_name_rejects_each_protected_input_before_writing(tmp_path, protected):
    output = tmp_path/'output'
    output.mkdir()
    capture = output/'audio.wav'
    capture.write_bytes(b'protected input contents')
    paths = dict(firmware=tmp_path/'phone.bin', nvram=tmp_path/'phone.nv',
                 config=tmp_path/'profile.json', host_config=tmp_path/'host.json')
    paths[protected] = capture
    with pytest.raises(ValueError, match='generated output aliases'):
        validate_paths(output=output, **paths)
    assert capture.read_bytes() == b'protected input contents'
    assert sorted(p.name for p in output.iterdir()) == ['audio.wav']


def test_capture_hardlink_cannot_overwrite_custom_nvram(tmp_path):
    output = tmp_path/'output'
    output.mkdir()
    nvram = tmp_path/'custom.nv'
    nvram.write_bytes(b'committed storage')
    os.link(nvram, output/'audio.wav')
    with pytest.raises(ValueError, match='generated output aliases'):
        validate_paths(tmp_path/'phone.bin', output, nvram)
    assert nvram.read_bytes() == (output/'audio.wav').read_bytes() == b'committed storage'
