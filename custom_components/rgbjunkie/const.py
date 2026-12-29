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
