"""Prepare, plan, run and report the stock L3 OT-756 Openwave form campaign."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys

from inspect_ot756_openwave_routes import BUILTIN_MIME_TABLE, ROM_BASE, mime_tables
from ot756.firmware import validate_image


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "openwave-forms"
CASES = ("F0", "F2", "F3", "F4", "F5", "F6", "F7")
DEFAULT_CASES = CASES[:5]
HUB = "FHUB"
ROOT = "/UD/HTML/"
ACTION = "http://example.invalid/upload/"
FORM_REQUEST_OPTIONS = 0x03FA7BCC
CASE_SECONDS = 40 * 60
# A cold L3 run spent about 35 minutes importing and 31 minutes opening WAP.
PREP_SECONDS = 150 * 60
CAMPAIGN_SECONDS = 8 * 60 * 60


MIME_ROWS = {
    16: ("application/vnd.wap.wmlc", "03EB4DAD"),
    18: ("application/vnd.wap.xhtml+xml", "03EB4B51"),
    19: ("application/xhtml+xml", "03EB4B51"),
    26: ("text/html", "03EB4B51"),
    29: ("text/vnd.wap.wml", "03EB4B51"),
}
KEYWORDS = {
    0x03F7E5B0: "hidden",
    0x03F7E608: "checkbox",
    0x03F7E614: "radio",
    0x03F7E61C: "button",
    0x03F7E624: "image",
    0x03F7E62C: "submit",
    0x03F7E634: "reset",
    0x03F7E63C: "file",
    0x03F7E644: "phonenum",
    0x03F7E7A8: "password",
}
STRINGS = {
    0x03F827CC: "6.2.2.6.i.1.110",
    0x03F803C8: "device:picker",
    0x03F9BB31: "accept",
    0x03FA0F7D: "Content-Disposition",
    0x03FA164E: "boundary",
    0x03FA18AD: "filename=",
    0x03336D1D: "pxlogical..7.forcewtpsart",
    0x03336D41: "pxlogical..7.port..0.portnbr9201",
    0x03336E4D: "pxlogical..7.sargroupsize3",
    0x03336E71: "pxlogical..8.forcewtpsart",
    0x03336E95: "pxlogical..8.port..0.portnbr9201",
    0x03336F69: "pxlogical..8.sargroupsize3",
    0x03FA3BEC: "bearer.sms.wspcl",
    0x03FA9A60: "form-data",
    0x03FA9A6C: "--UP.Browser.Boundary",
    0x03FA9A84: "application/vnd.wap.multipart.form-data",
    0x03FA9AE4: "multipart/form-data",
    0x03FA9FA0: "multipart/form-data",
    0x03FA9FB4: "application/x-www-form-urlencoded",
}
CALLS = {
    0x03F5A760: 0x03F5A12C,  # File field constructor
    0x03F5A7A4: 0x03F5A12C,  # File button constructor
    0x03EB9506: 0x03EA892C,  # File button value attribute
    0x03EB9512: 0x03EA892C,  # File button accept attribute
    0x03EB959A: 0x03E75124,  # File button device hook
    0x03F58AC0: 0x03E75124,  # device:picker device hook
    0x03F58442: 0x03E75120,  # Picker result query
    0x03EBF0FE: 0x03F2B384,  # Widget collector
    0x03F2BC16: 0x03F2AD10,  # Field pair and type vector
    0x03EFC288: 0x03EEBED0,  # Action, method and enctype
    0x03EFC2E2: 0x03EEC1FC,  # Build form body
    0x03EEC35E: 0x03F48090,  # Encode one form field
    0x03F48134: 0x03F06C9C,  # URL-decode the file value
    0x03F481FA: 0x03EF121C,  # Read nonempty file value
    0x03EF1268: 0x03EF12CC,  # File URI lookup
    0x03EF128E: 0x03EF1194,  # Alternate local lookup
    0x03F4821A: 0x03ED2D54,  # Append file part
    0x03F4825A: 0x03ED2D54,  # Append text part
    0x03EEC3A8: 0x03ED2DB0,  # Finalize multipart
    0x03ED2E32: 0x03F3C3CC,  # WAP multipart serializer
    0x03F57946: 0x03EC6BAC,  # Pre-queue trace
    0x03EF0CD2: 0x03F11044,  # Network submission trace
    0x03F110B0: 0x03ED54C0,  # Pass serialized headers to network code
    0x03ED54FA: 0x03F42170,  # Queue request and explicit body handles separately
    0x03EEC252: 0x03ED352C,  # Set the form Content-Type before choosing a bearer
    0x03ED2E40: 0x03F3C2CC,  # Text multipart serializer
    0x03F577E0: 0x03ED3CCC,  # Test for an existing Content-Type
    0x03F4243C: 0x03F407E8,  # Select connection mode before building the Post PDU
    0x03F407FA: 0x03F1F020,  # Check bearer support for connectionless mode
    0x03F1F070: 0x03ECEC8C,  # Look up the SMS WSP connectionless property
    0x03F42744: 0x03F13374,  # Connectionless WSP Post builder
    0x03F42792: 0x03F159D0,  # Session WSP Post builder
    0x03F13392: 0x03ECBA80,  # Connectionless explicit length before narrowing
    0x03F133F6: 0x03F14950,  # Serialize the explicit-only Post PDU
    0x03F159EE: 0x03ECBA80,  # Session explicit length before narrowing
    0x03F15A88: 0x03F15400,  # Dispatch the session Post
    0x03F15422: 0x03F1B1E0,  # Session send and size checks
    0x03F14A2E: 0x03F44448,  # Copy explicit body into Post PDU
    0x03F1B244: 0x03ED56E8,  # Ask for the retained request's body length
    0x03F1B314: 0x03ED56E8,  # Fill the session send buffer
    0x03F140CC: 0x03F130D4,  # Write the outgoing Server SDU Size capability
    0x03F13560: 0x03F13D74,  # Decode Server SDU Size from ConnectReply
    0x03F1051C: 0x03F1B56C,  # Apply proxy SAR options
    0x03F1B36C: 0x03F614A0,  # Segment a Post PDU that exceeds the send buffer
    0x03F60D80: 0x03EA5E1C,  # Invoke the group refill callback
    0x03F15DB6: 0x03ED56E8,  # Refill with a full-width body offset
    0x03F15E4E: 0x03ED56E8,  # Offset read into transmit buffer
    0x03ED5730: 0x03EF1F00,  # Select the request by transaction identifiers
    0x03EF1F0A: 0x03ECBB44,  # Pin and resolve request handle
    0x03EF1F54: 0x03ECBA80,  # Query staged body length from request +0x14
    0x03EF1F86: 0x03F44448,  # Copy a bounded slice of the staged body
    0x03F480DA: 0x03ED352C,  # Store base form-data disposition
    0x03F480E4: 0x03ED35B4,  # Store field name separately
    0x03F481C4: 0x03ED35B4,  # Store basename separately
    0x03EB5118: 0x03ECAD10,  # Serialize parameterized disposition
    0x03EB5180: 0x03ECAD10,  # Serialize base disposition in the general header loop
    0x03EF1302: 0x03EBC29C,  # First size lookup for the body member
    0x03EF1322: 0x03EBC29C,  # Repeat the same size lookup after success
    0x03F1F8D2: 0x03F1F4C8,  # Probe the sidecar
    0x03F1F904: 0x03EA5FFC,  # Fall back to directory enumeration
}
OPCODES = {
    0x03E6E51A: bytes.fromhex("4b 21 49 03"),  # Browser pool size, 0x4b << 13
    0x03E75120: bytes.fromhex("00 20 70 47 70 47 70 47"),  # Zero, return, two empty hooks
    0x03E81C48: bytes.fromhex("01 21 89 04"),  # Alternate heap initialization, 1 << 18
    0x03EF0CA4: bytes.fromhex("01 2f 01 d0 03 2f 05 d1"),  # Empty body for codes 1 and 3
    0x03F2ADF0: bytes.fromhex("66 20 00 29 00 d1 6e 20"),  # Select f or n
    0x03F400AE: bytes.fromhex("24 24"),  # File control kind
    0x03F576A8: bytes.fromhex("01 20 20 76"),  # Stage POST code 1
    0x03F48104: bytes.fromhex("66 28"),  # Compare f
    0x03F481E4: bytes.fromhex("00 25"),  # Empty file adds zero bytes
    0x03EEC292: bytes.fromhex("7f 2d"),  # Multipart postfield child index
    0x03F576AE: bytes.fromhex("60 61"),  # Save body at descriptor +0x14
    0x03F11044: bytes.fromhex("f0 b5 16 1c"),  # Handoff entry
    0x03F577EE: bytes.fromhex("28 4a 01 e0"),  # Select the multipart Content-Type literal
    0x03F42286: bytes.fromhex("01 62"),  # Save request handle at session +0xA0
    0x03F422A6: bytes.fromhex("c6 62"),  # Save explicit body at session +0xAC
    0x03ED5712: bytes.fromhex("00 6a"),  # Read the retained request handle
    0x03F32AE0: bytes.fromhex("53 49 60 62 08 31 e1 64"),  # Set request +0x4C from the ROM table
    0x03F32C30: struct.pack("<I", FORM_REQUEST_OPTIONS - 8),
    FORM_REQUEST_OPTIONS + 0x18: bytes(4),  # No form body notification callback
    0x03EF1F50: bytes.fromhex("78 69"),  # Read request +0x14
    0x03EF1F00: bytes.fromhex("ff b5 06 1c 14 1c 1d 1c"),  # Request, offset, count registers
    0x03EF1F16: bytes.fromhex("f8 6c 80 69 00 28 09 d0"),  # Read request +0x4C -> +0x18
    0x03EF1F32: bytes.fromhex("38 69 00 28 0b d0"),  # Select direct copy when request +0x10 is zero
    0x03EF1F60: bytes.fromhex("02 98 00 28 01 d1 38 1c"),  # Null destination queries length
    0x03EF1F6A: bytes.fromhex("bc 42 01 db 00 20 ec e7 60 19 b8 42 00 dd 3d 1b"),
    0x03EF1F80: bytes.fromhex("01 19 02 98 2a 1c"),  # Source + offset, destination, count
    0x03F4444C: bytes.fromhex("8b 5c 83 54"),  # Payload byte read and write
    0x03F1B270: bytes.fromhex("0b 99 88 42 02 d2"),  # Check full PDU length against session limit
    0x03F13396: bytes.fromhex("00 04 00 0c"),  # Narrow explicit body length to 16 bits
    0x03F159F2: bytes.fromhex("00 04 00 0c"),  # Same explicit length conversion in session mode
    0x03F407F2: bytes.fromhex("00 68 00 28 04 d1"),  # Check cached connectionless flag
    0x03F1F08E: bytes.fromhex("00 79 04 28 01 d0 08 28"),  # Bearer class 4 or 8
    0x03FBF858: bytes.fromhex("00 b8 04 00 00 b8 04 00"),  # Default client and server SDU sizes
    0x03F13564: bytes.fromhex("60 60"),  # Store the peer-advertised server receive limit
    0x03F5FD5C: bytes.fromhex("90 b5 0c 20"),  # Read the configured send buffer
    0x03F5FDA8: bytes.fromhex("aa 05 00 00"),  # Default send buffer, 1450
    0x03F1B27C: bytes.fromhex("0e 98 01 7a 00 29 05 d1"),  # Skip single-buffer limit with SAR
    0x03F1B358: bytes.fromhex("0a a9 02 91"),  # Oversize branch
    0x03F15E1A: bytes.fromhex("1b 04 1b 0c"),  # Narrow append offset to 16 bits
    0x03F1B46C: bytes.fromhex("02 20 00 00"),  # WTP size rejection code
    0x03F41510: bytes.fromhex("a0 28 01 d1 0b 25"),  # Map size event to browser reason 11
    0x03EF12E8: bytes.fromhex("00 28 21 d0"),  # Resolver requires a MIME handle
    0x03E73498: bytes.fromhex("00 20 70 47"),  # Alternate provider returns zero
}


def thumb_call_target(image, address):
    high, low = struct.unpack_from("<HH", image, address - ROM_BASE)
    if high & 0xF800 != 0xF000 or low & 0xF800 != 0xF800:
        raise ValueError(f"Expected Thumb BL at 0x{address:08X}")
    delta = ((high & 0x7FF) << 12) | ((low & 0x7FF) << 1)
    if delta & 0x400000:
        delta -= 0x800000
    return address + 4 + delta


def check_bytes(image, address, expected):
    offset = address - ROM_BASE
    if image[offset:offset + len(expected)] != expected:
        raise ValueError(f"Unexpected ROM bytes at 0x{address:08X}")


def audit(image):
    validate_image(image)
    rows = mime_tables(image)["built_in"]
    for index, (mime, callback) in MIME_ROWS.items():
        row = rows[index]
        if (row["mime"], row["class"], row["flags"], row["parser"]) != (
            mime, index, "0002", callback
        ):
            raise ValueError(f"Unexpected MIME row {index}")
    for address, string in (KEYWORDS | STRINGS).items():
        check_bytes(image, address, string.encode("ascii"))
    for address, expected in OPCODES.items():
        check_bytes(image, address, expected)
    for address, target in CALLS.items():
        if thumb_call_target(image, address) != target:
            raise ValueError(f"Unexpected Thumb BL target at 0x{address:08X}")
    return {
        "mime_rows": [rows[index] | {"address": f"0x{BUILTIN_MIME_TABLE + index * 36:08X}"}
                      for index in MIME_ROWS],
        "input_type_strings": {f"0x{address:08X}": string for address, string in KEYWORDS.items()},
        "rom_strings": {f"0x{address:08X}": string for address, string in STRINGS.items()},
        "thumb_calls": {f"0x{address:08X}": f"0x{target:08X}" for address, target in CALLS.items()},
        "instruction_bytes": {f"0x{address:08X}": expected.hex(" ")
                              for address, expected in OPCODES.items()},
    }


def fixture_manifest():
    lines = (FIXTURES / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    manifest = {name: checksum for checksum, name in map(str.split, lines)}
    if list(manifest) != [f"{case}.XHTML" for case in (*CASES, HUB)]:
        raise ValueError("The fixture manifest does not list the seven cases and hub in order")
    for name, checksum in manifest.items():
        data = (FIXTURES / name).read_bytes()
        if not data.isascii() or sha256(data).hexdigest() != checksum:
            raise ValueError(f"The bytes of {name} differ from SHA256SUMS")
    return manifest


def write_fixtures(directory):
    manifest = fixture_manifest()
    directory.mkdir(parents=True, exist_ok=True)
    files = {name: (FIXTURES / name).read_bytes() for name in (*manifest, "SHA256SUMS")}
    for name, data in files.items():
        target = directory / name
        if target.exists() and target.read_bytes() != data:
            raise ValueError(f"Different fixture already exists at {target}")
    for name, data in files.items():
        target = directory / name
        if not target.exists():
            target.write_bytes(data)
    return manifest


def campaign_plan(cases, manifest):
    # Stage S measured 1,329 operations and 167.568 s for one typed XHTML.
    # The optimistic rate here is the L3 38 ms estimate, with UI time separate.
    imports = len(manifest)
    minimum_import = round(imports * 1300 * 0.038)
    reference_import = round(imports * 167.568)
    # The first full import run took about 31 minutes from the post-import
    # browser-ready frame to the foreground WAP document under stock L3.
    cold_browser_seconds = 1900
    estimate = minimum_import + cold_browser_seconds + 180 + 90
    return dict(
        lineage="L3", epoch_policy="runtime-default", fast_nor=False,
        preparation=dict(fixtures=imports, estimated_import_nor=[imports * 1300, imports * 1500],
                         estimated_import_seconds=[minimum_import, reference_import],
                         observed_cold_browser_seconds=cold_browser_seconds, cap_seconds=PREP_SECONDS,
                         ready="fixtures-ready.ppst"),
        cases=[dict(id=case, url="file:" + ROOT + case + ".XHTML", route="native hub link",
                    cold_imports=0, cap_seconds=CASE_SECONDS, optional=case not in DEFAULT_CASES,
                    submission=("local GET through the native file resolver" if case == "F7"
                                else "staged descriptor and network handoff")) for case in cases],
        smoke=dict(cases=["F0", "F2 load"], budget_seconds=600,
                   optimistic_seconds=estimate,
                   estimates="Optimistic import floor plus measured cold WAP startup and case allowances",
                   within_budget=estimate <= 600),
        campaign_cap_seconds=CAMPAIGN_SECONDS,
        network="No OT-756 HTTP/WSP or packet-data bearer emulation found in source or guide evidence",
        fixtures_sha256=manifest,
    )


def add_selection(parser):
    parser.add_argument("--case", action="append", choices=CASES, help="Select cases in campaign order")
    parser.add_argument("--optional", action="store_true", help="Include F6 and F7")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--plan"]:
        argv[0] = "plan"
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("audit", help="Verify the Openwave form and transport ROM anchors (also the default)")
    fixtures = commands.add_parser("fixtures", help="Verify or copy the authored fixture bundle")
    fixtures.add_argument("--out", type=Path, default=FIXTURES)
    plan = commands.add_parser("plan", help="Print the L3 cases and cost without guest execution")
    add_selection(plan)
    for command in ("run", "launch"):
        run = commands.add_parser(command, help="Prepare or resume a campaign from an external OT-756 checkpoint")
        checkpoint_help = "Original seed or post-import .ppst with sibling profile JSON"
        output_help = "Disposable campaign output directory"
        if command == "launch":
            run.add_argument("checkpoint", type=Path, help=checkpoint_help)
            run.add_argument("out", type=Path, help=output_help)
        else:
            run.add_argument("--checkpoint", required=True, type=Path, help=checkpoint_help)
            run.add_argument("--out", required=True, type=Path, help=output_help)
        run.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
        run.add_argument("--resume", action="store_true", help="Keep existing output and skip the clean-run prompt")
        run.add_argument("--smoke", action="store_true", help="Run F0 and stop F2 after loading")
        run.add_argument("--prepare-only", action="store_true", help="Stop after saving the fixtures-ready checkpoint")
        add_selection(run)
    report = commands.add_parser("report", help="Render the campaign ledger from saved receipts")
    report.add_argument("--out", required=True, type=Path)
    trace = commands.add_parser("trace", help="Trace native calls from saved L3 form checkpoints")
    trace.add_argument("--out", required=True, type=Path, help="Existing campaign output directory")
    trace.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    trace.add_argument("--case", action="append", choices=CASES[1:], help="Select cases in campaign order (default F2)")
    trace.add_argument("--seconds", type=int, default=1200, help="Wall cap per L3 button or path probe")
    jar = commands.add_parser("verify-f2-jar", help="Replay F2 and verify the factory JAR multipart part")
    jar.add_argument("--campaign", type=Path, help="Completed L3 campaign with the F2 loaded checkpoint")
    jar.add_argument("--out", type=Path, help="New directory for this probe's receipt and frames")
    jar.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    jar.add_argument("--seconds", type=int, help="Wall cap after each restore (2400 s, or up to 600 s for Task Q)")
    jar.add_argument("--save-handoff", action="store_true", help="Save the staged body and observe the stock handoff (L3 Task Q)")
    jar.add_argument("--plan", action="store_true", help="Print the Task Q plan without restoring or executing firmware")
    copy = commands.add_parser("body-copy-f2-jar", help="Run the isolated L3 Task Q body-copy harness")
    copy.add_argument("--out", required=True, type=Path, help="The verify-f2-jar --save-handoff output directory")
    copy.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    q3 = commands.add_parser("capture-q3-f2-jar", help="Observe native L3 transport from the saved F2 handoff")
    q3.add_argument("--out", type=Path, help="The verify-f2-jar --save-handoff output directory")
    q3.add_argument("--firmware", type=Path, default=os.environ.get("OT756_FIRMWARE"))
    q3.add_argument("--seconds", type=int, default=120, help="Wall cap after restore (1–600 s)")
    q3.add_argument("--plan", action="store_true", help="Print capture points without restoring or executing firmware")
    args = parser.parse_args(argv)
    try:
        if args.command == "fixtures":
            result = write_fixtures(args.out)
        elif args.command in ("run", "launch", "plan"):
            running = args.command != "plan"
            if running and args.firmware is None:
                raise ValueError("Supply --firmware or set OT756_FIRMWARE")
            if running and args.smoke and (args.case or args.optional or args.prepare_only):
                raise ValueError("Use --smoke by itself for case selection")
            requested = args.case or (CASES if args.optional else DEFAULT_CASES)
            cases = tuple(case for case in CASES if case in requested)
            if running and args.smoke:
                cases = ("F0", "F2")
            if running and args.prepare_only:
                cases = ()
            manifest = fixture_manifest()
            result = campaign_plan(cases, manifest)
            if running:
                if args.smoke:
                    result["cases"][1]["submission"] = "load only"
                if args.command == "launch":
                    print("[L3 1/2] Verifying fixtures and estimating work without guest execution.", flush=True)
                    print(json.dumps(result, indent=2), flush=True)
                    print("[L3 2/2] Starting the forms campaign.", flush=True)
                from ot756_campaign.openwave_forms import run_campaign

                return run_campaign(args, cases, manifest, result)
        elif args.command == "report":
            from ot756_campaign.openwave_forms_report import write_report

            print(write_report(args.out), end="")
            return 0
        elif args.command == "verify-f2-jar":
            from ot756_campaign.openwave_body_copy import STAGE_SECONDS, body_copy_plan

            cap = STAGE_SECONDS if args.save_handoff or args.plan else CASE_SECONDS
            args.seconds = cap if args.seconds is None else args.seconds
            if not 0 < args.seconds <= cap:
                raise ValueError(f"Supply a probe cap between 1 and {cap} seconds")
            if args.plan:
                image = args.firmware.read_bytes() if args.firmware else None
                result = body_copy_plan(args.seconds, audit(image) if image is not None else None)
            else:
                if not (args.firmware and args.out and args.campaign):
                    raise ValueError("Supply --campaign, --out and --firmware (or OT756_FIRMWARE)")
                from ot756_campaign.openwave_forms_jar import verify_f2_jar

                return verify_f2_jar(args, fixture_manifest())
        elif args.command == "body-copy-f2-jar":
            if args.firmware is None:
                raise ValueError("Supply --firmware or set OT756_FIRMWARE")
            from ot756_campaign.openwave_body_copy import run_body_copy

            return run_body_copy(args)
        elif args.command == "capture-q3-f2-jar":
            from ot756_campaign.openwave_q3_capture import capture_plan, run_capture

            if args.plan:
                result = capture_plan(args)
            else:
                return run_capture(args)
        elif args.command == "trace":
            if args.firmware is None or not 0 < args.seconds <= CASE_SECONDS:
                raise ValueError(f"Supply the firmware and a trace cap between 1 and {CASE_SECONDS} seconds")
            from ot756_campaign.openwave_forms import trace_saved_cases

            cases = tuple(case for case in CASES if case in (args.case or ("F2",)))
            return trace_saved_cases(args.out, args.firmware, cases, fixture_manifest(), args.seconds)
        else:
            path = os.environ.get("OT756_FIRMWARE")
            if not path:
                raise ValueError("Set OT756_FIRMWARE to the external firmware image")
            result = audit(Path(path).read_bytes())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
