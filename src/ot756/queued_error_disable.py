"""Original error-handler cancellation of the queued timer, during Source1.

This is a separate caller of the existing copied counter programmer. Firmware
clears its list and executes both STRHs itself. Only the proved root IRQ/error
ancestry is supported; no error is suppressed or pending timer acknowledged.
"""
from .source1_geometry import current_depth

SP, RETURN, SOURCE_SP = 0x3C29C, 0x03B7E175, 0x3C2E8
FRAME_SIZE = 0x5C
FIELD = 'error_return'
CODE = ((0x03B7E138, 0x44), (0x03B6B724, 0x10),
        (0x03B5CC04, 0x70), (0x03B5CD70, 6), (0x03B7EB14, 0x24),
        (0x03B476B4, 0x1A), (0x03B4778C, 8))


def metadata(record):
    return {FIELD: record[FIELD]} if type(record) is dict and FIELD in record else {}


def scalar(counter, record):
    """Retired provenance only; never reopen its IRQ, task or log memory."""
    if (type(record) is not dict or type(record.get(FIELD)) is not int
            or record[FIELD] != RETURN or record.get('operation') != 'write'
            or record.get('sp') != SP or 'irq_depth' in record):
        counter._fail('invalid scalar native error-disable caller')
    return SP


def candidate(machine):
    c = machine.context()
    # A legitimate nested ordinary programmer can have this same numerical SP.
    # The exact original caller distinguishes the two native contracts.
    return c['lr'] == RETURN


def live(counter, clock):
    from .error_log_timestamp import ErrorLogFrameTimestamp, IRQ_HISTORY
    m = counter.machine
    h = clock.handler
    log = getattr(m.board, 'error_log_timestamp', None)
    if (type(h) is not dict or h.get('sp') != SOURCE_SP or 'irq_depth' in h
            or h.get('stack_kind') != 'task' or not current_depth(clock)
            or type(m.board.interrupts.depth) is not int or m.board.interrupts.depth != 1
            or type(log) is not ErrorLogFrameTimestamp or log.machine is not m
            or log.pending is not None or not log.history):
        counter._fail('error-disable lacks its owned root Source1/error logger')
    if not counter._ram(0x5020, 2) or m.read(0x5020, 2) != b'\0\0':
        counter._fail('error-disable requires the actual expired native countdown')
    log._structure()
    r = log.history[-1]
    if (set(r) != IRQ_HISTORY or r['kind'] != 'ring'
            or (r['event'], r['tag'], r['outer_return']) != (0x10, 0xAC20, 0x03B476CD)
            or r['tcb'] != h['tcb'] or r['generation'] != h['generation']
            or r['source1_sp'] != SOURCE_SP or r['source1_depth'] != 1
            or r['completed_entries'] >= m.instruction_entries
            or m.cpu.reg(10) != h['stack_base']):
        counter._fail('error-disable original log/task ancestry changed')
    data = counter.firmware[1]
    for address, size in CODE:
        if m.read(address, size) != data[address-0x03000000:address-0x03000000+size]:
            counter._fail('original native error-disable caller/code changed')
    return h


def frame(counter, clock):
    h = live(counter, clock)
    if not counter._ram(SP, FRAME_SIZE):
        counter._fail('native error-disable frame extent')
    raw = counter.machine.read(SP, FRAME_SIZE)
    word = lambda offset: int.from_bytes(raw[offset:offset+4], 'little')
    saved_r7 = int.from_bytes(h['frame'][8:12], 'little')
    expected = ((4, 0x03169D40), (8, 0x10), (12, RETURN),
                (24, 0x03B5CC61), (32, 0x06004000), (36, 0x03166B1E),
                (40, 0), (44, saved_r7), (48, 0x03B7EB2F),
                (52, saved_r7), (56, 0x03B476CD),
                (60, saved_r7), (64, 0x16ED7), (68, saved_r7), (72, 0x16E57))
    if any(word(offset) != value for offset, value in expected) or raw[76:92] != h['frame']:
        counter._fail('original error-handler/programmer PUSH/return ancestry changed')
    return raw


def context(counter, pc, operation, clock):
    c, cpu = counter.machine.context(), counter.machine.cpu
    if (operation != 'write' or c['pc'] != pc or c['state'] != 'Thumb'
            or c['mode'] != 0x13 or c['sp'] != SP or c['lr'] != RETURN
            or tuple(cpu.reg(i) for i in (0, 1, 2, 3, 4, 5, 6, 7, 8)) !=
               (0x1FFFFFF, 0x03169D40, 0x06006020, 0x06006000,
                0, 0x8000, 0x10, 0xAC20, 0x3C2FC)):
        counter._fail('original error-disable Thumb/SVC/register context changed')
    frame(counter, clock)


def packet_owner(counter, clock, packet):
    scalar(counter, packet)
    live(counter, clock)
    return packet['tcb'] == clock.handler['tcb']
