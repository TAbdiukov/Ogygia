"""Explicit virtual wired-headset edges through the native EINT0 transport.

This controls a pending interrupt status bit, not an electrical pin measurement.
The guest performs its own AUX callback, timer, ADC classification and UI work.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


STATUS, MASK, MASK_CLEAR, MASK_SET, ACK = (0x80020100 + n for n in (0, 4, 8, 12, 16))
CONFIG, CALLBACK_TABLE, CALLBACK, AUX_STATE = 0x80020120, 0x1011C, 0x081855E5, 0x10684
LOGICAL_SOURCE, MAP_ROM, MAP_RAM = 11, 0x0822DA74, 0xE5D8
SW_POINTER, SW_RECORD, DEFERRED_ACTIVE, UNMASK_PC = 0x10118, 0x10164, 0x1013C, 0x08188526
WINDOWS = ((0x080DD204, 0xB8), (0x080DD0C8, 0x13C), (0x081855E4, 0xAC),
           (0x080DD070, 0x58), (0x081884E0, 0x50))
CLASSIFICATION = 'DELIBERATE VIRTUAL wired-headset event; physical pins, timing and sound UNKNOWN'


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 virtual headset: ' + detail)


def _uint(value, maximum=0xFFFFFFFF):
    return type(value) is int and 0 <= value <= maximum


class VirtualHeadset:
    def __init__(self, image, *, memory_read, eint_snapshot, native_irq_line,
                 set_irq_level, device_clock, enabled=False):
        if type(image) is not bytes or len(image) != 0x400000 or sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual headset requires the verified external unlocked image')
        if type(enabled) is not bool:
            raise ValueError('Virtual headset capability must be boolean')
        callbacks = (memory_read, eint_snapshot, native_irq_line, set_irq_level, device_clock)
        if any(not callable(value) for value in callbacks):
            raise ValueError('Virtual headset requires explicit native transport callbacks')
        self._image = image
        self._read, self._eint, self._irq_line, self._set_irq, self._clock = callbacks
        self.enabled = enabled
        self._requested_connected = self._virtual_connected = self._baseline = None
        self._actions, self._events = [], []
        self._action_cursor = 0
        self._pending_event = None
        self._irq_asserted = False
        self._published_line = None
        self._last_device_tick = None

    def _tick(self):
        tick = self._clock()
        _guard(_uint(tick, 0xFFFFFFFFFFFFFFFF)
               and (self._last_device_tick is None or tick >= self._last_device_tick),
               'device clock is invalid or moved behind retained host/device actions')
        return tick

    def _inverse_map(self):
        table = self._image[MAP_ROM - 0x08000000:MAP_ROM - 0x08000000 + 32]
        _guard(len(table) == 32 and set(table) == set(range(32)), 'native interrupt map is not a permutation')
        inverse = bytearray(32)
        for hardware, logical in enumerate(table):
            inverse[logical] = hardware
        return bytes(inverse)

    def _controls(self):
        state = self._eint()
        _guard(type(state) is dict and _uint(state.get('levels'))
               and _uint(state.get('mask'), 0xFF) and state.get('mask_known_mask') == 0xFF,
               'explicit configured status and complete native EINT mask are required')
        config = state.get('config')
        _guard(type(config) is dict and _uint(config.get(CONFIG), 0x8FFF)
               and not config[CONFIG] & ~0x8FFF, 'native EINT0 control contains unknown/reserved bits')
        return state, config[CONFIG]

    def _valid_source(self, source):
        keys = {'callback', 'logical_source', 'hardware_line', 'aux_state', 'configuration', 'mask',
                'configured_other_status', 'native_map_sha256', 'native_code_sha256',
                'software_handle', 'software_allow', 'software_delay', 'software_delay_address', 'deferred_active'}
        inverse = self._inverse_map()
        hashes = [sha256(self._image[a - 0x08000000:a - 0x08000000 + n]).hexdigest() for a, n in WINDOWS]
        return (type(source) is dict and set(source) == keys
                and all(type(source[k]) is int for k in keys - {'native_map_sha256', 'native_code_sha256'})
                and source['callback'] == CALLBACK and source['logical_source'] == LOGICAL_SOURCE
                and source['hardware_line'] == inverse[LOGICAL_SOURCE] and source['aux_state'] in (0, 1)
                and _uint(source['configuration'], 0x8FFF) and not source['configuration'] & ~0x8FFF
                and _uint(source['mask'], 0xFF) and _uint(source['configured_other_status'])
                and not source['configured_other_status'] & 1
                and _uint(source['software_handle'], 0xFF) and source['software_allow'] in (0, 1)
                and _uint(source['software_delay'], 0xFF) and source['deferred_active'] in (0, 1)
                and 0 < source['software_delay_address'] < source['software_delay_address'] + 8 <= 0x100000
                and source['native_map_sha256'] == sha256(inverse).hexdigest()
                and type(source['native_code_sha256']) is list and source['native_code_sha256'] == hashes)

    def _source(self):
        line = self._irq_line(LOGICAL_SOURCE)
        if line is None:
            return None  # A selected cold action waits for native registration.
        inverse = self._inverse_map()
        _guard(_uint(line, 31) and line == inverse[LOGICAL_SOURCE]
               and self._read(MAP_RAM, 32) == inverse, 'native logical-to-hardware mapping changed')
        callback = self._read(CALLBACK_TABLE, 4)
        if callback == bytes(4) and self._baseline is None:
            return None
        _guard(callback == CALLBACK.to_bytes(4, 'little'), 'EINT0 no longer owns the native AUX callback')
        code_hashes = []
        for address, size in WINDOWS:
            code = self._image[address - 0x08000000:address - 0x08000000 + size]
            _guard(self._read(address, size) == code, 'native EINT/AUX transport code changed')
            code_hashes.append(sha256(code).hexdigest())
        state, config = self._controls()
        aux = self._read(AUX_STATE, 1)
        _guard(type(aux) is bytes and aux in (b'\0', b'\1'), 'native AUX polarity state is unknown')
        pointer = self._read(SW_POINTER, 4)
        _guard(type(pointer) is bytes and len(pointer) == 4, 'native debounce table pointer is unavailable')
        pointer = int.from_bytes(pointer, 'little')
        _guard(0 < pointer < pointer + 8 <= 0x100000, 'native debounce table is outside ordinary memory')
        record, delay, active = self._read(SW_RECORD, 3), self._read(pointer, 1), self._read(DEFERRED_ACTIVE, 4)
        _guard(type(record) is bytes and len(record) == 3 and record[1] in (0, 1) and record[2] == 0
               and type(delay) is bytes and len(delay) == 1 and type(active) is bytes and len(active) == 4
               and int.from_bytes(active, 'little') in (0, 1), 'native debounce/deferred source is invalid')
        return dict(callback=CALLBACK, logical_source=LOGICAL_SOURCE, hardware_line=line,
                    aux_state=aux[0], configuration=config, mask=state['mask'],
                    configured_other_status=state['levels'] & ~1,
                    native_map_sha256=sha256(inverse).hexdigest(), native_code_sha256=code_hashes,
                    software_handle=record[0], software_allow=record[1], software_delay=delay[0],
                    software_delay_address=pointer, deferred_active=int.from_bytes(active, 'little'))

    def set_connected(self, connected):
        """Record host intent; native service decides when an edge can be latched."""
        if type(connected) is not bool:
            raise ValueError('Virtual headset connection must be a boolean')
        if not self.enabled:
            raise ValueError('Virtual headset capability is disabled by the selected policy')
        tick = self._tick()
        self._actions.append(dict(ordinal=len(self._actions) + 1, connected=connected,
                                  device_tick=tick, processed_tick=None, event_ordinal=None))
        self._requested_connected, self._last_device_tick = connected, tick
        return len(self._actions)

    def _publish(self, source, tick):
        active = (self._pending_event is not None and self._events[self._pending_event]['pending_status']
                  and not source['mask'] & 1
                  and bool(source['configuration'] & 0x8000))
        if active == self._irq_asserted:
            return False
        line = source['hardware_line']
        # Integration owns OR-ing any other future EINT sources on this line.
        self._set_irq(line, active)
        event = self._events[self._pending_event] if self._pending_event is not None else self._events[-1]
        event['irq_levels'].append(dict(device_tick=tick, hardware_line=line, asserted=active,
                                        mask=source['mask'], configuration=source['configuration']))
        self._irq_asserted, self._published_line = active, line
        return True

    def _complete_native(self, source, tick):
        if self._pending_event is None:
            return False
        event = self._events[self._pending_event]
        if (not event['acknowledgements'] or source['deferred_active'] != 0
                or source['aux_state'] != int(event['connected'])
                or bool(source['configuration'] & 0x800) != event['connected']):
            return False
        first = event['source']
        _guard(first['software_allow'] == 1 or first['software_delay'] == 0 or len(event['qualifications']) == 2,
               'native AUX completion cannot skip the observed software debounce qualification')
        event['native_completion'] = dict(device_tick=tick, source=deepcopy(source))
        event['pending_status'] = False
        self._pending_event = None
        return True

    def service(self):
        if not self.enabled or not self._actions or self._pending_event is None and self._action_cursor == len(self._actions):
            return False
        source = self._source()
        if source is None:
            return False
        tick = self._tick()
        if self._baseline is None:
            _guard(source['aux_state'] == 0 and not source['configuration'] & 0x800 and source['deferred_active'] == 0,
                   'first selection requires the actual native absent AUX baseline')
            self._baseline = dict(source, device_tick=tick)
            self._virtual_connected = False
        changed = self._complete_native(source, tick)
        if self._pending_event is None:
            # INTACK may precede the rest of a callback. Never synthesize its
            # AUX state or polarity changes to make another edge eligible.
            last = self._events[-1] if self._events else None
            ready = (last is None or last['native_completion'] is not None and source['deferred_active'] == 0
                     and source['aux_state'] == int(last['connected'])
                     and bool(source['configuration'] & 0x800) == last['connected'])
            if ready:
                while self._action_cursor < len(self._actions):
                    action = self._actions[self._action_cursor]
                    action['processed_tick'] = tick
                    self._action_cursor += 1
                    changed = True
                    if action['connected'] == self._virtual_connected:
                        continue  # Selecting absent or repeating a value adds no edge.
                    event = dict(ordinal=len(self._events) + 1, action_ordinal=action['ordinal'],
                                 connected=action['connected'], queued_tick=action['device_tick'],
                                 latched_tick=tick, source=deepcopy(source), irq_levels=[], acknowledgement=None,
                                 acknowledgements=[], pending_status=True, native_completion=None,
                                 qualifications=[dict(kind='host-edge', device_tick=tick, pc=None, source=deepcopy(source))])
                    self._events.append(event)
                    action['event_ordinal'] = event['ordinal']
                    self._pending_event = len(self._events) - 1
                    self._virtual_connected = action['connected']
                    break
        changed = self._publish(source, tick) or changed
        self._last_device_tick = tick
        return changed

    def read_override(self, address, width):
        if not self.enabled or not self._actions or address != STATUS:
            return None
        _guard(type(address) is int and type(width) is int and width == 4,
               'selected EINT status requires its original word access')
        state, _ = self._controls()
        pending = self._pending_event is not None and self._events[self._pending_event]['pending_status']
        return (state['levels'] & ~1) | int(pending)

    def observe_eint_write(self, address, width, value, *, pc):
        """Observe only an already accepted native EINT control write."""
        if not self.enabled or not self._actions or address not in (MASK, MASK_CLEAR, MASK_SET, ACK):
            return False
        _guard(type(address) is int and type(width) is int and width == 4
               and _uint(value, 0xFF) and _uint(pc), 'accepted EINT write metadata is invalid')
        if address == ACK and value & 1 and self._pending_event is not None:
            source = self._source()
            _guard(source is not None, 'pending event lost its registered native source before ACK')
            tick = self._tick()
            event = self._events[self._pending_event]
            receipt = dict(address=address, width=width, value=value, pc=pc,
                           device_tick=tick, source=deepcopy(source))
            event['acknowledgements'].append(receipt)
            event['acknowledgement'] = receipt
            event['pending_status'] = False
            self._complete_native(source, tick)
            self._publish(source, tick)
            self._last_device_tick = tick
        if address == MASK_CLEAR and value & 1 and self._pending_event is not None:
            # EINT_HISR clears its deferred flag immediately before its final
            # unmask. That store may be our first observation that the actual
            # callback has finished; it is not another debounce qualification.
            source, tick = self._source(), self._tick()
            if source is not None and self._complete_native(source, tick):
                self._last_device_tick = tick
        if address == MASK_CLEAR and value & 1 and self._pending_event is not None:
            event = self._events[self._pending_event]
            if not event['pending_status']:
                source, tick = self._source(), self._tick()
                first, acknowledgements = event['source'], event['acknowledgements']
                _guard(source is not None and type(pc) is int and pc == UNMASK_PC
                       and event['connected'] is True and len(event['qualifications']) == 1
                       and acknowledgements and tick > acknowledgements[-1]['device_tick']
                       and first['aux_state'] == source['aux_state'] == 0
                       and not first['configuration'] & 0x800 and not source['configuration'] & 0x800
                       and first['software_allow'] == 0 and first['software_delay'] == source['software_delay'] == 50
                       and source['software_allow'] == 1 and source['deferred_active'] == 0
                       and source['software_handle'] == first['software_handle']
                       and source['software_delay_address'] == first['software_delay_address']
                       and acknowledgements[-1]['source']['mask'] & 1 and not source['mask'] & 1,
                       'only the actual first native debounce timer unmask may requalify the held plug')
                event['qualifications'].append(dict(kind='native-debounce-unmask', device_tick=tick,
                                                     pc=pc, source=deepcopy(source)))
                event['pending_status'] = True
                self._last_device_tick = tick
        self.service()
        return True

    def snapshot(self):
        return dict(enabled=self.enabled, active=bool(self._actions), classification=CLASSIFICATION,
                    firmware_sha256=UNLOCKED_IMAGE_SHA256, requested_connected=self._requested_connected,
                    virtual_connected=self._virtual_connected, native_absent_baseline=deepcopy(self._baseline),
                    host_actions=deepcopy(self._actions), events=deepcopy(self._events),
                    action_cursor=self._action_cursor, pending_event_ordinal=None if self._pending_event is None
                    else self._pending_event + 1, irq_asserted=self._irq_asserted,
                    published_hardware_line=self._published_line, last_device_tick=self._last_device_tick,
                    status_scope='only controlled pending bit0; other configured status bits preserved',
                    native_effects='AUX callback/timer/ADC/UI remain firmware work; no sample or sound supplied')

    def validate_state(self):
        def valid(ok, detail):
            if not ok:
                raise ValueError('Invalid virtual headset state: ' + detail)
        valid(type(self._image) is bytes and len(self._image) == 0x400000
              and sha256(self._image).hexdigest() == UNLOCKED_IMAGE_SHA256, 'external image resource')
        valid(type(self.enabled) is bool and type(self._irq_asserted) is bool
              and type(self._actions) is list and type(self._events) is list
              and _uint(self._action_cursor, len(self._actions)), 'field types/cursor')
        valid(self._pending_event is None or type(self._pending_event) is int
              and 0 <= self._pending_event < len(self._events), 'pending event type/bounds')
        valid(self.enabled or not self._actions, 'disabled capability cannot contain selected actions')
        if not self._actions:
            valid(self._requested_connected is self._virtual_connected is self._baseline is None
                  and not self._actions and not self._events and self._action_cursor == 0
                  and self._pending_event is self._published_line is self._last_device_tick is None
                  and not self._irq_asserted, 'inactive owner must be pristine')
            return
        valid(bool(self._actions) and type(self._requested_connected) is bool
              and _uint(self._last_device_tick, 0xFFFFFFFFFFFFFFFF), 'selected host action/clock')
        last_tick = 0
        for index, action in enumerate(self._actions):
            valid(type(action) is dict and set(action) == {'ordinal', 'connected', 'device_tick', 'processed_tick', 'event_ordinal'}
                  and type(action['ordinal']) is int and action['ordinal'] == index + 1
                  and type(action['connected']) is bool and _uint(action['device_tick'], self._last_device_tick)
                  and action['device_tick'] >= last_tick, 'ordered host action')
            valid((index < self._action_cursor and _uint(action['processed_tick'], self._last_device_tick)
                   and action['processed_tick'] >= action['device_tick'])
                  or (index >= self._action_cursor and action['processed_tick'] is action['event_ordinal'] is None),
                  'processed action prefix')
            valid(action['event_ordinal'] is None or type(action['event_ordinal']) is int
                  and 1 <= action['event_ordinal'] <= len(self._events), 'action event ordinal')
            last_tick = action['device_tick']
        valid(self._requested_connected == self._actions[-1]['connected'], 'latest host selection')
        if self._baseline is None:
            valid(self._virtual_connected is None and not self._events and self._action_cursor == 0
                  and self._pending_event is self._published_line is None and not self._irq_asserted,
                  'unregistered action cannot contain native progress')
            return
        valid(type(self._baseline) is dict and 'device_tick' in self._baseline
              and self._valid_source({k: v for k, v in self._baseline.items() if k != 'device_tick'})
              and self._baseline.get('aux_state') == 0 and self._baseline['deferred_active'] == 0
              and not self._baseline['configuration'] & 0x800
              and _uint(self._baseline.get('device_tick'), self._last_device_tick), 'native absent baseline')
        connected, previous_action, last_latch = False, 0, self._baseline['device_tick']
        last_publication, publication_tick = False, 0
        replay_connected, replay_event = False, 0
        for action in self._actions[:self._action_cursor]:
            if action['event_ordinal'] is None:
                valid(action['connected'] == replay_connected, 'a processed edge cannot lose its event')
            else:
                replay_event += 1
                valid(action['event_ordinal'] == replay_event and action['connected'] != replay_connected,
                      'processed edges retain exact ordered event ownership')
                replay_connected = action['connected']
        valid(replay_event == len(self._events), 'unowned event receipt')
        for index, event in enumerate(self._events):
            valid(type(event) is dict and set(event) == {'ordinal', 'action_ordinal', 'connected', 'queued_tick',
                  'latched_tick', 'source', 'irq_levels', 'acknowledgement', 'acknowledgements',
                  'qualifications', 'pending_status', 'native_completion'}
                  and type(event['ordinal']) is int and event['ordinal'] == index + 1
                  and type(event['connected']) is bool and event['connected'] != connected
                  and _uint(event['action_ordinal'], self._action_cursor) and event['action_ordinal'] > previous_action
                  and _uint(event['latched_tick'], self._last_device_tick) and event['latched_tick'] >= last_latch,
                  'ordered alternating edge')
            action = self._actions[event['action_ordinal'] - 1]
            valid(action['event_ordinal'] == index + 1 and action['connected'] == event['connected']
                  and action['device_tick'] == event['queued_tick'] and action['processed_tick'] == event['latched_tick'],
                  'edge/action ownership')
            source = event['source']
            valid(self._valid_source(source)
                  and source.get('aux_state') == int(connected)
                  and bool(source.get('configuration', 0) & 0x800) == connected, 'native edge source')
            qualifications = event['qualifications']
            valid(type(qualifications) is list and 1 <= len(qualifications) <= 2
                  and type(event['pending_status']) is bool, 'status qualification shape')
            for number, qualification in enumerate(qualifications):
                valid(type(qualification) is dict and set(qualification) == {'kind', 'device_tick', 'pc', 'source'}
                      and _uint(qualification['device_tick'], self._last_device_tick)
                      and self._valid_source(qualification['source']), 'status qualification source')
                if number == 0:
                    valid(qualification['kind'] == 'host-edge' and qualification['pc'] is None
                          and qualification['device_tick'] == event['latched_tick']
                          and qualification['source'] == source, 'initial host-edge qualification')
                else:
                    selected = qualification['source']
                    valid(qualification['kind'] == 'native-debounce-unmask'
                          and type(qualification['pc']) is int and qualification['pc'] == UNMASK_PC
                          and event['connected'] is True and selected['aux_state'] == source['aux_state'] == 0
                          and not selected['configuration'] & 0x800 and not source['configuration'] & 0x800
                          and source['software_allow'] == 0 and source['software_delay'] == selected['software_delay'] == 50
                          and selected['software_allow'] == 1 and selected['deferred_active'] == 0
                          and selected['software_handle'] == source['software_handle']
                          and selected['software_delay_address'] == source['software_delay_address']
                          and not selected['mask'] & 1, 'actual native debounce requalification')
            valid(type(event['irq_levels']) is list, 'IRQ publication history')
            for publication in event['irq_levels']:
                valid(type(publication) is dict and set(publication) == {'device_tick', 'hardware_line', 'asserted', 'mask', 'configuration'}
                      and type(publication['asserted']) is bool and publication['hardware_line'] == source['hardware_line']
                      and _uint(publication['device_tick'], self._last_device_tick)
                      and publication['device_tick'] >= max(event['latched_tick'], publication_tick)
                      and publication['asserted'] != last_publication
                      and _uint(publication['mask'], 0xFF)
                      and _uint(publication['configuration'], 0x8FFF)
                      and not publication['configuration'] & ~0x8FFF
                      and (not publication['asserted'] or not publication['mask'] & 1
                           and publication['configuration'] & 0x8000), 'IRQ publication')
                last_publication, publication_tick = publication['asserted'], publication['device_tick']
            acknowledgements = event['acknowledgements']
            valid(type(acknowledgements) is list and event['acknowledgement'] ==
                  (acknowledgements[-1] if acknowledgements else None), 'all native ACK receipts retained')
            ack_tick = event['latched_tick']
            for ack in acknowledgements:
                valid(type(ack) is dict and set(ack) == {'address', 'width', 'value', 'pc', 'device_tick', 'source'}
                      and ack['address'] == ACK and ack['width'] == 4 and _uint(ack['value'], 0xFF) and ack['value'] & 1
                      and _uint(ack['pc']) and _uint(ack['device_tick'], self._last_device_tick)
                      and ack['device_tick'] >= ack_tick
                      and self._valid_source(ack['source']), 'actual ACK receipt')
                ack_tick = ack['device_tick']
            if len(qualifications) == 2:
                valid(any(a['device_tick'] < qualifications[1]['device_tick'] and a['source']['mask'] & 1
                          for a in acknowledgements), 'native requalification must follow an actual masked ACK')
            completion = event['native_completion']
            if completion is None:
                valid(index == len(self._events) - 1 and self._pending_event == index, 'one unfinished stable edge')
            else:
                valid(type(completion) is dict and set(completion) == {'device_tick', 'source'}
                      and self._valid_source(completion['source']) and bool(acknowledgements)
                      and _uint(completion['device_tick'], self._last_device_tick) and completion['device_tick'] >= ack_tick
                      and completion['source']['aux_state'] == int(event['connected'])
                      and completion['source']['deferred_active'] == 0
                      and bool(completion['source']['configuration'] & 0x800) == event['connected']
                      and (source['software_allow'] == 1 or source['software_delay'] == 0 or len(qualifications) == 2)
                      and not event['pending_status'], 'native AUX/polarity completion')
            if event['pending_status']:
                valid(completion is None and (not acknowledgements or qualifications[-1]['device_tick'] > ack_tick),
                      'an ACKed status needs fresh native qualification before assertion')
            connected, previous_action, last_latch = event['connected'], event['action_ordinal'], event['latched_tick']
        valid(self._virtual_connected == connected and type(self._virtual_connected) is bool, 'virtual edge state')
        valid(self._pending_event is None if not self._events or self._events[-1]['native_completion'] is not None
              else self._pending_event == len(self._events) - 1, 'pending pointer')
        valid(not self._irq_asserted or self._pending_event is not None
              and self._events[self._pending_event]['pending_status'], 'ACK withdraws owned IRQ level')
        valid(self._irq_asserted == last_publication, 'latest owned IRQ level')
        published = any(event['irq_levels'] for event in self._events)
        valid(self._published_line == self._inverse_map()[LOGICAL_SOURCE] if published
              else self._published_line is None, 'published mapping')
