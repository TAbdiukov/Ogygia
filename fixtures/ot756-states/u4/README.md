# U4 input manifest

## Slot 2, 193,260-byte archive

**Confirmed.** The 8,554,414-byte `slot2_193260.ppst` has active view 264
and a 12-entry menu. Its committed NOR contains `/UD/JAVA/BjT_193260.JAR`
with the same 193,260 bytes as the supplied host JAR. The three XHTML
fixtures are absent. The checkpoint uses stock NOR timing and requires no
external NVRAM file. The save and JAR are local inputs.
[Hashes and roles](u4-slot2-193260-inputs.manifest.json) ·
[Runbook](../../../docs/devices/alcatel-ot756/u4-runbook.md#193260-byte-stock-heap-run)

## Slot 3, current seed

**Confirmed.** The 8,596,670-byte post-reboot save has active view 264.
The menu table at `0x032D2642` has 12 entries, with WAP at index 10
(zero-based). The saved NOR contains `/UD/JAVA/MetalGear.JAR` with the
same 308,970 bytes as the supplied host JAR. The three XHTML fixtures are
absent. The checkpoint restores with the stock NOR profile and embeds the
committed NOR. The runner uses the checkpoint and matching firmware.
[Slot 3 hashes and roles](u4-slot3-inputs.manifest.json)

The [slot 3 checkpoint](../../ot756-wap-upload-jar-308970-bytes-u4/slot3.ppst)
and [matching host JAR](../../ot756-wap-upload-jar-308970-bytes-u4/MetalGear.jar)
are retained together so the audit can be reproduced from a checkout.
The full POST from this save failed during stock-heap staging and delivered
intact with the opt-in 1 MiB Openwave arena.
[Observed results](../../../docs/devices/alcatel-ot756/bearer-adapter-results.md#u4-installed-jar-delivery)
[Runbook](../../../docs/devices/alcatel-ot756/u4-runbook.md#start-and-resume)

## Slot 2, earlier seed

**Confirmed.** The supplied slot 2 state is 8,531,116 bytes. Its archived
identity corresponds to desktop OT-756 runtime settings with shortened NOR.
The archive contains CPU and RAM state and committed NOR data, including
the 308,970-byte guest file `/UD/JAVA/MetalGear.JAR`. The guest data matches
the supplied `MetalGear.jar`. The user made the checkpoint after the
handset installed the game. The emulator commit that produced it is **Unknown**.

The original U4 run resumed this live post-install save. Its first screen
still showed the native **Application downloaded!** dialog. The runner
disabled fast NOR on a restored copy before advancing the guest. The
retained capture starts after the download and does not identify its source.
[Timing and heap comparison with the post-reboot slot 3 seed](../../../docs/devices/alcatel-ot756/openwave-stock-heap.md#slot-2-download-state-and-nor-timing)

**Confirmed.** The independent 732,139-byte NVRAM export is audit evidence.
Loading the save reconstructs NOR without this export. The 308,970-byte
host archive is also audit evidence. The runner needs the save and matching
stock firmware. [Hashes and roles](u4-inputs.manifest.json)

**Confirmed.** The archive-member scan found 14 UTF-8 username-token
candidates, zero UTF-16LE username-token candidates, zero UTF-8 and four
UTF-16LE absolute-path candidates. Zero username candidates occurred within
those path candidates. **Unknown.** Whether the binary candidates represent
personal information. The slot 2 state stays in git-ignored
`fixtures/ot756-wap-upload-jar-308970-bytes-u4/` or can be supplied
with `--state`. The slot 2 state and its separate NVRAM export remain local.
Repository visibility was previously **Confirmed** private via the GitHub API.
[Runbook](../../../docs/devices/alcatel-ot756/u4-runbook.md)
