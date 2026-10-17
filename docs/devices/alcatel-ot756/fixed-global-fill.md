# Task3003 fixed-global zero fills

The bounded [ownership validator](../../../src/ot756/fixed_global_fill.py)
admits original task3003 constructor and selected-slot zero fills through the
existing [memory-import HLE](rom-library.md). It supplies no allocation,
initialized-module flag, handle, callback or UI result. The missing imported
instructions remain HLE; the surrounding lower-flash code executes normally.

## Constructor and selected-slot contracts

The exact supported external image is identified in [reset evidence](reset-evidence.md).
Native entry C60B8D/profile3003 declares stack[03150A18,03150D38), size320h.
The actual constructor import SP is03150CF0, end−48h. Original PUSH frames and
the C8299C interworking veneer establish the sparse saved-return chain:
ED2239/ECA9AF/C8371B/C60BF9/B80EF3 at S+C/1C/2C/34/3C. Saved register values
and unrelated stack bytes are not ownership inputs.

| Original fill call | Destination and extent | Live phase |
| --- | --- | --- |
|02ED21AE|[032F3664,032F3E0C),7A8h bytes|Module byte032F3650 is0|
|02ED21B8|[032F3E0C,032F3E1C),10h bytes|Same constructor; immediately preceding completed first fill required|
|02ED2254|One38h-byte slot in the35-slot array at032F3664|Module byte is1; native scan's first free bit0 at slot+2B|

All have source0 and the original fill8 bridge ED1C4C→copied10E98/10E9A.
Admission proves exact original/copy bytes, Thumb/SVC/import registers and
return, native initialized TCB/profile/current stack, ordinary bounded globals,
canonical protected execute/NOR ownership and no unfinished bus/repair lease.
The first two fills require R4=module and original R5=02EC09B5. The selected
slot uses its original destination R4 and array-base R5, a shorter live frame
at S+10, and one of six initialized ECA998 caller returns. Selected bit0 must
be clear and each earlier slot's bit0 set; other flag bits and payload are opaque.

The validator does not recreate a filesystem formula or allocator. Existing
RomLibrary prepare/apply reproves the live packet before writing exactly the
bounded zero bytes and completing its established status0 return ABI. Other
registers/flags retain that explicit HLE policy. Original lower instructions
publish the module flag, perform allocation/division and initialize selected
fields afterward. Unknown callers, extents, module phases or ownership stop.

## Validation and closed restored continuation

The first selection, `m4-fixed-global-fill-focused-001`, named a nonexistent
test and failed collection with0 tests/exit4. It is preserved. The corrected
selection `...focused-002` passes **212 tests /0 failure/error/skip**,96.65 pytest
seconds/97.5661741 host seconds, on unchanged fingerprint
`f660c727192fea67663bd46956f1b119125d997b096308468b67933f2dce201b`:
14 new constructor cases,197 existing RomLibrary checks and1 original lower
constructor/interworking case. Controlled native constructor fixtures poison
their own frame/destinations, execute both fills and subsequent native stores,
and include a genuine before-call replacement archive. An explicitly synthetic
busy allocator prerequisite returns its own native result; no host handle is set.

Restored `first-boot-source1-resume-003` then completes the two constructor
fills in native task3003/TCB1B3C. Its RomLibrary journal retains exact zero fills
of7A8h and10h bytes,1976 bytes total. Whole execution remains **FAIL1** at the
next original ED2254 selected-slot fill, PC10E9A/LR02ED2259/SP03150D00,
destination032F3664/count38h. The two constructor calls are observed; that
run does not validate a completed slot allocation. Summary SHA-256:
`0b78a92b61853232cf8e4083cf478e0bb5f8cce453963665a8d6ca447526d814`.

The later selected-slot extension has **23 tests PASS /0 failure/error/skip**
in8.06 pytest seconds/8.8559883 host seconds, unchanged fingerprint
`cb907bf215ddb3be1d3a47e9f5866af59b403c309888a90c51e7462e06497a25`:
9 new [slot cases](../../../tests/test_ot756_fixed_global_slot.py) plus the14
[constructor cases](../../../tests/test_ot756_fixed_global_fill.py). Original
scan/fill/division/field stores execute for first and last slot; rejection and
prepare/apply mutation checks keep the live first-free lease meaningful.
Restored continuation004 then completes that native selected-slot fill,
original division and field stores. It next FAILS exit1 at a separate copy8
import10E8E/LR02ED23ED/SP03150CE8, destination032F3691/source03150D00/count2.
The final import journal has three admitted fills; the two-byte copy has not
been supplied. Summary SHA-256:
`97f50b05df3ba289731fe43c2fde8a992e0ced1edd1db83935413a3a04c03c7e`.
This adds native slot continuation evidence, not an allocator or boot-success
result supplied by the HLE.

Reports remain ignored under artifacts/shared/ot756-port: corrected constructor
report SHA-256 `e0c0f57bb8bb917a620dc65c35de817d73695268304cb6899f43242c70983f89`;
slot report `5daa194a2bd57a2054e5644e814270aac28c18341d0c3eeab1e111ac1a9c851e`.
Completed import history validates scalar accounting without reopening expired
frames or slots. These are selected checks and a diagnostic restored lineage,
not a full regression, fresh cold boot, readiness completion, new LCD surface,
Home, No-SIM or SIM insertion proof. Full-suite/day-wrap validation is pending.

## Reusable native SDK ownership and restored006

The separate [native SDK guard](../../../src/ot756/native_sdk_memory.py)
admits the original ED2254 selected-slot fill and ED23E8 name-copy imports for
one exact immutable native task profile. It verifies the32-entry profile table,
current TCB/R10/stack extent, nearest original BL to the allocator/setter,
initialized module,35-slot geometry and live first-free/allocated-slot bits.
Constructor initialization remains the stricter task3003 contract above.
Decimal two-byte local sources require their initialized terminator; other
setter sources require canonical immutable ROM and native length bounds.
Original allocation, division, field/flag stores and callback registration
remain instructions; only missing memory imports are supplied.

The earlier copy selection preserves its initial **31PASS/2FAIL** result.
Both failures were fixture prerequisites: original caller prefix R2 must be0.
Production guards were unchanged; corrected affected10 PASS plus23 prior
byte-identical checks form the recorded provenance, not33 newly rerun passes.

The reusable SDK selection then passes **41/0FAIL/0SKIP** in13.037 JUnit
seconds/13.8276809 host seconds, unchanged fingerprint
`854ee7cebbc7d825ed66a9e73abb73b4a200eae7fb58a58df07a97e15b9fb61a`:
8 new [SDK checks](../../../tests/test_ot756_native_sdk_memory.py),10 copy,
9 slot and14 constructor cases. It is separate from the earlier selections.

Restored original-reset continuation006 executes task5001's native allocator
and setter route, including two38h slot fills, decimal names and two five-byte
ROM names. The terminal journal has23,563 imports/1,002,951 bytes; those are
cumulative checkpoint-lineage totals. Whole006 still **FAILS exit1** at the
separate task2001 H38 getter15538/LR1D303/SP0314FE10, not SDK ownership.
Summary SHA-256:
`5a04114ad3e615031df145b11363b4df75dfd08a9ebcdab47df8a9d2bd23a384`.
The [task-frame field continuation](task-frame-fields.md) is separately scoped.
No fresh boot, GUI/readiness, Home, No-SIM or SIM insertion follows from these
bounded memory operations.
