"""Explicit test-only predecessor projection; no live owner is rewritten."""
from copy import deepcopy

NATIVE='power_native_before'
S0_PATH=[['attr','board'],['attr','source0_timer'],['attr','handler']]
COPY_PATH=[['attr','board'],['attr','source0_sample'],['attr','owner'],['key','source0_handler']]


def before_source0_power_variants(machine):
    from ot756 import state
    from ot756_board_request_state_helpers import before_board_request_variants
    current=state.configuration(machine);previous=state._before_source0_power_configuration(current)
    variants=before_board_request_variants(machine)
    if previous==current:return variants
    assert variants[-1]==previous
    return variants[:-1]


def project_power_graph(graph):
    """The ordinary false/false fixtures need neither address's power stamp."""
    projected=[]
    for node in graph['nodes']:
        if node.get('kind')!='dict' or node.get('path')not in(S0_PATH,COPY_PATH):continue
        values=dict(node['items'])
        if NATIVE not in values:continue
        legacy,native,flag=values['power_before'],values[NATIVE],values['flag_before']
        assert type(legacy)is int and 0<=legacy<=255 and type(native)is int and 0<=native<=255
        old=bool(legacy&15 and legacy>>4!=1 and flag!=1)
        new=native>>4>=2 and flag!=1
        assert not old and not new,'Legacy projection requires equivalent inactive power paths'
        projected.append(node)
    for node in projected:node['items']=[pair for pair in node['items']if pair[0]!=NATIVE]


def legacy_source0_power_projection(machine,manifest):
    from ot756_jpeg_state_helpers import legacy_jpeg_projection
    # Only encoded fixture metadata changes. The real current source retains
    # its captured native byte and continues to validate under its own policy.
    project_power_graph(manifest['graph'])
    legacy_jpeg_projection(machine,manifest)


def legacy_power_expected(snapshot):
    """Expected old graph differs solely by the deliberately omitted byte."""
    result=deepcopy(snapshot)
    assert type(result[2])is dict and set(result[2])=={'root','nodes'}
    project_power_graph(result[2])
    return result
