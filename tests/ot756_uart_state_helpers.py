"""Historical fixtures may omit only a proven unused UART controller."""


def legacy_uart_projection(machine,manifest):
    from ot756_bank2_state_helpers import legacy_bank2_projection
    legacy_bank2_projection(machine,manifest)
    from ot756 import state
    from ot756.uart import BASES,COUNTS
    u=machine.board.uart;u.validate_state();q=machine.board.interrupts
    assert all(not p['armed'] and not any(p[k] for k in COUNTS) for p in u.ports)
    assert all(source not in q.owners and not q.causes&(1<<source) for source in range(24,28))
    assert not any(BASES[0]<=key<=BASES[0]+0x20 for key in machine.board.configuration)
    assert BASES[1]+0x20 not in machine.board.configuration
    graph=manifest['graph'];nodes=graph['nodes']
    boards=[n for n in nodes if n.get('cls')=='ot756.board.Board'];assert len(boards)==1
    board=boards[0]['attrs'];path=[['attr','board'],['attr','uart']]
    removed={i for i,n in enumerate(nodes) if n.get('cls')=='ot756.uart.UartChannels'
        or type(n.get('path'))is list and n['path'][:len(path)]==path}
    if 'uart' not in board:
        assert not removed
        return
    state._uart_saved_schema(machine,manifest,old=False)
    a=nodes[board['uart']['ref']]['attrs']
    assert (a['last_ticks'],a['last_epoch'])==(u.last_ticks,u.last_epoch)
    assert len(removed)==12  # controller, tuple, two port dicts, eight dedicated queues
    del board['uart']
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes)) if i not in removed)}
    graph['nodes']=[n for i,n in enumerate(nodes) if i not in removed]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(graph)
