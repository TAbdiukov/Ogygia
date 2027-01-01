"""Static gateway/handset evidence; no DNS, sockets or live probes."""
from .wap_gateway import format_gateway
from .wap_udp import endpoint


# Native KK188451 WSP/compiled-WML runs are documented in the OT-715 WAP
# transport findings and startup validation. False is reserved for verified
# handset incompatibility; a site-specific HTTP error does not establish it.
OT715_COMPATIBILITY = {
    '176.103.221.33:9201': True,
    '91.216.248.124:9201': True,
    '62.84.172.85:9201': True,
}


def ot715_compatibility(gateway):
    """Return True, False or None from retained endpoint evidence only."""
    try:
        _, (host, port) = endpoint(gateway, True)
    except ValueError:
        return None
    return OT715_COMPATIBILITY.get(format_gateway(host, port))


def ot715_compatibility_label(compatible):
    if compatible is True:
        return 'Compatible with OT-715'
    if compatible is False:
        return 'Incompatible with OT-715'
    return 'OT-715 compatibility unverified'
