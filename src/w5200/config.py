"""W5200 host configuration; model defaults live beside its hardware definition."""
from pathlib import Path
import json
import copy
from .timing import normalize_tick_hz

from .models.lg_w5200.profile import DEFAULT

def merge(target, source, path=""):
    if not isinstance(source,dict): raise ValueError(f"{path or 'profile'} must be a table/object")
    for key, value in source.items():
        if key not in target:
            raise ValueError(f"Unknown config key: {path}{key}")
        if isinstance(value, dict) and isinstance(target[key], dict) and key not in {"services", "defaults"}:
            merge(target[key], value, path + key + ".")
        else:
            if isinstance(target[key],dict) and not isinstance(value,dict): raise ValueError(f"{path}{key} must be a table/object")
            target[key] = value

def validate_scale(value):
    if value != "auto" and (type(value) is not int or not 1 <= value <= 16):
        raise ValueError('display.scale must be "auto" or an integer from 1 to 16')
    return value


def load_config(path=None, overrides=()):
    config = copy.deepcopy(DEFAULT)
    if path:
        p = Path(path)
        if p.suffix.lower() == ".toml":
            import tomllib
            data = tomllib.loads(p.read_text(encoding="utf8"))
        else:
            data = json.loads(p.read_text(encoding="utf8"))
        merge(config, data)
    for assignment in overrides:
        key, value = assignment.split("=", 1)
        try:
            value = json.loads(value)
        except ValueError:
            try: value = int(value, 0)
            except ValueError: pass
        keys = key.split(".")
        obj = config
        for k in keys[:-1]:
            if not isinstance(obj,dict) or k not in obj: raise ValueError(f"Unknown config key: {key}")
            obj = obj[k]
        if keys[-1] not in obj: raise ValueError(f"Unknown config key: {key}")
        obj[keys[-1]] = value
    return validate_config(config)


def validate_config(config):
    """Validate a complete configuration, including imported device settings."""
    for section,fields in DEFAULT.items():
        if not isinstance(config[section],dict): raise ValueError(f"{section} must be a table/object")
        for field,expected in fields.items():
            value=config[section][field]
            if (section,field) == ("timer","tick_hz"):
                config[section][field] = normalize_tick_hz(value)
                continue
            if (section,field) == ("display","scale"):
                validate_scale(value)
                continue
            if isinstance(expected,float) and type(value) in (int,float): value=config[section][field]=float(value)
            if expected is not None and type(value) is not type(expected):
                raise ValueError(f"{section}.{field} must be {type(expected).__name__}")
    from .input import validate_numpad_arrangement
    validate_numpad_arrangement(config["input"]["numpad_arrangement"])
    if config["cpu"]["native_hooks"] not in ("auto","python","native"): raise ValueError("cpu.native_hooks must be auto, python, or native")
    if config["cpu"]["model"] not in ("TI925T","ARM926"): raise ValueError("Unsupported CPU model")
    if config["cpu"]["halfword_policy"] not in ("strict","bytewise-scoped"): raise ValueError("Unsupported halfword policy")
    if config["cpu"]["thumb_bx_pc_policy"] not in ("strict", "word-align-scoped"):
        raise ValueError("cpu.thumb_bx_pc_policy must be strict or word-align-scoped")
    for key in ("sram_size", "ram_size", "hle_size"):
        if config["memory"][key] <= 0: raise ValueError(f"memory.{key} must be positive")
    if config["sim"]["service_quantum"] <= 0: raise ValueError("sim.service_quantum must be positive")
    if config["scheduler"]["quantum"] <= 0: raise ValueError("quantum must be positive")
    if config["scheduler"]["realtime_quantum"] <= 0: raise ValueError("realtime_quantum must be positive")
    if config["display"]["height"] % 8: raise ValueError("display height must be divisible by 8")
    if config["timer"]["quanta_per_tick"] <= 0:
        raise ValueError("timer.quanta_per_tick must be positive")
    return config
