"""Caller access for implemented OT-311 HLE services, independent of their ABI.

All callers are allowed unless an explicit, evidenced denial matches. This
policy does not implement a service or supply unknown library values.
"""
from dataclasses import dataclass

from phoneemu.errors import Trap


def _text(value, name):
    if type(value) is not str or not value.strip():
        raise ValueError(f'OT311 HLE {name} must be a nonempty string')


def _caller(value):
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
        raise ValueError('OT311 HLE caller must be an unsigned 32-bit identity')


@dataclass(frozen=True, slots=True)
class HLEAccessDenial:
    """An exact service/caller block with its reviewed reason and evidence."""

    service: str
    caller: int
    reason: str
    evidence: str

    def __post_init__(self):
        _text(self.service, 'service')
        _caller(self.caller)
        _text(self.reason, 'denial reason')
        _text(self.evidence, 'denial evidence')

    def snapshot(self):
        return dict(service=self.service, caller=self.caller,
                    reason=self.reason, evidence=self.evidence)


@dataclass(frozen=True, slots=True)
class HLEAccessPolicy:
    """An immutable blacklist; an empty blacklist allows every valid caller."""

    denials: tuple[HLEAccessDenial, ...] = ()

    def __post_init__(self):
        if type(self.denials) is not tuple or any(
                type(entry) is not HLEAccessDenial for entry in self.denials):
            raise ValueError('OT311 HLE denials must be a tuple of HLEAccessDenial entries')
        keys = [(entry.service, entry.caller) for entry in self.denials]
        if len(set(keys)) != len(keys):
            raise ValueError('OT311 HLE denial service/caller pairs must be unique')
        object.__setattr__(self, 'denials', tuple(sorted(
            self.denials, key=lambda entry: (entry.service, entry.caller))))

    def require(self, service, caller):
        """Allow by default, or diagnose an exact evidenced denial.

        Service availability and ABI/argument validation belong to the service
        implementation. An unfamiliar service name or caller is not a denial.
        """
        try:
            _text(service, 'service')
            _caller(caller)
        except ValueError as error:
            raise Trap(str(error)) from error
        for entry in self.denials:
            if entry.service == service and entry.caller == caller:
                raise Trap(f'OT311 HLE access denied: service={service!r}, '
                           f'caller={caller:#010x}; {entry.reason}; evidence={entry.evidence}')

    def snapshot(self):
        """Return detached, ordered metadata without a caller/service registry."""
        return dict(version=1, default='allow',
                    denials=[entry.snapshot() for entry in self.denials])


HLE_ACCESS = HLEAccessPolicy()


def require_hle_access(service, caller, *, policy=None):
    """Apply the global empty-by-default blacklist, or an explicit policy."""
    if policy is None:
        policy = HLE_ACCESS
    if type(policy) is not HLEAccessPolicy:
        raise ValueError('OT311 HLE access requires an HLEAccessPolicy')
    policy.require(service, caller)
