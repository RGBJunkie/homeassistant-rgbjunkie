"""Constants for the RGBJunkie Home Assistant integration."""

from homeassistant.const import Platform

DOMAIN = "rgbjunkie"
DEFAULT_PORT = 14224
DEFAULT_HUD_PORT = 14225
DEFAULT_NAME = "RGBJunkie Desk"
DEFAULT_HUD_NAME = "RGBJunkie HUD"
USE_DESK_EFFECT = "Use desk effect"
CONF_TOKEN = "token"
CONF_HUD_PORT = "hud_port"
CONF_HUD_TOKEN = "hud_token"
GROUP_LIGHTS = "lights"
GROUP_HUD = "hud"
SCAN_INTERVAL_SECONDS = 2
# When one app hangs instead of answering, wait this long before asking it again,
# so it never slows down updates from the other one.
SLOW_RETRY_SECONDS = 15
# A bridge can answer 401 for a moment while the app is starting. Try the same
# token again before asking Home Assistant for a new one.
AUTH_RETRY_ATTEMPTS = 3
AUTH_RETRY_DELAY_SECONDS = 0.5
# Ask HUD for PC sensors every few status polls (about every 6 s). With no theme
# showing sensors, HUD itself reads the hardware about every 5 s.
HUD_SENSOR_TICKS = 3
# The main reading of each kind, as HUD's bridge marks them with a role: the name
# Home Assistant gives it, and whether it starts switched on. Every other reading
# HUD sends starts switched off, so the recorder only keeps what people use.
HUD_SENSOR_ROLES: dict[str, tuple[str, bool]] = {
    "cpu_load": ("CPU load", True),
    "cpu_temp": ("CPU temperature", True),
    "cpu_clock": ("CPU clock", True),
    "cpu_power": ("CPU power", True),
    "gpu_load": ("GPU load", True),
    "gpu_temp": ("GPU temperature", True),
    "gpu_hotspot_temp": ("GPU hot spot temperature", True),
    "gpu_memory_temp": ("GPU memory temperature", True),
    "gpu_clock": ("GPU clock", True),
    "gpu_power": ("GPU power", True),
    "gpu_fan": ("GPU fan", True),
    "gpu_memory_used": ("GPU memory used", True),
    "gpu_memory_total": ("GPU memory total", False),
    "gpu_memory_load": ("GPU memory load", False),
    "memory_load": ("Memory load", True),
    "memory_used": ("Memory used", True),
    "memory_available": ("Memory available", True),
    "motherboard_temp": ("Motherboard temperature", False),
    "vrm_temp": ("VRM temperature", False),
    "network_download": ("Network download", True),
    "network_upload": ("Network upload", True),
    "boot_time": ("Last boot", True),
}
# Pictures kept in memory, so opening a gallery again is instant.
MAX_PICTURES = 400

PLATFORMS: list[Platform] = [
    Platform.LIGHT,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.IMAGE,
    Platform.MEDIA_PLAYER,
]
