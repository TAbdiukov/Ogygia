# Ogygia upcoming changelog

Changes since [v0.4.0](v0.4.0.md).

## Shared

- **Media Player.** Choose **Save original…** for a byte-for-byte copy of a
  guest sound, or **Save as WAV…** for decoded audio. The guest library groups
  OT-715 and OT-208 sounds under **Ringtones** and **Games**. OT-756 uses its
  factory sound bank and native folders. Click a group heading, or use
  **Left** and **Right**, to collapse or expand that group and jump between
  banks without scrolling through every sound. Arrow keys move between the
  visible sounds. The Player opens with the **Screen** palette from
  the handset window or dashboard that launched it.
  [Media Player guide](../shared/shared-host-window.md#media-player)
- **Regression progress.** The firmware regression runner updates one console
  percentage line by default, including parallel runs. Interrupted and
  early-stop runs retain their partial percentage. Use `--no-progress` to hide it.
  Regression checks now match the startup options and window sizes, and wait
  for native W5200 key delivery.
  [Regression commands](../README.md#running-firmware-regression)
- **One-file crash reports.** All four machines write a compact, tab-indented
  JSON report in `crashreports/` when emulation stops with an error. Reports
  include the build and firmware identity, the error and its causes, the
  active settings and CPU registers, and recent execution and bus activity.
  Ogygia prints the saved path. [Crash report guide](../shared/artifacts.md#crash-reports)
- **Color displays.** The OT-756 and OT-208 launch settings omit LCD palette
  choices. Dashboard preview palettes remain available for monochrome phones.
- **File uploads.** The **Cancel** button uses the same red as **Reset NVRAM**.
  It dims when the transfer can no longer be cancelled.
- **WAP gateway picker.** The Dashboard and phone window group gateways under
  **Loopback**, **15pmm01.com**, and **Custom**. The bundled directory works
  offline. The picker refreshes it after 30 days or on request and retains
  the previous entries if the refresh fails. Descriptions appear on their
  own line, and the **Refresh** button includes a circular-arrow icon.
  The last successful update appears in UTC between the **15pmm01.com**
  heading and **Refresh**. Bundled and refreshed entries use the provider's
  Description column.
  The invite-only `wap.open.id.au` preset identifies Tim Abdiukov's gateway.
  [WAP settings](../shared/shared-host-window.md#menu-bar)
- **OT-715 gateway compatibility.** Both gateway pickers and the selected
  endpoint show a static compatible, incompatible or unverified verdict.
  Incompatible entries remain selectable. Labels use retained evidence and
  perform no DNS lookup or WAP probe. The three bundled 15pmm01 endpoints are
  verified compatible; other endpoints remain unverified.
  [Gateway evidence](../devices/alcatel-ot715/wap-startup-validation.md#static-gateway-compatibility)
- **WAP gateway test.** The probe now answers the WAP transaction-ID check
  used by all three 15pmm01.com gateways. Native OT-715 browsing loaded
  gtrxac.fi through each gateway.
  [Public gateway check](../devices/alcatel-ot715/wap-transport-findings.md#public-15pmm01com-gateways)
- **Live dial-up monitor.** **Internet → Listen to dial-up** appears for
  circuit-switched data adapters. It plays simulated connection tones and
  bursts triggered by live traffic, with the emulator's volume and mute settings.
  [Try it on the W5200](../devices/lg-w5200/README.md#internet)

## LG W5200

- **Faster gameplay.** Native code-hook dispatch and cheaper repeated LCD
  writes reduce emulator overhead. Shorter CPU slices let real-time runs
  service the original timer more promptly at the same configured tick rate.
  In matched headless stage-one runs, Stone Axe's median rate of changed LCD
  frames rose from 1.40 to 2.12 per second.
  [Game timing and benchmark](../devices/lg-w5200/game-timing.md#stone-axe-follow-up-2026-12-30)
- **Native WAP browsing.** The V309 firmware loads compiled WML from a WAP 1.0
  gateway using a virtual GSM circuit-switched data (CSD) bearer. The shared
  **Internet** menu provides the toggle and gateway settings, and the dashboard
  can enable Internet at startup. A cold-boot loopback run verified loading a
  page, following a link, exiting and reopening the browser.
  [Internet setup](../devices/lg-w5200/README.md#internet) · [Transport evidence](../devices/lg-w5200/wap.md)
- **Startup optimizations.** The W5200 selects WAP Profile 1 and English,
  and fills missing dial-up fields in that profile. Apply **Optimized defaults
  every startup** on existing storage. Fresh storage uses the optimized preset
  on first boot by default.
  [WAP profile setup](../devices/lg-w5200/README.md#internet)

## Alcatel OT-715

- **WAP startup profile.** The Optimization Slider selects Profile 1, chooses
  GPRS and replaces its empty or carrier homepage and gateway with usable
  virtual defaults. Custom homepage and gateway values and the other profiles
  are retained. Existing storage can apply **Optimized defaults every startup**.
  [Internet setup](../devices/alcatel-ot715/README.md#internet) ·
  [Native startup and browsing evidence](../devices/alcatel-ot715/wap-startup-validation.md)
- **LCD command batching.** Reduced Python callbacks for native LCD command
  writes while preserving their order with image data. The measured replay
  did not establish an overall Run Run Run speedup.
  [Investigation and limits](../devices/alcatel-ot715/run-run-run-performance.md)

## Alcatel OT-756

- **Menu navigation.** Reduced instruction-hook dispatch and repeated timer
  validation costs. A matched saved-menu replay uses 20% less host time while
  keeping native input, rendering and virtual timing.
  Existing main-menu save states retain their captured settings.
  [Saved-menu performance and validation](../devices/alcatel-ot756/performance.md#saved-main-menu-navigation-1-january-2027)
- **Further menu speedup.** Native instruction-history transport and cheaper
  LCD data handling reduce host time by another 37% in the current slot3
  replay. Guest work, clocks, pixels and complete saved state remain identical.
  [Instruction and rendering evidence](../devices/alcatel-ot756/performance.md#native-instruction-and-rendering-follow-up-1-january-2027)
- **Timer validation speedup.** Fresh native deadline, Source0 and mailbox
  word scans reduce the same slot3 replay's host time by a further 17% in
  matched pairs. The redraw threshold arrives 12% sooner, with identical
  native work and complete state.
  [Timer measurements and validation](../devices/alcatel-ot756/performance.md#timer-and-validation-follow-up-1-january-2027)
- **Boot and redraw overhead.** Preparsed expected bindings keep fresh NOR
  ownership checks cheaper, while live mapping comparisons reduce callback
  allocations. SIM journal scans also reuse their per-scan schema sets.
  A six-pair retry from slot4's boot-derived menu reduces median redraw
  latency by 8.5%, with substantial timing spread. Boot-redraw trials remain
  inconclusive. Durable storage ordering and complete state are retained.
  [Slot4 evidence](../devices/alcatel-ot756/performance.md#boot-checkpoint-and-redraw-follow-up-1-january-2027)
- **Registered-key feedback.** A held key turns green with a check mark once
  the native key router receives it. The highlight updates before the next LCD
  frame and clears on release, making slow screen updates easier to use.
  [Key feedback and validation](../devices/alcatel-ot756/key-feedback.md)
- **Post-Home storage.** The window and console announce an expected 20,000
  quanta, extending by 40,000 to 60,000 if needed. Current and expected totals
  include the work counter at Home. Reporting continues past either estimate
  until the queue reaches zero.
  [Boot progress and gauges](../devices/alcatel-ot756/console-progress.md)
- **View names.** Window gauges, Home notices and WAP campaign progress name
  **Home (static)**, **Home (animated)**, **Main menu (12 items)** and **Contacts**,
  while retaining native view IDs.
  [Aliases and native check](../devices/alcatel-ot756/view-names.md)
- **Heap settings.** **Larger Java heap** applies live until the first JBlend
  launch. **Extra Openwave heap** applies live until the browser allocator
  starts initialization. After that point, changing the corresponding setting
  in **Emulation → Hacks** reboots the phone. Finish any active file transfer
  before changing either setting. **Extra Openwave heap** adds 1 MiB to the
  browser allocator and can be combined with Fast NOR and the larger JBlend
  heap. It is also available in Dashboard launch settings and via
  `--extra-openwave-heap`.
  [Configuration](../devices/alcatel-ot756/README.md#controls-and-host-features)
- **Upload progress.** Estimated storage percentages use a visible tilde.
  The panel and compact view also show completed storage commits beside the percentage.
  A **Commit** step shows the final storage drain after byte verification.
  Java installation and its saved-file check stay under **Install**.
  [File transfer](../devices/alcatel-ot756/file-transfer.md)

## Alcatel OT-208

- **No-SIM Home and standby.** Fixed crashes when the firmware replaces a
  cancelled receive scan and starts a fresh scan after the replacement finishes.
  A headless cold boot from read-only NVRAM reached native Home. A later
  standby replay verified the next scan and its save-state restore.
  [Receive handoff evidence](../devices/alcatel-ot208/receive-job-epochs.md#handoff-with-168-original-requests)
- **TEST SIM startup.** Fixed crashes during card initialization, an FM interrupt,
  and the handoff between batches in the initial receive scan. A cold boot
  from read-only NVRAM reached native **Searching…**. A resumed run stayed on
  that screen through all 2,740 requests in the initial scan.
  [Persisted SIM startup evidence](../devices/alcatel-ot208/sim-t0-debug-discard.md#first-select-with-persisted-storage)
- **Faster no-SIM menu scrolling.** Reduced audio-history copying and overhead
  for hardware register reads and writes. In the final matched six-press
  replay, the read optimization lowered median host time from 11.43 to
  10.74 seconds while preserving native key events, frame updates, and saved state.
  [Scrolling benchmarks](../devices/alcatel-ot208/performance.md#repeated-scrolling-without-a-sim)
- **Startup queue progress.** The unlocked phone window displays the
  acknowledged send sequence from the console, up to an 800-step startup
  reference.
  [OT-208 controls](../devices/alcatel-ot208/README.md#controls-and-host-features)

## Alcatel OT-311

- **Bring-up intake.** Ogygia recognizes the external KJ155000 repair dump and
  its original `.7z`, executes native reset and scatter-load, and stops at the
  missing `0x03DA0000` image window. Native GUI and keypad remain open.
  [OT-311 operating guide](../devices/alcatel-ot311/README.md)

## Research

### LG W5200

- **Native input bounds, static only.** **Confirmed:** the native queue rejects
  at capacity and the GUI rejects a fifth held-key admission before appending.
  These were two user-proposed overflow hypotheses, not previously established
  bugs. **Inferred:** STOP applies to those two paths from valid initialized
  state; it does not establish that other W5200 bugs are absent. **Unknown:**
  broader CPU control reachability. No dynamic runs were performed.
  [Phase 1 scope and evidence](../devices/lg-w5200/native-input-capacity-phase1.md#scope-and-evidence)
- **Shared message storage clarified.** **Confirmed:** native queue transfers
  copy 12 bytes, and shared-pool exhaustion returns -15 before record writes,
  with reservation rollback. **Inferred layout:** 128 linked 28-byte records at
  `0x080CC080` form a tighter aggregate limit than the GUI queue's `0x7FFF`
  capacity. **Unknown:** the complete subsystem inventory, caller error handling,
  and any starvation or recovery defect. Resource exhaustion is a separate
  reliability question; no memory-corruption or redirected-execution path was
  established by this finding.
  [Shared-pool reliability scope](../devices/lg-w5200/native-input-capacity-phase1.md#shared-pool-exhaustion-separate-reliability-question)

### Alcatel OT-756

- **Repeatable Openwave upload test.** The U4 campaign now starts from a
  post-reboot save that contains the installed JAR in committed NOR and
  needs no separate NVRAM export. Both heap configurations completed a native
  GET and displayed the F2 form. They also resumed an 828-byte multipart
  POST containing a 783-byte XHTML file from a paired guest and receiver
  checkpoint, then displayed the matching reply.
  [Campaign setup and acceptance](../devices/alcatel-ot756/u4-runbook.md#mission-objectives-and-acceptance)
- **Verified installed JAR upload.** Using the existing
  `--extra-openwave-heap` option to add 1 MiB of virtual browser memory,
  native Openwave sent a 308,970-byte installed JAR byte for byte to the
  local WAP receiver and displayed its reply. SHA-256 confirmed the received
  309,037-byte body matched the staged body. The 309,132-byte WSP request
  was 116 bytes below the negotiated limit. It used 227 segments with 76
  group acknowledgements and zero POST retries. Physical handset delivery,
  HTTP gateway forwarding and resume during the segmented full POST remain
  unverified.
  [Delivery evidence](../devices/alcatel-ot756/bearer-adapter-results.md#u4-installed-jar-delivery)
- **Stock browser heap limit.** Openwave held the source JAR in memory while
  requesting a separate 309,052-byte contiguous block for the multipart
  body. The largest free block was 193,260 bytes, so staging stopped before
  POST. Both allocations were too large for the auxiliary region and could
  not fit together in the main region. With the same serializer and 67-byte
  multipart envelope, the stock regions give a theoretical ceiling of
  291,792 attachment bytes. The largest working stock upload remains
  unmeasured for this setup.
  [Allocation evidence and bounds](../devices/alcatel-ot756/openwave-stock-heap.md#what-the-sizes-establish)
- **Post-install state and reboot comparison.** The earlier U4 crash followed
  the allocation failure during error cleanup and prompted the optional
  arena. Its save used fast NOR and still displayed **Application downloaded!**.
  The runner switched to stock NOR before continuing. The post-install
  and post-reboot runs had identical Openwave free lists at four comparable
  checkpoints, including the stock allocation failure. This comparison covers
  the browser heap at those checkpoints. The original download source remains
  unverified.
  [Crash provenance and timing comparison](../devices/alcatel-ot756/openwave-stock-heap.md#earlier-u3-runs-and-the-first-u4-crash)
- **Earlier U3 transport stalls revisited.** Both interrupted runs
  had already staged the complete 109,046-byte multipart body in stock memory
  before the receiver expired the partial WTP transaction. A later U3 run
  delivered the 108,981-byte factory JAR on the stock heap. The U4 crash
  record's internal `U3` label came from the reused driver.
  [Archived U3 comparison](../devices/alcatel-ot756/openwave-stock-heap.md#earlier-u3-transport-stops)
