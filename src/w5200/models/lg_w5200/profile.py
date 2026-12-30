"""W5200 defaults, including firmware-specific addresses and policies."""
from dataclasses import asdict
from phoneemu.sim_card import LocalSIMProfile

DEFAULT = {
    "boot": {"entry_offset": 0x4008, "format": "auto", "entry": None, "thumb": False, "image_base": None,
             "cpsr_offset": 0x409C, "continuation_offset": 0x4338, "assertions": True},
    "cpu": {"model": "TI925T", "native_hooks": "auto", "halfword_policy": "bytewise-scoped", "halfword_file_offsets": [0x1FEFA8, 0x1FEFFC],
            "thumb_bx_pc_policy": "word-align-scoped", "thumb_bx_pc_file_offsets": [0x22596E]},
    "memory": {"sram_base": 0xFE0000, "sram_size": 0x10000, "ram_base": 0x8000000,
               "ram_size": 0x17A47C, "poison": 0xA5, "hle_base": 0x70000000, "hle_size": 0x10000,
               "sram_permissions": "rwx", "ram_permissions": "rwx", "image_permissions": "rwx", "shared": [[0x40000000, 0x5000]]},
    "diagnostics": {"rtos_detail": False},
    "scheduler": {"quantum": 100000, "realtime_quantum": 10000, "stack_alignment": 8, "max_quanta": 2000},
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
    "audio": {"enabled": True, "volume": 0.25, "playback": True, "keyclick_fallback": True, "sample_rate": 22050, "click_frequency": 1000, "click_duration_ms": 45, "wav_dump": True, "smaf_scores": True},
    "sim": {"presence_detection": True, **asdict(LocalSIMProfile()), "service_quantum": 1000},
    "network": {"local_registration": True},
    "battery": {"full": True},
    "nvram": {"base": 0x1700000, "size": 0x100000, "sector_size": 0x10000, "path": "w5200.nv", "fresh": False, "read_only": False},
    "hle": {"services": {}, "quarantine_tasks": []},
    "milestones": {"gui_entry": 0x1144086, "gui_loop": 0x1143020},
}
