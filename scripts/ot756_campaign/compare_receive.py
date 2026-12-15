"""Compare completed OT-756 receive receipts and independently reloaded NOR banks."""

import argparse
import json
import os
from pathlib import Path

from settle_and_compare import compare_warm_banks, digest, flash, load_bank, validate_image, volume_inventory


def read_result(receipt_path, backing, firmware):
    row = json.loads(receipt_path.read_text(encoding="utf8"))
    if row["status"] != "passed":
        raise ValueError(f"{receipt_path} has no completed receive to compare")
    image = load_bank(firmware, backing)
    if digest(image[:flash.BANK_SIZE]) != row["committed_nor_sha256"]:
        raise ValueError(f"{backing} does not match its receipt's committed NOR bank")
    return row, image


def close_sequence(row):
    return [(event["event"], event["operand"]) for event in row["native_events"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_receipt", type=Path)
    parser.add_argument("reference_backing", type=Path)
    parser.add_argument("stock_receipt", type=Path)
    parser.add_argument("stock_backing", type=Path)
    parser.add_argument("--plan", action="store_true", help="Describe the read-only comparison")
    args = parser.parse_args()
    if args.plan:
        print("Check completed receipts, reopen both committed backings and compare native directory records.")
        print("Classify changed payloads, file IDs, packed clock words and physical allocation.")
        return

    firmware = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(firmware)
    reference, left = read_result(args.reference_receipt, args.reference_backing, firmware)
    stock, right = read_result(args.stock_receipt, args.stock_backing, firmware)
    evidence = compare_warm_banks(left, right)
    expected = reference["destination"]
    target = evidence.get("file_differences", {}).get(expected)
    java_visits = [{key: row["visits"][key] for key in ("java_archive", "java_notification")}
                   for row in (reference, stock)]
    # Payload digests also exist as input identifiers. Require the L3 cold read
    # receipt and use the fresh-bank inventory to verify the L2/L3 comparison.
    target_equal = bool(target and all(row and row["sha256"] == reference["sha256"] for row in target))
    if not target and "file_differences" in evidence:
        _, inventory = volume_inventory(right)
        target_equal = inventory["files"].get(expected, {}).get("sha256") == reference["sha256"]

    same_target_semantics = (stock["destination"] == expected and target_equal
                             and stock.get("cold_nor_readback_sha256") == reference["sha256"]
                             and close_sequence(stock) == close_sequence(reference)
                             and all(not any(visits.values()) for visits in java_visits))
    print(json.dumps(dict(destination=[expected, stock["destination"]],
                          file_ids=[reference["file_id"], stock["file_id"]],
                          close_sequences=[close_sequence(reference), close_sequence(stock)],
                          java_visits=java_visits, target_payload_matches=target_equal,
                          same_target_semantics=same_target_semantics,
                          stock_cold_sha256=stock.get("cold_nor_readback_sha256"),
                          bank_comparison=evidence), indent=2))
    return 0 if same_target_semantics else 1


if __name__ == "__main__":
    raise SystemExit(main())
