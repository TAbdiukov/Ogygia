"""Pure archive edge grammar; no machine construction or firmware required."""
from copy import deepcopy

import pytest

from ot756.state import _encoded_reference_counts


@pytest.mark.parametrize('nodes,expected', (
    ([{'attrs': {'a': {'ref': 2}, 'b': [{'ref': 2}, {'ref': 0}]}}], {0: 1, 2: 2}),
    ([{'items': [[{'ref': 4}, {'ref': 4}], {'key': {'ref': 4}}]}], {4: 3}),
    ([{'items': [{'ref': -1}, {'ref': 1 << 80}]}], {-1: 1, 1 << 80: 1}),
    ([{'items': [{'ref': True}, {'ref': False}, {'ref': 1.0}, {'ref': '1'}, {'ref': None}]}], {}),
    ([{'attrs': {'ref': {'ref': 3}}}], {}),
    ([{'attrs': {'ref': 0, 'other': {'ref': 2}}, 'items': [{'ref': 9}]}], {2: 1}),
    ([{'attrs': None, 'items': [{'ref': 9}]}], {}),
    ([{'items': ({'ref': 2},)}, {'items': {'ref': 3}}, {'items': [{'ref': 3}]}], {3: 2}),
    ([{'attrs': {'data': {'blob': 'blobs/x.bin', 'mutable': False}}}], {}),
))
def test_encoded_edge_multiplicity_and_exact_type_grammar_preserve_input(nodes, expected):
    before = deepcopy(nodes)
    result = _encoded_reference_counts(nodes)
    assert dict(result) == expected
    assert result[999] == 0
    assert nodes == before


def test_each_call_recounts_its_own_graph_without_retaining_an_alias_cache():
    nodes = [{'items': [{'ref': 2}]}]
    first = _encoded_reference_counts(nodes)
    nodes[0]['items'].append({'ref': 2})
    second = _encoded_reference_counts(nodes)
    assert first[2] == 1 and second[2] == 2
