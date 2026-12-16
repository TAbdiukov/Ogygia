"""Phase 6A case ordering, bounded reads, and ledger evidence rules."""

from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def campaign(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from ot756_campaign import receive_campaign
    return receive_campaign


def test_modes_and_optional_case_order(campaign):
    args = SimpleNamespace(mode="quick", durable_cases=("C4b",), include_large=False,
                           include_java=False, control=False)
    cases = campaign.selected_cases(args)
    assert [case.id for case in cases] == ["C2", "C4a", "C4b", "C4c", "C3a", "C3b", "C3c", "C3d", "C5"]
    assert [case.id for case in cases if campaign.mode_for(args, case) == "DURABLE"] == ["C2", "C4b"]
    args.include_large = args.include_java = args.control = True
    cases = campaign.selected_cases(args)
    assert [case.id for case in cases[-3:]] == ["C7", "C6", "C1"]
    assert campaign.mode_for(args, campaign.BY_ID["C7"]) == "DURABLE"
    args.mode = "durable"
    assert all(campaign.mode_for(args, case) == "DURABLE" for case in cases)


@pytest.mark.parametrize("bad_eof", [False, True])
def test_large_readback_chunks_and_checks_eof_before_claiming_a_hash(campaign, bad_eof):
    from hashlib import sha256

    payload = b"original" * 143
    position = 0
    read_sizes = []
    closed = []

    def checked(label, address, *args, **kwargs):
        nonlocal position
        if address == campaign.OPEN:
            return [b"\x00"]
        if address == campaign.CLOSE:
            closed.append(label)
            return []
        assert address == campaign.READ
        read_sizes.append(args[2])
        if label.endswith("-eof"):
            return [bytes([bad_eof, 0, 0, 0])]
        block = payload[position:position + args[2]]
        position += len(block)
        return [len(block).to_bytes(4, "little"), block]

    reader = SimpleNamespace(scratch=0x1000, lookup=lambda label, path: 0x80000677, checked=checked,
                             state={"active": None})
    if bad_eof:
        with pytest.raises(ValueError, match="bytes or EOF differ"):
            campaign.Receive.read_through_eof(reader, "early", "/UD/HTML/FX.XHTML", payload)
    else:
        assert campaign.Receive.read_through_eof(reader, "early", "/UD/HTML/FX.XHTML", payload) == (
            0x80000677, sha256(payload).hexdigest())
    assert read_sizes == [512, 512, len(payload) - 1024, 1]
    assert closed == ["early-close"]


def test_smoke_ledger_distinguishes_capped_durable_case_from_proof(campaign, tmp_path):
    case = campaign.BY_ID["C2"]
    config = dict(firmware_sha256="fw", checkpoint_sha256="checkpoint", revision="rev", smoke=True,
                  cases={"C2": {"estimate": {"transfer_only": [8891, 10745]}}})
    record = dict(status="SMOKE CAP", requested_proof="DURABLE", blocked_call="end-of-body",
                  total={"nor_operations": 64, "wall_seconds": 6.5}, moments={})
    campaign.ledger(SimpleNamespace(out=tmp_path), config, (case,), {"C2": record})
    lines = (tmp_path / "receive-ledger.md").read_text(encoding="utf-8").splitlines()
    row = next(line for line in lines if line.startswith("| L3 DURABLE C2"))
    assert "| — | — | — / 64 |" in row
    assert row.endswith("| SMOKE CAP |")
    assert len(lines) <= 120
