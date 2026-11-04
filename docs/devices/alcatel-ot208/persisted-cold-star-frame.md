# Visible Star after a persisted cold Home

On2026-11-04 the genuine persisted-cold-Home continuation reached the native
number editor containing`*`. This confirms its first internal Star action
through the original MMI handlers and LCD transfer. Physical keyboard input,
a current-source cold reset and a final Star save-state roundtrip are
separate claims. The later [complete Star archive](persisted-cold-star-archive.md)
now establishes the roundtrip; the original failed save below remains historical
evidence.

The source chain is the original persisted-cold-Home archive lineage, not the
separate061500 post-shutdown storage seed. Legitimate archive migrations add
unissued observers; every later request/input is then captured from unchanged
native execution. The final display segment resumes the normal pre-read
archive described by the [completed-tone receive proof](receive-first-tone-after-reply.md).
No diagnostic RAM conversion, guest patch, model upgrade during the segment,
new contact or reconstructed request is used.

## Actual native frame

The immutable run is
`persistent-cold-first-star-after-reply-20261104-143500`. At CPU87045111,
device152005985 and PC081A2AD4, its committed native frame13 has:

- screen IDs36ED/36ED and native UTF16 buffer`*` at735C;
-1632 changed pixels from the no-SIM baseline and64 dark glyph pixels;
- RGB565 SHA256`a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`;
- RGB SHA256`1ae677e82fd4eb5d885b095747dead75f05bb421eea145427873b08f0f49c024`.

The PNG was visually inspected: a white native editor, Star glyph and Dutch
Opslaa./Wissen softkeys. Raw/RGB pixels match the previously accepted warm
Star frame; no host UI artwork is substituted. The two actual native callbacks
are18/kind1 through08027EC1 at CPU85686984 and editor replay18/kind0 through
08065C6D at CPU86533943. Replay is not relabelled as physical key release.

The released keypad matrix remainsFFFF/FFFF/FFFF. Its four retained edges are
boot contact6 down/up, then internal contact7 down/up. No new contact or host
scancode occurs in this display segment. The first initial reply remains spent
once; the first stop retains seven completed notification/tick events and its
original bounded read sequence. The first keytone retains exactly0/2, with
the original fresh request ordinal22896. There are3741 receive words, next
job2 logical1248 and1252 pending job2 commands. No physical DSP completion
or command retirement is inferred from the GUI.

The frozen source manifest still matches every recorded file. The worker was
PID33332, launcher28556, started11:52:29.988+11:00 and has exited. These are
read-only host process observations, not guest receipts. The unchanged
execution harness SHA256 is
`78585bcd7ba90316653fab2bdf33cbbc16c4d57ece4c503476924bbbe7c75b17`.
Source, harness and process observations are retained beside the capture.

## Archive limit and reproducible resume point

After the LCD gate stopped the guest, the ordinary final save failed with
`State graph exceeds supported size`. The run's overall result is therefore
`exception`, with a separate positive visible-frame receipt. No final
`last-state.ppst` exists. This is not full save-state acceptance or a successful
firmware shutdown. The configured trusted graph limit was200000 nodes; the
only established bound is at least200001 required nodes. The actual total was
not recorded. The259089678-byte diagnostic is not a graph-size estimate.

All frames9–13, final low RAM/SRAM, trace, original diagnostic and proof remain
external. A small selected-metadata amendment copies complete fields from the
exact diagnostic and records its SHA; it does not restore a model or create
history. The original files are unchanged. The original diagnostic SHA256 is
`6cbef23049951308f917b430615f30e94faab5d961e35c211badc22a22b34d31`.

The closest later complete normal checkpoint available for deterministic
replay is
`persistent-cold-first-replied-twelve-20261104-150000/last-state.ppst`, SHA256
`bcaa37637178ef22b31b1340c3e2285dc47190dc5c8f44bb522133ce2758cd79`.
It is at CPU85836808/device147789479, PC400018D0, after3429 words with
next1144 and1144 pending commands. It contains the full earlier memory,
NOR/codec and owner histories. The pre-read140500 archive is another genuine
earlier resume point. Final state must be recreated by normal execution;
the failed milestone is not rebuilt from its diagnostic.

Five capture regressions passed without skips in4.01s: exact pixels/RAM,
native callback/contact history, retained budgets, complete frozen-source
hashes and explicit refusal to call the failed archive accepted. The separate
post-reply native3+9/full-graph regression passed29 cases without skips.
