import json

import pytest

from scripts.ot756_campaign import task_h_large as h3


def test_h3_counts_only_completed_collection_passes():
    changes = [
        (5, 1, 3), (1, 2, 3), (2, 5, 4),
        (5, 1, 10), (1, 2, 10), (2, 3, 11), (3, 4, 39), (4, 5, 40),
        (5, 1, 60), (1, 2, 60), (2, 3, 61), (3, 4, 79), (4, 5, 80),
    ]
    assert h3.collection_windows(changes, 100) == [
        dict(start=10, idle=40, operations=30),
        dict(start=60, idle=80, operations=20),
    ]
    with pytest.raises(ValueError, match="still active"):
        h3.collection_windows(changes[:-1], 100)


def test_h3_reports_same_bytes_and_actual_cost_deltas_offline(tmp_path, monkeypatch):
    payload = b"fixture"
    checksum = h3.digest(payload)
    case = h3.BY_ID["C7"]
    identity = dict(checkpoint="seed")
    backing = tmp_path / "bridge-0.nv"
    backing.write_bytes(b"cold backing")
    cold = dict(id=0x80000678, sha256=checksum, record=bytes(76).hex())
    baseline = dict(file_id=0x80000677, nor_operations=120_125, reclaim_operations=55_552,
                    transfer_only_operations=64_573, seconds=5_551.558, sha256=checksum,
                    collection_windows=[dict(operations=27_040), dict(operations=28_512)],
                    record=(bytes(27) + b"\xe0" + bytes(48)).hex())
    receipt = dict(status="PASS", durable=True, verification_complete=True, accepted=len(payload),
                   verified=len(payload), sha256=checksum, path=case.destination, file_id=cold["id"],
                   native_flush_history=[dict(finished=9, busy={"0": 1}), dict(finished=10, busy={"0": 1})])
    finished = dict(identity=identity, cold_backing=backing.name, cold_backing_sha256=h3.digest(backing.read_bytes()),
                    native_receipt=receipt, visits=dict.fromkeys(h3.WATCH, 0), storage=[0, 5],
                    changes=[], nor_operations=62_201, seconds=3_000.0)

    monkeypatch.setattr(h3, "load_bank", lambda firmware, path: path.read_bytes())

    def read_document(bank, requested, expected):
        assert (bank, requested, expected) == (b"cold backing", case.destination, payload)
        return cold, {case.destination: cold}

    monkeypatch.setattr(h3, "cold_document", read_document)
    assert h3.publish_comparison(tmp_path, finished, b"firmware", case, payload, baseline, identity) == 0
    result = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert result["cold_sha256"] == checksum
    assert result["delta_h3_minus_c7"] == dict(total=-57_924, collection=-55_552, outside_collection=-2_372)
    assert result["prediction"]["outside_delta"] == 201
    assert result["prediction"]["collection_passes_match"] is False
    assert result["file_id_class_matches"] and not result["file_id_equal"]
    assert result["record_changed_offsets"] == [27]
    assert "H3 minus C7" in (tmp_path / "comparison.md").read_text(encoding="utf-8")

    backing.write_bytes(b"different cold backing")
    with pytest.raises(ValueError, match="differs from its completion receipt"):
        h3.publish_comparison(tmp_path, finished, b"firmware", case, payload, baseline, identity)
