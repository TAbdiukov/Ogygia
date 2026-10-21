"""OT756 GIF import identities and the native 32-bit descriptor ABI.

Recovered from the external image identified by firmware.IMAGE_SHA256.
Names below are assigned only where original consumers prove the operation;
unused ROM imports retain None. These constants grant no task/caller permission.
The descriptor matches the old giflib4 layout; the explicit error pointer is
an observed vendor ABI, not evidence that the firmware uses modern giflib5.
"""
from types import MappingProxyType

# Consecutive original Thumb interworking veneers, with exact literal targets.
# Each veneer is BX PC; ARM ORR LR,#1; LDR IP,literal; BX IP.
THUMB_BRIDGES = MappingProxyType(dict(zip(
    range(0x03C01584,0x03C016B5,0x10),
    (0x04000600,0x040006C4,0x0400070C,0x04000878,
     0x04000D60,0x04000DB8,0x04000ED4,0x04000F94,
     0x040010A0,0x040012E0,0x040013C0,0x04001498,
     0x040015A0,0x040016B0,0x0400193C,0x04001BA4,
     0x04001BF8,0x04001C18,0x04001C20,0x04001CBC))))
ARM_IMPORT_SITES = MappingProxyType({site+12:target for site,target in THUMB_BRIDGES.items()})
ROM_APIS = MappingProxyType({
    0x04000600:None,0x040006C4:None,0x0400070C:None,
    0x04000878:'DGifCloseFile',
    0x04000D60:'DGifGetCode',0x04000DB8:'DGifGetCodeNext',
    0x04000ED4:'DGifGetExtension',0x04000F94:'DGifGetExtensionNext',
    0x040010A0:'DGifGetImageDesc',0x040012E0:None,
    0x040013C0:'DGifGetLine',0x04001498:None,
    0x040015A0:'DGifGetRecordType',0x040016B0:None,
    0x0400193C:'DGifOpen',0x04001BA4:None,
    0x04001BF8:'FreeMapObject',0x04001C18:None,
    0x04001C20:None,0x04001CBC:None})
API_TARGETS = MappingProxyType({name:target for target,name in ROM_APIS.items() if name is not None})
# Veneers plus their literal pool [C016C4,C01714).
IMPORT_CODE_SPAN = (0x03C01584,0xC01584,0x190)

GIF_FILE_SIZE = 0x3C
GIF_FILE = MappingProxyType(dict(
    width=0x00,height=0x04,color_resolution=0x08,background=0x0C,
    global_map=0x10,image_count=0x14,image_left=0x18,image_top=0x1C,
    image_width=0x20,image_height=0x24,interlace=0x28,local_map=0x2C,
    saved_images=0x30,user_data=0x34,private=0x38))
COLOR_MAP_SIZE = 0x0C
COLOR_MAP = MappingProxyType(dict(color_count=0,bits_per_pixel=4,colors=8))
COLOR_STRIDE = 3
RECORD_IMAGE,RECORD_EXTENSION,RECORD_TERMINATE = 2,3,4
GIF_ERROR,GIF_OK = 0,1
ERROR_CODES = MappingProxyType({
    101:'OPEN_FAILED',102:'READ_FAILED',103:'NOT_GIF_FILE',
    104:'NO_SCRN_DSCR',105:'NO_IMAG_DSCR',106:'NO_COLOR_MAP',
    107:'WRONG_RECORD',108:'DATA_TOO_BIG',109:'NOT_ENOUGH_MEM',
    110:'CLOSE_FAILED',111:'NOT_READABLE',112:'IMAGE_DEFECT',113:'EOF_TOO_SOON'})

# Real guest functions. Allocation: r0=u32(POOL_WORD), r1=0, r2=byte count,
# r3=ordinary writable pointer output; return status0, output guest-written.
# Free takes r0=the actual native allocation; both execute guest bookkeeping.
NATIVE_ALLOCATE = 0x03B7BA21
NATIVE_FREE = 0x03B7B8B5
POOL_WORD = 0x031698B8
ALLOCATE_CODE_SPAN = (0x03B7BA20,0xB7BA20,0x14)
FREE_CODE_SPAN = (0x03B7B804,0xB7B804,0xC2)
# Existing observed callback, an evidence anchor rather than a service whitelist.
READ_CALLBACK = 0x03B756D9
READ_CODE_SPAN = (0x03B756D8,0xB756D8,0xBC)
# First open's copied entry and callsite; ABI arguments are r0=userData,
# r1=InputFunc, r2=error word*. r3 is opaque (089 happened to contain32).
OPEN_COPIED_ENTRY = 0x11F50
OPEN_CALLER = 0x16780
OPEN_RETURN = 0x16785
