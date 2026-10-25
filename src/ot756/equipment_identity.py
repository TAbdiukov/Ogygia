"""Synthetic equipment identity in the original OT756 packed representation.

This is model input, not recovered factory data or a registered assignment.
The original getter discards the first type/oddness nibble and computes its
own check digit. General NOR-property inputs remain independently selectable.
"""

VIRTUAL_IMEI = '990756000000017'
PACKED_IMEI = bytes.fromhex('9a09570600000071')
