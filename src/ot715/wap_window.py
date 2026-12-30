"""OT-715 Internet controls over the shared WAP window controller."""

from phoneemu.wap_gateway import (gateway_preference_path as preference_path,
                                  load_gateway_preferences as load_gateway,
                                  save_gateway_preferences as save_gateway)
from phoneemu.wap_window import GatewayProbe, WindowInternet as SharedWindowInternet
from .wap_udp import WapUdp


def gateway_preference_path():
    return preference_path('alcatel-ot715')


class WindowInternet(SharedWindowInternet):
    def __init__(self, machine, ui, output, preferences, *, gateway=None, allow_nonloopback=False):
        super().__init__(machine, ui, output, preferences, transport_type=WapUdp,
                         gateway=gateway, allow_nonloopback=allow_nonloopback)
