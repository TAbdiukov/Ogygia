"""Host keyboard policy shared by phone-specific input adapters."""

# PC numpad rows descend 7..9, 4..6, 1..3; phone rows ascend 1..3,
# 4..6, 7..9. This changes host key assignment, never guest key codes.
PHONE_NUMPAD_DIGITS = {7: 1, 8: 2, 9: 3, 4: 4, 5: 5, 6: 6,
                       1: 7, 2: 8, 3: 9, 0: 0}


def numpad_digit(number, arrangement="phone"):
    if arrangement not in ("phone", "original"):
        raise ValueError("Numpad arrangement must be phone or original")
    return PHONE_NUMPAD_DIGITS[number] if arrangement == "phone" else number


def numpad_volume(operation, arrangement="phone"):
    """Volume direction for the PC numpad's upper minus/lower plus keys."""
    if arrangement not in ("phone", "original"):
        raise ValueError("Numpad arrangement must be phone or original")
    if operation not in ("+", "-"):
        raise ValueError("Numpad volume operation must be + or -")
    up = (operation == "+") == (arrangement == "original")
    return "up" if up else "down"
