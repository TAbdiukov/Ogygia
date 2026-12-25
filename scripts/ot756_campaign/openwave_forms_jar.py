"""Verify the factory GulosTale archive in a single native F2 submission."""

from audit_ot756_openwave_forms import ACTION
from audit_ot756_provider_receive import digest
from ot756.firmware import validate_image
from ot756_campaign.openwave_forms import (
    OBSERVED_ERRORS, Budget, FormRun, confirm_typed_value, file_text_control, l3_profile, new_row, restored,
)
from ot756_campaign.openwave_forms_report import read_object
from ot756_campaign.openwave_forms_trace import record_native
from ot756_campaign.receive_campaign import GULOS_END, GULOS_SHA, GULOS_START, atomic_json


JAR_URI = "file:/UD/JAVA/A5173381.JAR"
JAVA_SITES = {
    0x03EC6FC0: "java-archive-handler",
    0x03EC6F04: "java-descriptor-handler",
    0x03F47738: "java-staging",
    0x03F47B68: "java-stage-validation",
    0x03F47A38: "java-continuation",
    0x03B025BC: "java-notification",
}


def read_uintvar(body, offset):
    value = 0
    for index, byte in enumerate(body[offset:offset + 5], offset + 1):
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80 and value <= 0xFFFFFFFF:
            return value, index
        if not byte & 0x80:
            break
    raise ValueError("Invalid WAP multipart length")


def compare_jar_part(body, expected):
    """Decode the length-delimited single part emitted by the F2 builder."""
    result = dict(body_bytes_read=len(body), exact_match=False)
    try:
        count, offset = read_uintvar(body, 0)
        if count != 1:
            raise ValueError(f"Expected one multipart part, observed {count}")
        header_length, offset = read_uintvar(body, offset)
        length, offset = read_uintvar(body, offset)
        start = offset + header_length
        if not header_length or start + length != len(body):
            raise ValueError("Multipart part lengths do not cover the staged body")
    except ValueError as error:
        return result | {"diagnostic": str(error)}
    part = body[start:]
    return result | dict(part_offset=start, part_length=length, part_sha256=digest(part),
                         exact_match=part == expected)


def jar_verdict(probe):
    staged = probe.get("staged", {})
    part = staged.get("body_verification", {})
    native = probe.get("native_trace", {})
    hits = native.get("hits", {})
    monitored = native.get("monitored", {})
    java_hits = {site: hits.get(f"0x{address:08X}", 0) for address, site in JAVA_SITES.items()}
    java_covered = all(monitored.get(f"0x{address:08X}") == site for address, site in JAVA_SITES.items())
    checks = {
        "native_file_lookup": JAR_URI in probe.get("lookup_urls", []),
        "multipart_post": staged.get("method") == "POST" and staged.get("url") == ACTION
        and any(header.get("name") == "Content-Type" and header.get("value") == "application/vnd.wap.multipart.form-data"
                for header in staged.get("headers", [])),
        "exact_jar_part": bool(part.get("exact_match")) and part.get("body_bytes_read") == staged.get("body_length"),
        "network_boundary": probe.get("status") == "NETWORK ENTRY",
        "zero_java_import_hits": java_covered and not any(java_hits.values()),
    }
    return dict(passed=all(checks.values()), checks=checks, java_import_hits=java_hits)


def verify_f2_jar(args, manifest):
    """Restore the clean campaign's F2 load and use the native editor and Submit."""
    firmware = args.firmware.resolve()
    image = firmware.read_bytes()
    validate_image(image)
    factory_jar = image[GULOS_START:GULOS_END]
    if digest(factory_jar) != GULOS_SHA:
        raise ValueError("The firmware image does not contain the expected factory JAR")

    directory = args.campaign.resolve()
    identity = read_object(directory / "plan.json", {}).get("identity", {})
    if identity.get("firmware_sha256") != digest(image) or identity.get("fixtures_sha256") != manifest:
        raise ValueError("The firmware or fixtures differ from the saved campaign")
    profile, work = l3_profile(directory / "fixtures-ready.json")
    case_dir = directory / "F2"
    checkpoint = case_dir / "loaded.ppst"
    previous = read_object(case_dir / "results.json", {})
    checksum = digest(checkpoint.read_bytes())
    if previous.get("case") != "F2" or previous.get("loaded_sha256") != checksum:
        raise ValueError("The F2 load checkpoint differs from its campaign receipt")

    output = args.out.resolve()
    output.mkdir(parents=True)
    path = output / "results.json"
    row = new_row("F2")
    probe = dict(path_probe=JAR_URI)
    receipt = dict(lineage="L3", case="F2", source_checkpoint=str(checkpoint), checkpoint_sha256=checksum,
                   firmware_sha256=identity["firmware_sha256"], seconds=args.seconds, jar_uri=JAR_URI,
                   expected_length=len(factory_jar), expected_sha256=GULOS_SHA, submission=probe)
    try:
        with restored(firmware, profile, checkpoint, output) as machine:
            session = FormRun(machine, work, output, row, "F2", Budget(None, "F2 JAR", args.seconds),
                              inspect_staged_body=lambda body: compare_jar_part(body, factory_jar))
            _, tags = session.document_tags()
            control = file_text_control(tags)
            submit = next((tag for tag in tags if tag["kind"] == 0x23), None)
            if control is None or submit is None:
                raise ValueError("The loaded F2 document has no file field or Submit control")
            with record_native(session, "path", probe.setdefault("native_trace", {}), extra_sites=JAVA_SITES):
                session.focus_index(control["index"])
                probe["input"] = confirm_typed_value(session, control, JAR_URI, path_probe=True)
                entered = probe["input"]
                if entered["status"] == "CHANGED" and entered.get("after_text") == JAR_URI and session.browser_document():
                    session.submit(submit["index"], probe)
                else:
                    probe["status"] = "VALUE NOT CONFIRMED"
    except OBSERVED_ERRORS as error:
        probe.update(status="INCOMPLETE", diagnostic=str(error))
    except KeyboardInterrupt:
        probe["status"] = "PAUSED"
        raise
    finally:
        receipt.update(verification=jar_verdict(probe), lcd=row["lcd"], contacts=row["contacts"])
        atomic_json(path, receipt)
    verdict = receipt["verification"]
    print(f"[L3 F2 JAR] {'PASS' if verdict['passed'] else 'UNVERIFIED'} · {probe.get('status')} · {path}", flush=True)
    if verdict["passed"]:
        part = probe["staged"]["body_verification"]
        print(f"{part['part_length']:,} exact JAR bytes, SHA-256 {part['part_sha256']}, zero Java import hits.")
    else:
        print("Unverified checks: " + ", ".join(key for key, passed in verdict["checks"].items() if not passed))
    return 0 if verdict["passed"] else 2
