"""Pure scalar checks shared only by model-owned validation code."""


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
