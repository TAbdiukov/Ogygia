# OT-208 HLE caller access

Implemented OT-208 HLE services are available to all callers by default. An
unfamiliar caller, task, stack address or service name does not create a denial.
The global blacklist is initially empty: no actual known-misuse caller has been
identified, and this change invents no blocked caller.

`ot208.hle_access.require_hle_access(service, caller)` applies that rule. The
caller identity must be an integer in `0..FFFFFFFF`; odd Thumb addresses and
zero remain valid identities. Service identifiers are nonempty strings, with
no list of permitted names. Permission does not implement an unknown service
or promise its success. Service dispatch and ABI/argument validation remain
separate responsibilities.

An explicit `HLEAccessPolicy` can contain a tuple of frozen `HLEAccessDenial`
entries. Each entry carries an exact service identifier, caller identity,
reason and evidence reference. Only that service/caller pair is denied; there
is no wildcard or implicit deny-all behavior. Duplicate pairs, mutable/untyped
entries and empty reasons or evidence are rejected. Evidence references must
be reviewed against actual misuse before integration; checking that a string
is present does not establish that its claim is true. Tests use clearly labelled
synthetic denial fixtures only.

`policy.require(service, caller)` returns normally when access is allowed and
raises `phoneemu.errors.Trap` with the reason and evidence when it is denied.
Invalid service/caller identities also raise `Trap`. Invalid policy
configuration or denial entries raise `ValueError`. The exported immutable
`HLE_ACCESS` is the empty default policy. A caller can supply another explicit
policy through `require_hle_access(..., policy=policy)`. Omitting the policy,
or passing `None`, resolves the current global `HLE_ACCESS` at call time. An
already imported gate therefore observes a centrally replaced immutable policy.

`snapshot()` returns detached JSON-compatible metadata with version1,
`default="allow"` and denials sorted by service/caller. It has no mutable
service registry, caller history, counters or hardware state.

This access policy supplies no physical MMIO value, opaque-discard proof,
virtual input, request token or additional input budget. Existing checks on
buffer extents, argument formats, ownership and unsupported hardware behavior
are independent of caller permission. This module contains caller policy only;
service adapters remain responsible for invoking it and implementing their ABI.

## Implemented service integration

The provided-clear SECRO service and virtual NVRAM create/update/read services
all invoke the shared gate. Their old fixed caller-address checks are removed,
including the NVRAM outer-caller list. The native adapter decodes read from the
direction argument, and create/update from the validated writer-frame selector
at `frame+0xA4`. Saved return addresses remain diagnostic provenance. Native
wrapper entry/code fingerprints identify the supported ABI; they do not grant
permission to individual callers.

The selector and frame layout are established by the raw unlocked writer at
`081F60D0` and reader at `081F5E5C`, with byte-span hashes in
[NVRAM evidence](nvram-evidence.md). Supporting reference C routines `1F6138`
and `1F5EC4` describe the same create selector and read/write distinction.
The reference C is not compiled. Regression fixtures independently change all
three caller identities while retaining the argument layout and source data.

Virtual record registry entries and external storage retain any unsigned32-bit
caller identity, including zero. Restoring ownership does not require a
historical caller address. Existing storage format1 remains compatible; record
checksums, transform, path/seed ownership and atomic persistence still apply.
The global access policy is immutable module configuration, not a device
counter or per-caller credit; it adds no mutable save-state resource.

The exact clear SECRO data and finite native transport remain the implemented
operation. This change does not turn the unimplemented hardware cipher into a
general decryption service or relax an in-flight operation's sequencing.

Validation is the firmware-independent
`tests/test_ot208_hle_access.py` contract suite: default access for unseen
callers/new services, exact explicit denials, malformed input rejection,
immutability and stable detached diagnostics. The suite reports37 passed,
zero skipped; both new Python files also compile successfully.

Final integration validation on frozen source `664f84f9`: 253 passed, 1 deselected in 251.02s (0:04:11).
This includes all service/component checks, cold external-storage restore
with unseen caller identities, and the real image from reset through its
first native protected-record create. The source hash check reports no
changes. The genuine-Home capture test was deliberately deselected because
its optional external capture was not configured for this gate.
An earlier broader run passed265 cases and skipped two optional external
inputs (the locked image and a genuine-Home capture);
it also executed native clear provisioning and strict cipher diagnostics.
Skipped checks are not acceptance evidence. Independent read-only review
found no remaining caller-address whitelist on these HLE paths.
