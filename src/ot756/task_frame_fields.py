"""Compatibility entry for passive frame fields; geometry is fixture-only.

The original getter/retry/formatting remains native. Register ownership and
clock validation are shared with task_header_fields, without a task whitelist.
"""
POLICY='ot756-task2001-native-frame-fields-from-existing-clock-v1'
H30,H38,H40=0x06006030,0x06006038,0x06006040
READS={0x15538:H38,0x1553A:H30,0x1553C:H40,0x1553E:H38}
STACK,SIZE,ENTRY=0x0314FA78,0x3E8,0x03CC6E75
SP,LR=STACK+SIZE-0x50,0x1D303
CALLBACK_SP=STACK+SIZE-0x68
ORIGINS={SP:((0xC,LR),(0x24,0x03CB1B27),(0x3C,0x03CC6EB5),(0x44,0x03B80EF3)),
         CALLBACK_SP:((0xC,LR),(0x24,0x1C521),(0x4C,0x03CCC8B1),
                   (0x54,0x03CC6EB9),(0x5C,0x03B80EF3))}
CALLBACK_CODE=((0x1C3BC,0x31C),(0x03CCC89C,0x20),(0x03CCAB4C,0x10))
CODE=((0x15528,0x98),(0x1D2F8,0x50),(0x03CCAA8C,0x10),
      (0x03CB1B00,0x2C),(0x03CC6E74,0x48),(0x03B849DC,0x10),(0x03B83CB4,4))



def owns_site(machine,address):
    from . import task_header_fields
    return task_header_fields.owns_site(machine,address)


def read(machine,address,width):
    from . import task_header_fields
    return task_header_fields.read(machine,address,width)
