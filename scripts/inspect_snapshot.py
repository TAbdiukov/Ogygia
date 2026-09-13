from pathlib import Path
import json,argparse
from capstone import *
p=argparse.ArgumentParser();p.add_argument('snapshot');p.add_argument('--address',type=lambda x:int(x,0));p.add_argument('--size',type=lambda x:int(x,0),default=96);a=p.parse_args()
s=json.loads(Path(a.snapshot).read_text());c=s['cpu'];pc=a.address or c['registers'][15];b=Path(s['firmware_path']).read_bytes();base=int.from_bytes(b[:4],'little');offset=pc-base+(8 if int.from_bytes(b[4:8],'little')-base==len(b)-8 else 0)
if 0xFE0000<=pc<0xFF0000:
 b=(Path(a.snapshot).parent/'ram-00fe0000.bin').read_bytes();offset=pc-0xFE0000
print('REGS', {f'r{i}':hex(v) for i,v in enumerate(c['registers'])}, 'CPSR',hex(c['cpsr']))
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB if c['cpsr']&32 else CS_MODE_ARM)
for i in md.disasm(b[offset:offset+a.size],pc):print(f'{i.address:08x}: {i.mnemonic} {i.op_str}')
print('LAST BLOCKS',[(hex(x),z) for x,z in s['recent_blocks'][-15:]])
