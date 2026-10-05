"""Identity evidence must reject malformed results and observe the real source."""
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot715.flash_identity import QUERY_WORDS, VIRTUAL_IDENTITY


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return import_module('validate_ot715_imei')


@pytest.mark.parametrize('text,valid', [
    ('990715000000013', True), ('990715000000014', False),
    ('99071500000001', False), ('9907150000000130', False),
    ('99071500000001F', False), ('９９０７１５０００００００１３', False),
])
def test_native_result_requires_decimal_length_and_independent_check_digit(tool, text, valid):
    assert tool.valid_imei(text) is valid


def test_query_evidence_uses_device_words_and_observes_no_guest_memory(tool):
    machine = SimpleNamespace(flash=SimpleNamespace(query_words=dict(QUERY_WORDS)))
    assert tool.query_payload(machine) == VIRTUAL_IDENTITY
    del machine.flash.query_words[0x10A]
    with pytest.raises(KeyError):
        tool.query_payload(machine)


@pytest.mark.parametrize('pointer,length', [(0x02FFFFFF, 1), (0x031FFFFF, 2),
                                          (0x03200000, 1), (0x03A00000, 16)])
def test_invalid_native_buffer_never_reads_a_different_region(tool, pointer, length):
    machine = SimpleNamespace(read=lambda *args: pytest.fail('invalid pointer was read'))
    with pytest.raises(RuntimeError, match='outside established RAM'):
        tool.checked_ram(machine, pointer, length)
