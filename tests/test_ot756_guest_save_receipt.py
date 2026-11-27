import pytest

from scripts.ot756_guest_save_receipt import check_guest_save_receipt


@pytest.fixture
def receipt():
    return dict(status="PASS", durable=True, verification_complete=True,
                accepted=305, verified=305, sha256="source-digest")


@pytest.mark.parametrize("extra_fields", [{}, {"java_install_requested": False}])
def test_guest_save_accepts_receipt_without_install_request(receipt, extra_fields):
    check_guest_save_receipt(dict(receipt, **extra_fields), size=305, sha256="source-digest")


@pytest.mark.parametrize("extra_fields, message", [
    ({"java_install_requested": True}, "requested a Java installation"),
    ({"verification_complete": False}, "did not complete native verification"),
    ({"verified": 304}, "differs from the source archive"),
    ({"sha256": "wrong-digest"}, "differs from the source archive"),
])
def test_guest_save_rejects_incorrect_receipt(receipt, extra_fields, message):
    with pytest.raises(ValueError, match=message):
        check_guest_save_receipt(dict(receipt, **extra_fields), size=305, sha256="source-digest")
