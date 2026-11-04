"""Read-only private ownership check; never manufacture a native stop."""
from .virtual_wt_stop_cycle import VirtualWTStopCycle

ABSENT = ('_pre', '_request', '_invalid', '_clear', '_control_stop', '_vbi_stop',
          '_native_clear', '_deadline', '_last_tick', '_am_before', '_register_queue_before',
          '_am_cursor', '_am_slot', '_shutdown_enqueue', '_shutdown_dequeue_store', '_shutdown_dequeue')
FALSE = ('_saw_store', '_tick_done', '_hisr_done', '_task_done', '_end_store', '_native_state2')
ZERO = ('_event', '_completed', '_stage')
EMPTY = ('_inputs', '_shutdown_stores')


def genuinely_unissued(owner):
    """Include pre-admission/store state omitted by the public WT snapshot."""
    missing = object()
    return (type(owner) is VirtualWTStopCycle and type(getattr(owner, 'enabled', None)) is bool
            and all(getattr(owner, key, missing) is None for key in ABSENT)
            and all(getattr(owner, key, missing) is False for key in FALSE)
            and all(type(getattr(owner, key, missing)) is int and getattr(owner, key) == 0 for key in ZERO)
            and all(type(getattr(owner, key, missing)) is list and getattr(owner, key) == [] for key in EMPTY))
