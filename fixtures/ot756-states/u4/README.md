# U4 input manifest

**Confirmed.** The supplied slot 2 state is 8,531,116 bytes. Its archived
identity corresponds to desktop OT-756 runtime settings with shortened NOR.
The archive contains CPU and RAM state and committed NOR data, including
the 308,970-byte guest file `/UD/JAVA/MetalGear.JAR`. The guest data matches
the supplied `MetalGear.jar`. The user made the checkpoint after the
handset installed the game. The emulator commit that produced it is **Unknown**.

**Confirmed.** The independent 732,139-byte NVRAM export is audit evidence.
Loading the save reconstructs NOR without this export. The 308,970-byte
host archive is also audit evidence. The runner needs the save and matching
stock firmware. [Hashes and roles](u4-inputs.manifest.json)

**Confirmed.** The archive-member scan found 14 UTF-8 username-token
candidates, zero UTF-16LE username-token candidates, zero UTF-8 and four
UTF-16LE absolute-path candidates. Zero username candidates occurred within
those path candidates. **Unknown.** Whether the binary candidates represent
personal information. The state stays in git-ignored
`fixtures/ot756-wap-upload-jar-308970-bytes-u4/` or can be supplied
with `--state`. The archive, NVRAM and raw state were all kept out
of Git. Repository visibility was **Confirmed** private via the GitHub API.
[Runbook](../../../docs/devices/alcatel-ot756/u4-runbook.md)
