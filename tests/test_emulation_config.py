"""Profile compatibility and the bounded live host settings interface."""
import json
from types import SimpleNamespace
from collections import deque
import pytest
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME
from w5200.config import load_config
from w5200.machine import Machine


def test_new_defaults_and_integer_profile_compatibility(tmp_path):
    config=load_config()
    assert config['display']['scale']=='auto'
    assert config['display']['show_secondary'] is True
    assert config['input']['allow_any'] is False
    assert config['at']['enabled'] is True
    assert config['sim']['operator_name']==DEFAULT_OPERATOR_NAME
    profile=tmp_path/'old-profile.json'
    profile.write_text(json.dumps({'display':{'scale':4}}),encoding='utf8')
    assert load_config(profile)['display']['scale']==4


@pytest.mark.parametrize('value',['auto',1,4,16])
def test_supported_scale_overrides(value):
    assert load_config(overrides=[f'display.scale={json.dumps(value)}'])['display']['scale']==value


@pytest.mark.parametrize('value',[0,-1,17,True,False,1.5,None,'AUTO','4',[],{}])
def test_invalid_scale_has_actionable_error(value):
    with pytest.raises(ValueError,match='display.scale'):
        load_config(overrides=[f'display.scale={json.dumps(value)}'])


@pytest.mark.parametrize('path',['input.allow_any','at.enabled','display.show_secondary'])
def test_boolean_options_do_not_accept_strings_or_numbers(path):
    for value in ('1','"true"'):
        with pytest.raises(ValueError,match=path):
            load_config(overrides=[f'{path}={value}'])


def host_settings_machine():
    # No guest program needed to check host-only settings. The executing native
    # callback represents work that disabling future text must not interrupt.
    m=Machine.__new__(Machine)
    m.config=load_config()
    m.display=SimpleNamespace(config=dict(m.config['display']))
    m.trace=lambda *args,**kwargs:None
    m.text_input=SimpleNamespace(pending=deque([ord('W')]),active=object())
    m.text_input.cancel_pending=m.text_input.pending.clear
    return m


def test_live_settings_update_capture_config_and_cancel_only_unsent_text():
    m=host_settings_machine()
    active=m.text_input.active
    m.set_option('display.show_secondary',False)
    m.set_option('display.scale',3)
    assert m.display.config['show_secondary'] is False
    assert m.config['display']['show_secondary'] is False
    assert m.display.config['scale']==m.config['display']['scale']==3
    m.set_option('input.allow_any',True)
    assert m.text_input.pending
    m.set_option('input.allow_any',False)
    assert not m.text_input.pending
    assert m.text_input.active is active


@pytest.mark.parametrize('path,value',[
    ('display.scale',0),('display.show_secondary',1),
    ('input.allow_any','true'),('at.enabled',None),('memory.ram_base',0),
])
def test_rejected_live_setting_does_not_change_config(path,value):
    m=host_settings_machine()
    before=json.dumps(m.config,sort_keys=True)
    with pytest.raises(ValueError): m.set_option(path,value)
    assert json.dumps(m.config,sort_keys=True)==before


@pytest.mark.parametrize('overrides,flags,expected',[
    ([],[],True),(['at.enabled=false'],[],False),
    (['at.enabled=false'],['--at-console'],True),
    (['at.enabled=true'],['--no-at-console'],False),
])
def test_cli_at_flag_precedence(tmp_path,monkeypatch,overrides,flags,expected):
    from w5200 import cli,session
    seen=[]
    def capture_config(firmware,config,trace,stop_at):
        seen.append(config['at']['enabled'])
        raise ValueError('configuration captured before firmware initialization')
    monkeypatch.setattr(session,'Machine',capture_config)
    args=['external.bif','--output',str(tmp_path/'cli')]+flags
    for value in overrides: args+=['--set',value]
    assert cli.main(args)==1
    assert seen==[expected]


def test_live_at_setting_reaches_transport():
    m=host_settings_machine()
    called=[]
    def apply(value):
        called.append(value)
        m.config['at']['enabled']=value
    m.at=SimpleNamespace(set_io_enabled=apply)
    m.set_option('at.enabled',False)
    m.set_option('at.enabled',True)
    assert called==[False,True]
    assert m.config['at']['enabled'] is True



def test_numpad_default_profile_override_and_live_choice():
    assert load_config()['input']['numpad_arrangement']=='phone'
    cfg=load_config(overrides=['input.numpad_arrangement=original'])
    assert cfg['input']['numpad_arrangement']=='original'
    m=host_settings_machine()
    m.set_option('input.numpad_arrangement','original')
    assert m.config['input']['numpad_arrangement']=='original'
    with pytest.raises(ValueError,match='numpad_arrangement'):
        m.set_option('input.numpad_arrangement','other')
    assert m.config['input']['numpad_arrangement']=='original'
