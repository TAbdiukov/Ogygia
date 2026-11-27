"""Check the native receipt before retaining an OT-756 guest-save probe backing."""


def check_guest_save_receipt(receipt, *, size, sha256):
    if receipt["status"] != "PASS" or not (receipt["durable"] and receipt["verification_complete"]):
        raise ValueError("Guest save did not complete native verification")
    if receipt["accepted"] != size or receipt["verified"] != size or receipt["sha256"] != sha256:
        raise ValueError("Guest save receipt differs from the source archive")
    # NativeFileTransfer emits this field only for Java-package operations.
    if receipt.get("java_install_requested", False):
        raise ValueError("Guest save requested a Java installation")
