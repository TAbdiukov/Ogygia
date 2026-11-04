# Retired native player write tracking

The original native audio manager filters retired stop observations using the
legacy12749 byte. **CONFIRMED:** the local TEST SIM's next player is127D8,
with actual stop byte127D9 sealed in its pre-instruction/request records.
The later manager must retain that address when another epoch becomes active.
The player registration and request allocation may already have been reused;
today's RAM must not replace their captured identities.

The manager now filters each retired owner using its own typed request address.
An invalid retained address is diagnostic. Its existing leaf still validates
any matching observation and preserves the native width/value/PC/SP. This
change creates no request, completion, notification, reply or budget credit.

The core retains narrow host write hooks for all such captured bytes as well
as the active pre-instruction byte. Each interval includes the preceding63
possible starts, matching existing wide-store coverage. Intervals are sorted
and merged, then the active interval is subtracted: a store invokes the
observer once even when ranges overlap. Rebinding retains identical handles
and removes superseded ones. No whole-RAM hook or snapshot is added to the
store path, and no live registration/RAM lookup is needed for retired routing.

These host handles are excluded from archives even when empty and are rebuilt
from retained model records after a normal load. Guest state and archive
receipts remain unchanged. Thirty-nine focused checks pass with0skips in4.20s:
manager orchestration including actual-image pristine construction, captured
registered/disjoint/overlapping routing, bounded-address rejection and stable
hook rebinding. Synthetic routing checks establish observer delivery only;
they are not further native key/call acceptance or a measured speedup.
