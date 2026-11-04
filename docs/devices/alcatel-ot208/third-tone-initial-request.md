# Third native start after the initial cleanup ordering

The SIM-present Clear path now records the actual third native SMF start (the second Wood request, identifier3) and its CPU-only programming outputs. It retains the initial FF/1C/zero/FF history, second stop7/42, second1C output, all earlier copies and all139 local TEST SIM transfers. It supplies no new input, DSP result, audio sample, notification delivery or IRQ.

The previous B route remains its original FF/FF/second1C source with queue3/2. The new A route has queue4/3 containing FF,0,FF and a pending0. It still requires AM4/4 before native enqueue, then actual consumed AM5/5 for the operation/838 outputs. The pending zero is a genuine CPU request and is not dequeued by the host.

## Owned native request

`third_tone_native_request.py` records one closed descriptor at the first accepted native H16 FIR store. The current second-stop request's sealed byte address yields the player handle; current registration, the genuine new-open0 receipt at080E8F50, MED task/frame, ILM and exact copied/native code must agree. It never uses a RAM-address allowlist or replaces a previously captured request.

The actual handle is127D8, local_para12820 and ILM28078, with MEDSP27F94. ILM words are00412425,0001157A,12820,0. Saved frame/returns bind the current packet and parser, including0816CC6D,081B62D3 and081B67BB. The first FIR store is681073B4/H16/88 at080D97C4. The descriptor seals its16 entry registers, complete source-owner digest, immutable second-stop request digest, native-open receipt and code hashes. It records no invented per-store clock; the separate native runner records actual checkpoint clocks.

The native local_para is36 bytes. As in the [first request padding proof](cold-first-tone-packet-padding.md), nine mask words validate27 semantic bytes and preserve all nine alignment bytes exactly as observed. This actual request carries identifier3; the earlier identifier2 descriptor is not reused for a new lifetime. Each of the nine padding bytes may differ before capture, while every one of the36 owned bytes must remain equal during actual FIR/MED processing. The raw setter/allocator proof remains static evidence, not a claim that its earlier dynamic stores were newly observed here.

The descriptor is retained in one nullable third-FIR field, `_initial_followup_request`, and appears publicly only after the actual first store. Its source digest uses the same six-owner tuple order as the existing third FIR. B snapshots and digest tuples remain unchanged. V54 migration may supply freshNone only for an actual unissued copy or a proven old B history; a partial A history cannot reconstruct the missing descriptor.

## Lifetime and output guards

Full36-byte comparisons occur only while FIR/MED owns the packet. The later operation and838 callbacks use the captured descriptor, current player/parameters and their own actual native callback frames. They do not reread freed or reused packet RAM. Save/load validation uses owned descriptor fields and retained request/code/prefix joins; it does not rehash a later-mutated global analog history as though it were the original source.

A requires completed original analog read/clear, canonical firstFF/1C/zero/FF and second1C records, absence of the B restart record, exact current source hashes and the genuine second stop/control3/839/open history. A detached inverse of the one exact second1C append compares the already sealed pre-publication analog hash; it changes no live record. Every actual output retains its original widths, code, ordinary queue/frame and ROM-source checks.

The16 FIR halfwords remain copied from the external image. The MED leaf still reads900, writes100, reads100 and writes900. The operation leaf retains only bit0 known1 and upper15 unknown, using the original same-word OR1 echo and register/flag clobber. Both Board/global stores remain required. The838 owner requires the real nine-store suffix, authoritative complete map and a fresh absolute cursor; no input credit or notification delivery is inferred.

## Actual source-consistent chain

The normal pre-FIR archive is `native-sim-sos-second-low2-20261104-172000/pre_next_fir.ppst`, SHA256 `6fcaa902dfa87c34084f1e5458706f0de1435182301552b0111347a2cc10269a`, CPU208245073/device347160750. All following source-change lists are empty.

| Actual boundary | Archive SHA256 | CPU / device |
| --- | --- | --- |
| FIR16 complete, before MED read080D8FDE | `b0f10f2bfcf2dee97c46261f179c90a2a0735a7a91ae5f192f28902475290c05` | 208245170 / 347160847 |
| MED4 complete, before operation0818459C | `13ec79ed01be9d2b5806ab67b4ba24cc20de596b1e0490b99334b49b60f74e71` | 208247278 / 347309220 |
| Operation clobbered at08184B36 | `850372fd1b6e1bfbd68ba031ea6d0e5bf76d4d18d9c4af79b6c1ce880c30e31c` | 208247290 / 347309232 |
| Prefix9 complete, before838 at08184B86 | `ddd35a2877a08b6444bdc40565eb9844756b3518c2467ec9d473ec0e3daad1a9` | 208247337 / 347309279 |
| Native838 accepted, before AM OR10 | `d916eb14fe67ed0610d461481ed2748fee92ee37b0a430c5598e968fc874990e` | 208247338 / 347309280 |
| Native second-start idle check081880E6 | `176a992067b379e9c1eed52eebd2bc29c0e9e4fe49f83c4740d3cf3088625dab` | 208249157 / 347311099 |

The first two archives are under `native-sim-sos-third-programming54-20261104-174000`, the next two under `native-sim-sos-third-operation54-20261104-175000`, and the last two under `native-sim-sos-third-vbi54-20261104-175500`. The descriptor evidence SHA256 is`bd371c2741d9669fc10b92142a50b10bdda80f59482f85dc3087ca94e435f1e2`; source digest is`c085c2383fc2d216e94be3b08da8bab7a8d907b9e194a3207cfb4759c09a2178` across all four output owners.

The actual current known map has213 words and SHA256`183a02e59c102eba29437bb5470e9c8db155ad00dc00adc4c468f379f28d6666`, equal to the previous same-parameter map. Its new absolute prefix cursor is53023, while the previous838 retained51301. The read-only normal-archive map export leaves CPU/device/PC unchanged.

The existing Clear press has exactly one release, edge6, with no further contact. At E6 its release is still ring3/4; editor buffer remains`*` and native key callback count remains2. The second-start owner is still unissued here. This is a programming milestone, not completed Clear UI,112/SOS, physical keyboard, sound or call acceptance.

## Checks

New suites pass36 request/ABI cases,22 MED cases,24 operation cases and24 notification cases, all with zero skips. The original128 request/FIR group includes92 B component cases; the old operation/notification group passes151 cases with one deliberate whole-Machine case deselected until the new schema is installed. The new paths include original native16/4/OR1/STRH fragments, all32768 odd operation values, exact padding lifetime, stale/typed source negatives and no ordinary-memory mutation. The final immutable-source joint group passes420 cases with zero skips in51.10s. A further eight configured Machine checks pass with zero skips in143.21s: six new complete-graph/missing-field/lost-descriptor/truncated-prefix/typed-VBI-copy cases and two repeated genuine old B native archive continuations. Every current A archive requires its owned descriptor; MED/OP/VBI history requires all16 FIR records, OP/VBI requires MED4 and VBI requires completed operation disposal. The final source manifest reports no changes.

WIP failures remain distinct: an imported helper name was shadowed by the new source-digest helper; its alias was corrected before the128-pass run. Constructed MED fixtures initially retained the FIR LR and reused a B-only queue assertion; only test metadata/body were corrected before22 passes. A VBI snapshot return was initially omitted during editing and fixed before151 B passes. The operation lifetime test initially expected a partial-store record at read admission; it now checks that record only after the actual native global store, before the24-pass result. None is reported as accepted runtime progress.
