# OT-208 firmware intake and engineering boundaries

<a name="ot-208-bring-up-backlog"></a>

The emulator runs the supplied external firmware from its native reset
entry. The original image is accepted by its 4 MiB length and SHA-256
`899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`.
The separate ALNL1 package is accepted as the original archive or five
verified scatter sections and their descriptor. Each variant has its own
input identity and load mapping.
[ALNL1 intake](unlocked-variant.md) · [Boot comparison](locked-unlocked-boot-report.md)

The firmware executes little-endian ARM and Thumb instructions, including
ARMv5+ BLX. The ARM926 emulator backend supports native execution from the
reset window through high mapping at `0x08000000`, including executable
RAM, guest bootstrap copies and clears, and exact-width MMIO. The selected
emulator backend and virtual clock are modeling choices. The exact historical
CPU timing and physical bus or RAM geometry remain open.
[Runtime evidence](runtime-discoveries.md) · [Memory map](memory-map.csv) · [Clock domains](clock-domain-evidence.md)

## Reference inputs

The external Hex-Rays C export associated with the original image has SHA-256
`3a5a1c76ac56d51bc6795b94f8d228d9d6c5af82e583e8264c756aa1deb5fbea`.
It is inspection evidence. The observed binary and native runtime determine
the accepted instruction and access behavior. Export metadata alone leaves
the original disassembler settings and database base address unverified.

The scanner wrapper validates the source hashes and external manifest, then
reviews its inventories into metadata reports. Firmware, reference exports,
scanner inputs and generated inventories remain external.
[Reconnaissance wrapper](../../../scripts/recon_ot208.py) · [Evidence ledger](evidence-ledger.csv)

```powershell
.\.venv\Scripts\python.exe scripts/recon_ot208.py --scanner C:\handoff\ot208_recon_scan.py --firmware C:\firmware\ot208.bin --c C:\reference\ot208.bin.c --output C:\captures\ot208-recon
```

## Accepted routes and open boundaries

- **Locked secure boot.** Accept the native startup logo. Strict continuation
  diagnoses the original mode-2 decryption request. Authentic hardware
  outputs and original protected contents remain unknown.
  [Security Engine evidence](security-engine.md)
- **Unlocked compatibility.** The accepted paths include native startup,
  Home, keypad routes, local SIM, UART, storage and shutdown. Provisioning,
  virtual audio and board inputs require their verified native owners.
  Essential unsupported accesses remain diagnostic.
  [Runtime milestones](runtime-feature-milestones.md) · [Compatibility policy](bring-up-policy.md)
- **Flash and protected storage.** Native operations are bounded to the
  evidenced NOR filesystem regions. External storage persists supported
  NOR changes and virtual records without altering the supplied firmware.
  Imported ciphertext, physical identity and factory contents remain unknown.
  [Flash evidence](flash-evidence.md) · [Durable storage](persistent-storage.md)
- **CPU and devices.** Guest tasks, timer and IRQ handlers, queue consumers and
  sound request producers execute natively within verified paths. Timing,
  local SIM data, approximate host audio and the accepted power cut have
  separate emulator policies. Physical DSP, RF and PMIC behavior remain open.
  [Runtime milestones](runtime-feature-milestones.md)
