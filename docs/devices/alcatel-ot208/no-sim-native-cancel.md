# Native cancellation after speakerphone selection

CONFIRMED: from the checked outgoing no-SIM state, the firmware completes its
speaker coefficient/VLB request and redraws “Alarmnummer” with Uitsch./Annul.
The native right-softkey callback must finish registration after painting;
a rendered frame by itself does not establish key readiness. The earlier
capture stopping before that registration is retained as a harness failure.

One internal RSK24 press/release runs the original generic DOWN/UP handlers
`080B24B9` / `080B24E5`, then the actual Cancel handler `0800E318`. The released
matrix advances28→30 edges. Frame68 displays “Oproep geannuleerd”, with native
screen272E. It is a local native UI cancellation, not a network disconnect or
physical speech result. All four architectural captures restore exactly.

The accepted run is
`runs/native-nosim-sos-cancel-after-vlb59-v4-20261104-171200`; the cancellation
archive SHA256 is
`e5918eb7160cb52f9585a0d268472f65a88ce2e41e79b519ee59155d0fe63de8`.
Earlier pre-CPU working-directory failures and the premature-readiness
assertion remain separate failed artifacts. No guest callback was invoked
directly, no cursor/OS key was used, and no new compatibility input was added.

Continued no-contact execution reaches another actual profile0 coefficient
pair. The clean pre-store archive in
`runs/native-nosim-sos-cancel-pre-profile0-20261104-171400` is SHA256
`8829e74fa255cd24fe36669d986a2b06b453036e20cf8d729adf2b3d5dc1452c`,
CPU215593299/device610674123. Its frame is000 with outer return081B5437,
and all24477 graph nodes restore exactly. Earlier captures stopping at the
spent first-profile guard remain diagnostic. Return to Home and subsequent
audio cleanup are separate acceptance milestones.
