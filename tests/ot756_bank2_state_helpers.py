"""Project only a proven unused bank2 from a historical controlled archive."""


def legacy_bank2_projection(machine,manifest):
    from ot756_sound_state_helpers import legacy_sound_projection
    legacy_sound_projection(machine,manifest)
    timer=machine.board.timers;irq=machine.board.interrupts
    assert (timer.bank2_ticks,timer.bank2_status,timer.bank2_programs)==(0,0,{})
    assert not machine.board.requested_clock_mask&0x20
    assert not timer.configuration.get(0x06009200,0)&0x4800
    assert 23 not in irq.owners and not irq.causes&(1<<23)
    assert machine.read(0x03163D8C,7)==bytes(7)
    nodes=manifest['graph']['nodes']
    attrs=next(n for n in nodes if n.get('cls')=='ot756.timers.Timers')['attrs']
    if 'bank2_ticks'not in attrs:
        assert not {'bank2_status','bank2_programs'}&set(attrs)
        return
    assert (attrs['bank2_ticks'],attrs['bank2_status'])==(0,0)
    index=attrs['bank2_programs']['ref'];node=nodes[index]
    assert node==dict(kind='dict',path=[['attr','board'],['attr','timers'],['attr','bank2_programs']],items=[])
    for key in ('bank2_ticks','bank2_status','bank2_programs'):del attrs[key]
    del nodes[index]
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:
                assert value['ref']!=index
                if value['ref']>index:value['ref']-=1
            else:
                for child in value.values():renumber(child)
        elif type(value)is list:
            for child in value:renumber(child)
    renumber(manifest['graph'])
