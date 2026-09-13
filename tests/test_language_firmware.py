"""Original GUI/settings/save/reboot regression with an external runtime image."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]

def test_original_language_confirmation_and_saved_english_reboot(tmp_path):
    firmware=os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    def run(name,extra=()):
        output=tmp_path/name
        output.mkdir()
        args=[sys.executable,str(ROOT/'scripts/validate_language_ui.py'),firmware,
              '--output',str(output),*map(str,extra)]
        with (output/'process.txt').open('w',encoding='utf-8') as log:
            completed=subprocess.run(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=100)
        result=json.loads((output/'validation.json').read_text(encoding='utf-8'))
        assert completed.returncode==0,result
        assert result['error'] is None and result['language']==result['language_mirror']==1
        cleanup=result['audio_cleanup']
        assert cleanup['accepted']==cleanup['completed'] and cleanup['active'] is None
        assert not result['audio']['errors']
        assert (output/'final.png').is_file()
        return output,result
    saved,changed=run('change')
    assert changed['callbacks']['completed_key_callbacks']==16
    assert changed['audio_cleanup']['accepted']>=2
    assert any(row['accepted']['score_tracks']==[1] for row in changed['audio_cleanup']['transactions'])
    before=(saved/'ram-before-confirm.bin').read_bytes()
    assert before[0x1325BA]==0
    original=(saved/'phone.nv').read_bytes()
    restored,reboot=run('reboot',('--nvram',saved/'phone.nv','--check-saved'))
    assert reboot['callbacks']['completed_key_callbacks']==4
    assert (saved/'phone.nv').read_bytes()==original
