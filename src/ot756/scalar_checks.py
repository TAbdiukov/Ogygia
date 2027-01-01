"""Pure scalar checks shared only by model-owned validation code."""


def u16_tuple(words):
    """Fresh exact tuple/word scan; unsupported companions retain Python."""
    from .clock_history import get_validator
    validator = get_validator()
    scan = getattr(validator, 'u16_tuple', None)
    if scan is not None and scan(words) == 1:
        return True
    return type(words) is tuple and all(type(v) is int and 0 <= v <= 0xFFFF for v in words)


def nonnegative_integer_fields(record, fields):
    """Check every selected value without conversion, foreign ordering or cache.

    The caller validates its exact record schema before selecting these keys.
    Missing keys retain the ordinary KeyError; an earlier invalid value still
    short-circuits before any later key or comparison is touched.
    """
    for key in fields:
        value = record[key]
        if type(value) is not int or value < 0:
            return False
    return True
