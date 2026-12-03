# Runtime feature milestones

The locked flash image supports its native startup logo. The ALNL1 package
supports the routes below under their documented compatibility profiles.
Native observations here establish firmware behavior and rendered results.
Virtual inputs, complete state restores and host audio have the scope stated
in their respective evidence.
[Locked and unlocked boot comparison](locked-unlocked-boot-report.md) · [Compatibility policy](bring-up-policy.md)

| Area | Verified result | Open boundary |
| --- | --- | --- |
| Startup | Both variants draw the native logo. ALNL1 completes its native animation and reaches no-SIM Home. A continuous reset-to-Home run also completes with the observed post-shutdown storage. [No-SIM standby](no-sim-standby.md) · [Post-shutdown cold Home](post-shutdown-cold-home.md) | Original secure-boot decryption and progression beyond its logo |
| No-SIM keypad | Native Star and `*1` editor, End to Home and native `*#06#` with a labelled virtual identity. The shared-window on-screen Star reaches the native editor. A separate persisted cold boot reaches the first Star editor and its complete archive resumes. [Audio request cycles](request-audio-cycles.md) · [Shared window](shared-host-window.md) · [Cold Star archive](persisted-cold-star-archive.md) | General physical keyboard routes |
| Local TEST SIM | Native card traffic reaches Idle/Searching, cleared keys, native `112` entry and the outgoing SOS screen. The observed route reports a connection failure. [Native standby](sim-native-standby.md) · [Native `112` release](native-sim-112-release.md) · [SOS outcomes](sos-test-matrix.md) | Cellular registration and connected calls |
| Menus and settings | Native Settings/Display and tested TEST SIM paths including Messages, Calculator, Clock and Directory. English selection is retained by native storage across a fresh boot. [Native menus](native-menu-settings.md) · [Persisted language](native-menu-settings.md#confirmed-changed-setting-cold-reboot) | Additional leaves and settings persistence |
| Games | With the local TEST SIM and the selected compatibility policy, F1 Race renders steering and handles release and Back. Copter handles the native flight control with game audio off. [Gameplay evidence](native-menu-settings.md#native-gameplay-frames-with-the-test-sim) | Copter's audio-enabled waveform start and further game routes |
| Audio and accessories | Bounded native audio requests support key tones, shutdown sound and a ringtone preview through approximate host PCM. The virtual wired headset reaches native classification. No-SIM SOS tests cover speakerphone controls and Cancel. [Host MIDI audio](host-midi-audio.md) · [Native request cycles](request-audio-cycles.md) · [SOS outcomes](sos-test-matrix.md) | Physical DSP execution, connected speech and additional formats or routes |
| Persistence | Atomic external NOR/record storage and complete state restoration. Native protected-file operations use scoped virtual encoding for firmware-created records. The observed durable volume reaches cold Home. [Durable storage](persistent-storage.md) · [Complete states](save-states.md) · [Cold Home evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home) | Imported ciphertext, factory data and other persistence routes |
| Interfaces | Wired AT returns native replies at no-SIM Home and NTS Searching. Raw UART1 receives native IRQ-driven bytes and supports guest polled transmit. [Serial interfaces](serial-interfaces.md) | UART1 DMA transmit and physical serial timing |
| Shutdown | Native cancellation, audio cleanup, storage calls and RTC command lead to the virtual board cut on the observed routes. Native TEST SIM shutdown deactivates the virtual card. The no-SIM off state restores frozen and the durable container boots from reset. [Native shutdown](virtual-rtc-power-off.md) · [Post-shutdown cold Home](post-shutdown-cold-home.md) | Physical PMIC behavior and other call or shutdown sequences |
| Performance | Bounded native trace and request-lookup improvements preserve the compared firmware events and states. [Performance evidence](performance.md) | Transfer of measured gains to other workloads |

The unlocked firmware can render Home with background receive commands still
pending. Native request receipts and virtual data remain distinct across sleep,
IRQ delivery, save/restore and reboot. A consumed audio stop budget or occupied
ring slot cannot stand in for a new request. The emulator requires fresh native
ownership and leaves essential unknown peripheral output diagnostic.
[Receive job evidence](receive-job-epochs.md) · [Request-scoped audio policy](bring-up-policy.md#profile-input-limits)

The [paired boot regression](locked-unlocked-boot-report.md#regression-evidence)
records firmware-backed outcomes and reports missing external inputs as skips.
