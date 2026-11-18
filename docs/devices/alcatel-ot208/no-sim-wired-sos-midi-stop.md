# Wired NoSIM SOS key and MIDI stop

**CONFIRMED.** The saved NoSIM Home screen recognizes the virtual headset.
Contact 24 enters the native key ring. Its first press starts a fresh MED
MIDI stop at `080E90CE`. The firmware's independent VoiceOn callback
`08184E05` has already run at AM cursor 8, following the original MIDI callback
`08184AF9` at cursor 7. The native queue has drained at 8/8 in AM state `12h`.
The register queue has drained at 9/9 after the actual halfword `13h` output.

The previous playback guard expected AM state `10h` and an authored `FFh`.
The new stop admission joins the same live player, MED frame and native
byte store with the retained standalone VoiceOn record and both native
queues. Only the existing explicit request-cycle policy supplies the seven
virtual notifications and 42 halfword reads after that fresh stop commits.
`080D9812` clears the MIDI bit, leaving AM state 2. The real cleanup skips
the `839h` notification, completes its opaque off-word clear and returns
the MIDI player to state 2.

At `080D8EE8`, the same native branch consumes a partial `13h` word. Its
known low five bits prove the whole word nonzero, and the code overwrites
the read register and flags before they can influence any other operation.
The earlier hypothesis that this stack would still contain a pending `13h`
item was disproved. RAM shows it was already drained before the MIDI stop.
The standalone admission binds the actual saved queue and VoiceOn receipt.
The physical upper 11 bits remain **UNKNOWN**. The original stop-by-string
path keeps its own native frame and item requirements.

The wired replay reaches the next native programming store at `080D97C4`,
after a real MIDI reopen. The key is released at the host matrix and its
release is still queued at 7/8. AM remains 2 with the headset route `01/01`.
The new playback has a pending `80500208/13h` item at 10/9. It remains
diagnostic before the first programming store. No SOS prompt, connected
call or speech was observed from this boundary.

The headless regression uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_WIRED_NOSIM_HOME_RUN`. It replays the native key and checks the held
voice route, closed stop, exact halfword mask, released matrix, full archive
round trip and rejection of a missing native stop receipt.
