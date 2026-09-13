"""Bounds and native-field encoding for the configurable local operator."""
import pytest

from w5200.local_operator import encode_operator_block, validate_operator_name


def test_full_provider_name_survives_the_native_short_field_limit():
    block = encode_operator_block('Kaleidoscope')
    assert len(block) == 92
    assert block[0] == 0
    assert block[1:49] == b'Kaleidoscope'.ljust(48, b'\0')
    assert block[49:60] == b'Kaleidosco\0'
    assert block[60:64] == bytes(4)
    assert block[64:92] == b'Kaleidoscope'.ljust(28, b'\0')


@pytest.mark.parametrize('name', ['A', 'Local SIM', '0123456789ABCDEF', 'Lab! #&+-_'])
def test_name_boundaries_are_terminated_without_overlapping_fields(name):
    block = encode_operator_block(name)
    encoded = name.encode('ascii')
    assert len(block) == 92
    assert block[1:49].split(b'\0', 1)[0] == encoded
    assert block[49:60].split(b'\0', 1)[0] == encoded[:10]
    assert block[60:64] == bytes(4)
    assert block[64:92].split(b'\0', 1)[0] == encoded
    assert block[48] == block[59] == block[91] == 0
    assert validate_operator_name(name) == name


@pytest.mark.parametrize('name', ['', 'X' * 17, '\0', 'New\nLine', 'Tab\t',
                                  '\x1f', '\x7f', 'Réseau', None, b'Local', 1])
def test_invalid_operator_names_have_a_clear_configuration_error(name):
    with pytest.raises(ValueError, match='1 to 16 printable ASCII'):
        encode_operator_block(name)


@pytest.mark.parametrize('name', ['%', '%p', '%c', '100% Offline', '%%'])
def test_native_template_directives_are_rejected_instead_of_interpreted(name):
    with pytest.raises(ValueError, match="cannot contain '%'.*firmware operator formatter"):
        encode_operator_block(name)
