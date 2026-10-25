"""Read-only sound files in the exact external OT756 NOR image.

This is an inspection tool, not a runtime filesystem or sound decoder. The
original reader's 32-byte allocation units, eight-byte headers and six-byte
extent lists are reconstructed; a RIFF signature never authorizes a carve.
Relocation, ambiguous live records and unproved record kinds reject.
"""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import struct

from .firmware import validate_image

SECTOR_SIZE, SECTORS, UNIT = 0x20000, 54, 32
DIRECTORY_BLOCK = 679
SOUND_DIRECTORY = '/UD/SOUND/MELO'


class InspectionError(ValueError):
    pass


class _Volume:
    """Bounded parser; public entry points additionally require exact image ID."""
    def __init__(self, raw):
        if type(raw) is not bytes or len(raw) != 0x1000000:
            raise InspectionError('Immutable complete OT756 image required')
        self.raw = raw
        self.groups = {}
        self.records = defaultdict(list)
        self.headers = defaultdict(list)
        self.skipped = []
        for sector in range(SECTORS):
            base = sector*SECTOR_SIZE
            footer = raw[base+SECTOR_SIZE-8:base+SECTOR_SIZE]
            if footer == b'\xFF'*8:
                continue
            if (footer[0] != 0xF0 or footer[3:6] != b'\xFF'*3
                    or footer[6:] != b'\xF0\xF0' or footer[1] >= SECTORS-1):
                raise InspectionError('Unsupported NOR sector state/relocation/footer')
            group = footer[1]
            if group in self.groups:
                raise InspectionError('Ambiguous physical sector group')
            self.groups[group] = sector
            floor = SECTOR_SIZE-8
            for offset in range(0, SECTOR_SIZE-8, 8):
                if offset+8 > floor:
                    raise InspectionError('Record headers overlap payload storage')
                logical,units,end,flags,kind = struct.unpack_from('<HHHBB',raw,base+offset)
                if flags == 0xFF:
                    break
                if (logical > 2200 or not 0 < units <= end
                        or end*UNIT > SECTOR_SIZE-8):
                    raise InspectionError('Invalid NOR record extent/reference')
                start = base+SECTOR_SIZE-8-end*UNIT
                floor = min(floor,start-base)
                if offset+8 > floor:
                    raise InspectionError('Record payload overlaps its header table')
                row = dict(group=group,sector=sector,header=base+offset,
                           logical=logical,units=units,end=end,flags=flags,
                           kind=kind,payload=start)
                self.records[group].append(row)
                if flags == 0x1E and kind in (8,12,14):
                    self.headers[logical].append(row)
                elif flags != 0x1E:
                    # Odd flags are skipped by the original live-fragment
                    # scanner. Other even classes are retained/staged records;
                    # this tool does not invent their precise lifecycle names.
                    self.skipped.append(dict(header=base+offset,logical=logical,
                        flags=flags,kind=kind,classification=(
                            'non-live marker' if flags & 1 else 'other record class')))
            else:
                raise InspectionError('Missing NOR record-header terminator')
        if set(self.groups) != set(range(SECTORS-1)):
            raise InspectionError('Disconnected or incomplete sector-group map')

    def read(self, logical):
        if type(logical) is not int or not 0 <= logical <= 2200:
            raise InspectionError('Invalid logical record reference')
        choices = self.headers.get(logical,())
        if len(choices) != 1:
            raise InspectionError('Disconnected or ambiguous live logical record')
        row = choices[0]
        data = self.raw[row['payload']:row['payload']+row['units']*UNIT]
        if row['kind'] == 8:
            return data,[dict(row)]
        if row['kind'] != 12:
            raise InspectionError('Unsupported encoded logical record kind')
        chunks=[];chain=[]
        for offset in range(0,len(data)-5,6):
            group,ordinal,units,opaque = struct.unpack_from('<BBHH',data,offset)
            if units == 0xFFFF:
                break
            if group not in self.groups or not ordinal or not units:
                raise InspectionError('Disconnected or invalid extent-list reference')
            candidates=[item for item in self.records[group]
                        if (item['logical'],item['flags'],item['kind']) == (logical,0x1E,0)]
            if ordinal > len(candidates):
                raise InspectionError('Extent ordinal has no live fragment')
            fragment = candidates[ordinal-1]
            if fragment['units'] != units:
                raise InspectionError('Extent-list/native-fragment length differs')
            if any(item['header']==fragment['header'] for item in chain):
                raise InspectionError('Repeated extent-list fragment')
            part=self.raw[fragment['payload']:fragment['payload']+units*UNIT]
            chunks.append(part)
            chain.append(dict(fragment,ordinal=ordinal,opaque=opaque))
            if sum(map(len,chunks)) > 1<<20:
                raise InspectionError('Logical file inspection bound exceeded')
        # Original 14E84..14E8E also stops when fewer than six table bytes
        # remain. A full table need not contain a separate FFFF terminator.
        return b''.join(chunks),chain

    def files(self):
        directories,_ = self.read(DIRECTORY_BLOCK)
        matches=[]
        for offset in range(0,len(directories)-91,92):
            row=directories[offset:offset+92]
            name=row[30:].split(b'\0',1)[0]
            if name == SOUND_DIRECTORY.encode():
                matches.append(row)
        if len(matches)!=1:
            raise InspectionError('Missing or ambiguous original sound directory')
        directory=matches[0]
        table_id=struct.unpack_from('<H',directory)[0]
        count=struct.unpack_from('<H',directory,26)[0]
        key=struct.unpack_from('<I',directory,12)[0]
        table,_=self.read(table_id)
        if not 0<count<=1000 or count*76>len(table):
            raise InspectionError('Sound directory exceeds its file-table extent')
        files=[];seen=set()
        for index in range(count):
            row=table[index*76:(index+1)*76]
            size,_,file_id,file_key=struct.unpack_from('<4I',row)
            logical=struct.unpack_from('<H',row,20)[0]
            name_bytes=row[30:].split(b'\0',1)[0]
            if (b'\0' not in row[30:] or not name_bytes
                    or file_id in (0,0xFFFFFFFF) or file_id in seen
                    or file_key & 0xFFFF0000 != key or not 0<size<=1<<20):
                raise InspectionError('Disconnected/duplicate/invalid sound-file metadata')
            seen.add(file_id)
            try:name=name_bytes.decode('utf-8')
            except UnicodeError as error:
                raise InspectionError('Invalid native UTF-8 filename') from error
            if '/' in name or '\\' in name or name in ('.','..'):
                raise InspectionError('Unsafe native filename')
            try:
                payload,chain=self.read(logical)
                if not size<=len(payload)<size+UNIT:
                    raise InspectionError('Declared file size differs from allocation chain')
                payload=payload[:size]  # Actual native file length, not an audio trim.
                issue=None
            except InspectionError as error:
                payload=None;chain=[];issue=str(error)
            files.append(dict(file_id=file_id,name=name,size=size,logical=logical,
                              payload=payload,chain=chain,issue=issue))
        return files


def inspect_image(raw):
    """Return named-file metadata/payloads; no writes, playback or guest calls."""
    if type(raw) is not bytes:
        raise InspectionError('Immutable external firmware bytes required')
    validate_image(raw)
    volume=_Volume(raw)
    return volume.files()


def export_files(files, directory):
    """Explicit export into a new directory; never replace existing inputs."""
    directory=Path(directory)
    if directory.exists():
        raise InspectionError('Extraction requires a new output directory')
    selected=[];seen=set()
    for row in files:
        payload=row['payload']
        if payload is None:continue
        file_id=row['file_id']
        if (type(payload) is not bytes or type(file_id) is not int
                or not 0<=file_id<=0xFFFFFFFF or file_id in seen):
            raise InspectionError('Invalid or duplicate export metadata')
        seen.add(file_id)
        suffix=container_suffix(payload)
        if suffix is not None:selected.append((file_id,suffix,payload))
    directory.mkdir(parents=True,exist_ok=False)
    for file_id,suffix,payload in selected:
        target=directory/(f"{file_id:08x}"+suffix)
        with target.open('xb') as stream:
            stream.write(payload)


def container_suffix(payload):
    """Header identification only; decoder support/validity is separate."""
    if payload[:4]==b'MThd':return '.mid'
    if payload[:4]==b'RIFF' and payload[8:12]==b'WAVE':return '.wav'
    return None


def summary(files):
    return [dict(file_id=row['file_id'],name=row['name'],bytes=row['size'],
                 logical=row['logical'],classification=(
                     'reconstructed logical file' if row['payload'] is not None else 'incomplete'),
                 sha256=None if row['payload'] is None else sha256(row['payload']).hexdigest(),
                 container_suffix=None if row['payload'] is None else container_suffix(row['payload']),
                 fragments=len(row['chain']),issue=row['issue']) for row in files]
