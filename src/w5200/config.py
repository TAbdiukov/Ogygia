from pathlib import Path
import json
import copy
from .timing import normalize_tick_hz

DEFAULT = {
    "boot": {"entry_offset": 0x4008, "format": "auto", "entry": None, "thumb": False, "image_base": None,
             "cpsr_offset": 0x409C, "continuation_offset": 0x4338, "assertions": True},
    "cpu": {"model": "TI925T", "native_hooks": "auto", "halfword_policy": "bytewise-scoped", "halfword_file_offsets": [0x1FEFA8, 0x1FEFFC],
            "thumb_bx_pc_policy": "word-align-scoped", "thumb_bx_pc_file_offsets": [0x22596E]},
    "memory": {"sram_base": 0xFE0000, "sram_size": 0x10000, "ram_base": 0x8000000,
               "ram_size": 0x17A47C, "poison": 0xA5, "hle_base": 0x70000000, "hle_size": 0x10000,
               "sram_permissions": "rwx", "ram_permissions": "rwx", "image_permissions": "rwx", "shared": [[0x40000000, 0x5000]]},
    "diagnostics": {"rtos_detail": False},
    "scheduler": {"quantum": 100000, "stack_alignment": 8, "max_quanta": 2000},
    "timer": {"callback": 0x1028991, "tick_hz": "650/3", "quanta_per_tick": 10, "enabled": True},
    "mmio": {"gpio_latches": True, "lcd_data_context": False, "native_audio_worker": True, "unsupported_smaf_failure": True, "null_text_store": True, "null_ringtone_store": True, "default": 0, "poll_limit": 10000, "shared_handshake": True, "dsp_init_completion": True, "defaults": {}, "clock_delay_reads": 2,
             "ranges": [[0x80450000,0x8000],[0x80460000,0x8000]], "pages": [0x10000000,0x18000000,0x20000000,0x80000000,0x80040000,0x80100000,
                       0x80140000,0x80180000,0x801C0000,0x80200000,0x80240000,0x80280000,
                       0x80380000,0x803C0000,0x80400000,0x8047F000,0x804C0000,0xC0000000,0xC0001000,0xC0002000]},
    "display": {"startup_logo": True, "framebuffer": 0xFEE880, "width": 128, "height": 128, "bpp": 2,
                "flush": 0x11C189C, "scale": "auto", "bit_order": "lsb", "palette": [255,170,85,0],
                "secondary_framebuffer": 0xFEF880, "secondary_width": 96, "secondary_height": 64,
                "secondary_flush": 0x11C78F8, "show_secondary": True, "plane_order": [0,1], "dump_frames": True, "secondary_bpp": 1, "secondary_bit_order": "lsb", "secondary_palette": [255,0], "secondary_plane_order": [0]},
    "input": {"callback": 0x104C679, "message_id": 0x1A01, "destination": 64, "allow_any": False, "numpad_arrangement": "phone", "bindings": [], "virtual_rows": []},
    "at": {"enabled": True},
    "audio": {"enabled": True, "volume": 0.25, "playback": True, "keyclick_fallback": True, "sample_rate": 22050, "click_frequency": 1000, "click_duration_ms": 45, "wav_dump": True, "smaf_scores": True},
    "sim": {"presence_detection": True, "inserted": False, "operator_name": "NTS", "imsi": "001010123456789", "iccid": "89010000000000000001", "pin": "1234", "pin_required": False, "service_quantum": 1000},
    "network": {"local_registration": True},
    "battery": {"full": True},
    "nvram": {"base": 0x1700000, "size": 0x100000, "sector_size": 0x10000, "path": "phone.nv", "fresh": False, "read_only": False},
    "hle": {"services": {}, "quarantine_tasks": []},
    "milestones": {"gui_entry": 0x1144086, "gui_loop": 0x1143020},
}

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
    if config["display"]["height"] % 8: raise ValueError("display height must be divisible by 8")
    if config["timer"]["quanta_per_tick"] <= 0:
        raise ValueError("timer.quanta_per_tick must be positive")
    return config
