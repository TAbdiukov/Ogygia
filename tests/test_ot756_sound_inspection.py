"""Original NOR chain reconstruction; no guest execution or audio playback."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys

import pytest

from ot756.sound_inspection import (_Volume,InspectionError,inspect_image,
                                    export_files,summary)
from ot756.sound_formats import decode
from test_ot756_machine import firmware  # noqa:F401


EXPECTED={
    0x800005EF:(150064,'acd65e5e5a7c2dbe166bf0182e57babfc1d5649888649047ab5189d390141a45'),
    0x80000612:(17366,'1c5aa84d5a875d86ee6a921169f4bd408763d3b633a330ab49ed588a987e4b89'),
    0x80000616:(27582,'301314798817b4ba91f4c1be22906a4bfbeb35c1aeac8994856f5a4ee3b83f4b'),
}


@pytest.fixture
def raw(firmware):
    return firmware.read_bytes()


def member(files,fid=0x800005EF):
    return next(row for row in files if row['file_id']==fid)


@pytest.mark.parametrize('fid',EXPECTED)
def test_three_named_files_follow_complete_live_chains_and_true_file_lengths(raw,fid):
    files=inspect_image(raw);row=member(files,fid);size,digest=EXPECTED[fid]
    assert row['issue'] is None and row['size']==len(row['payload'])==size
    assert sha256(row['payload']).hexdigest()==digest
    assert row['payload'][:4]==b'RIFF' and row['payload'][8:12]==b'WAVE'
    assert struct.unpack_from('<I',row['payload'],4)[0]+8==size
    assert decode(row['payload']).format=='WAVE PCM'
    assert len(row['chain'])>1
    # The native file metadata alone removes final 32-byte allocation padding.
    assert size<=sum(p['units']*32 for p in row['chain'])<size+32


def test_raw_carve_has_identical_first_window_but_not_the_reconstructed_body(raw):
    row=member(inspect_image(raw));carve=raw[0x8C0B8:0x8C0B8+row['size']]
    assert row['payload'][:2048]==carve[:2048]
    assert row['payload'][2048:4096]!=carve[2048:4096]
    assert b'/TMP/CLOCKANIM' in carve
    assert b'/TMP/CLOCKANIM' not in row['payload']


def test_complete_directory_reconstruction_is_read_only_and_identifies_long_midi(raw,firmware):
    before=sha256(raw).hexdigest();files=inspect_image(raw)
    assert len(files)==36 and len({r['file_id']for r in files})==36
    assert all(row['issue'] is None for row in files)
    for row in files:
        if row['name'].lower().endswith('.mid'):
            assert row['payload'].startswith(b'MThd')
    assert member(files,0x800001EA)['size']==3982
    assert sha256(firmware.read_bytes()).hexdigest()==before


@pytest.mark.parametrize('mutation',['footer-state','duplicate-group','record-extent','header-overlap'])
def test_sector_or_record_corruption_is_rejected(raw,mutation):
    data=bytearray(raw)
    if mutation=='footer-state':data[0x9FFF8]=0xF8
    elif mutation=='duplicate-group':data[0x9FFF9]=3
    elif mutation=='record-extent':struct.pack_into('<H',data,0x80230+4,0xFFFF)
    else:struct.pack_into('<H',data,0x80230+4,4095)
    with pytest.raises(InspectionError):_Volume(bytes(data))


@pytest.mark.parametrize('mutation',['ordinal','units','repeat','disconnected','encoded-kind',
                                    'ambiguous-live','non-live-marker'])
def test_bad_extent_references_never_become_playable_named_files(raw,mutation):
    data=bytearray(raw);head=0xC01D0;table=0xCE338
    if mutation=='ordinal':data[table+1]=255
    elif mutation=='units':struct.pack_into('<H',data,table+2,63)
    elif mutation=='repeat':data[table+6:table+12]=data[table:table+6]
    elif mutation=='disconnected':data[table]=254
    elif mutation=='encoded-kind':data[head+7]=14
    elif mutation=='ambiguous-live':data[0x80228+6]=0x1E
    else:data[head+6]=0x1F
    row=member(_Volume(bytes(data)).files())
    assert row['payload'] is None and row['issue']


def physical(volume,logical,offset):
    _,chain=volume.read(logical)
    for part in chain:
        count=part['units']*32
        if offset<count:return part['payload']+offset
        offset-=count
    raise AssertionError('Fixture logical offset outside proved chain')


@pytest.mark.parametrize('mutation',['size','file-key','data-reference','unbounded-name'])
def test_native_file_metadata_bounds_and_membership_are_not_guessed(raw,mutation):
    volume=_Volume(raw);files=volume.files();index=next(i for i,r in enumerate(files)if r['file_id']==0x800005EF)
    data=bytearray(raw)
    if mutation=='size':struct.pack_into('<I',data,physical(volume,733,index*76),150000)
    elif mutation=='file-key':struct.pack_into('<I',data,physical(volume,733,index*76+12),0x8037FFD9)
    elif mutation=='data-reference':struct.pack_into('<H',data,physical(volume,733,index*76+20),2201)
    else:
        for offset in range(30,76):data[physical(volume,733,index*76+offset)]=65
    if mutation in ('file-key','unbounded-name'):
        with pytest.raises(InspectionError):_Volume(bytes(data)).files()
    else:
        assert member(_Volume(bytes(data)).files())['payload'] is None


def test_public_identity_rejects_wrong_or_mutable_image_before_extract(raw,tmp_path):
    with pytest.raises(ValueError):inspect_image(raw[:-1])
    with pytest.raises(ValueError):inspect_image(bytes(len(raw)))
    with pytest.raises(ValueError):inspect_image(bytearray(raw))
    changed=bytearray(raw);changed[0xCE338]^=1
    with pytest.raises(ValueError):inspect_image(bytes(changed))
    assert not list(tmp_path.iterdir())


def test_export_is_explicit_new_directory_and_cannot_overwrite_inputs(raw,tmp_path):
    files=inspect_image(raw);output=tmp_path/'new-files'
    assert not output.exists()
    export_files(files,output)
    assert len(list(output.iterdir()))==34  # 31 SMF + 3 WAVE; two MP3 stay metadata-only.
    assert (output/'800005ef.wav').read_bytes()==member(files)['payload']
    before={p.name:p.read_bytes()for p in output.iterdir()}
    with pytest.raises(InspectionError):export_files(files,output)
    assert {p.name:p.read_bytes()for p in output.iterdir()}==before


def test_summary_contains_only_metadata_and_no_embedded_file_contents(raw):
    rows=summary(inspect_image(raw))
    json.dumps(rows)
    assert all('payload'not in row and 'chain'not in row for row in rows)
    assert all(row['classification']=='reconstructed logical file' for row in rows)


def test_export_uses_fixed_ids_ignores_native_paths_and_rejects_duplicate_before_writing(tmp_path):
    files=[dict(file_id=7,payload=b'RIFF'+b'\0'*4+b'WAVE',name='../outside.wav')]
    output=tmp_path/'new'
    export_files(files,output)
    assert [p.name for p in output.iterdir()]==['00000007.wav']
    assert not (tmp_path/'outside.wav').exists()
    with pytest.raises(InspectionError):export_files(files*2,tmp_path/'duplicate')
    assert not (tmp_path/'duplicate').exists()


def test_existing_file_output_alias_is_never_opened_or_changed(tmp_path):
    original=tmp_path/'firmware.bin';original.write_bytes(b'protected input')
    with pytest.raises(InspectionError):export_files([],original)
    assert original.read_bytes()==b'protected input'


def test_cli_default_is_metadata_only_and_explicit_input_alias_rejects(firmware,tmp_path):
    script=Path(__file__).resolve().parents[1]/'scripts/inspect_ot756_sound.py'
    original=sha256(firmware.read_bytes()).hexdigest()
    result=subprocess.run([sys.executable,str(script),str(firmware)],cwd=tmp_path,
                          capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert len(json.loads(result.stdout)['files'])==36
    assert not list(tmp_path.iterdir())
    result=subprocess.run([sys.executable,str(script),str(firmware),'--extract',str(firmware)],
                          cwd=tmp_path,capture_output=True,text=True)
    assert result.returncode==1 and 'new output directory' in result.stderr
    assert sha256(firmware.read_bytes()).hexdigest()==original
