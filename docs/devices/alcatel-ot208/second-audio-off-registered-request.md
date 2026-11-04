# Second audio-off: retained registered stop address

The second opaque `5800037E` clear now binds its ordinary stop-byte proof to the actual retained second WT request, rather than the historical allocation `12749`. It derives the stop byte only from the already captured request, requires a bounded aligned object, and joins the genuine native clear at the same address. It changes no policy budget, saved field, snapshot shape or supplied input.

The native RMW remains the original mask-3 proof: only the two low bits are known after the same-word store; all upper14 bits remain unknown. Both Board and global-store observations are required. The existing all16384 upper-lane proof and clobber gate are unchanged. A subsequent full-word read does not gain authority from the representative zero.

## Actual held-Clear continuation

The complete pre-read archive `native-sim-second-ctrl2-pre-20261104-163500/pre-clear.ppst` has SHA256 `ecc877511fddf0f8fa20c5345c0046309da4d4c487fab39c02dd3167b295c33d`, CPU208225788/device346989179, PC080D9856. Its continuously observed second request and native stop clear both address127D9, from the registered object127D8. Second WT7/42 and native839 are already retained.

On the unchanged immutable V50 source, `native-sim-sos-second-clear-20261104-164000` completed the real mask3/clobber sequence. `second_clear_clobbered.ppst` SHA256 `7e681d4a0bc7d081683a8ebe583153d7d6dd4cfbd3be81de2d9292fe205a1590` stops atD978A, CPU208225797/device346989188. The CPU then executed genuine native state2: `second_native_state2.ppst` SHA256 `c8dece6f386e944b25069fa4c9241f44c40dae1b94480fc3633cb14dcdef0f83`, CPU208228219/device346991610, PC0813D32A. Source changes were empty.

Clear contact24 is still held from the single earlier internal matrix DOWN. This run supplied no new press, release, policy input, card byte or IRQ. All139 SIM/DMA transfer histories remain. The following real blocker is the copied IRQ discard at40000F7E after an actual GPT hardware9 wake; it is separate from this audio-off proof. There is no112/SOS, physical keyboard, physical audio or call acceptance claim.

## Validation

The initial configured group produced73 passes and one historical-profile fixture failure: the new16 registered-request checks and57 existing cases passed, including all16384 unknown upper-bit patterns. The failing legacy archive test had used the current active TOML rather than that archive's captured settings. Its fixture alone now constructs `OT208Profile` from `boundary-diagnostic.json.settings`; no runtime guard was relaxed. That corrected case passed separately (1 pass, zero skips,5.87s). The initial group took106.80s; the complete74-case scope was not rerun as one command.

The new16 include actual native execution, unchanged RAM/SRAM and old histories, closed address/type/caller/width/source negatives, current unknown masks, and a normal whole-Machine tail/save/load comparison. The actual continuation above independently validates the live clobber and state2 path.
