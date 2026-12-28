# RGBJunkie Lights3D for Home Assistant

Control [RGBJunkie Lights3D](https://github.com/RGBJunkie/RGBJunkie-Layout3D) and Turzx Monitor HUD from Home Assistant over your LAN.

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/RGBJunkie/homeassistant-rgbjunkie/actions/workflows/validate.yml/badge.svg)](https://github.com/RGBJunkie/homeassistant-rgbjunkie/actions/workflows/validate.yml)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=rgbjunkie)

Lights3D keeps owning USB. This integration talks to the token-gated Lights3D bridge and, when HUD is running, to HUD’s companion API.

## What you get

- **The whole desk** as one device: on/off, brightness, scene, desk effect, pause, next/previous, health sensors
- **Each controller** as its own device: brightness + effect (including **Use desk effect**)
- **Turzx Monitor HUD** when RGBJunkie HUD is running: panel on/off, brightness, theme, scene, monitoring, next/previous, panel restart

HUD works on its own. Lights3D is optional when HUD is running, and HUD is optional when Lights3D is running.

## Requirements

- Home Assistant **2024.11** or newer on the same network
- The PC’s LAN IP
- **Lights3D** (optional): Home Assistant bridge enabled (**Settings → Remote**), port **14224**, and the token
- **HUD** (optional): RGBJunkie HUD running, companion API on port **14222**

At least one of Lights3D or HUD must be reachable.

## Install with HACS

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Add `https://github.com/RGBJunkie/homeassistant-rgbjunkie` as category **Integration**
3. Install **RGBJunkie Lights3D**
4. Restart Home Assistant
5. **Settings → Devices & services → Add integration → RGBJunkie Lights3D**
6. Enter the PC’s LAN IP. Add port `14224` and the Lights3D token if you use desk lighting. Leave the token empty if this PC only runs HUD.

Or use the My Home Assistant button above after the integration is installed.

## Manual install

1. Copy `custom_components/rgbjunkie` into your Home Assistant `config/custom_components/` folder
2. Restart Home Assistant
3. Add the integration as above

## Lights3D setup

1. Open **Settings → Remote** in Lights3D
2. Turn on **Allow Home Assistant to control this desk**
3. Copy the token
4. Use this PC’s LAN IP (not `127.0.0.1` unless Home Assistant runs on the same machine)

Leave the bridge off when you are not using Home Assistant.

## Entities

| Area | Entities |
| --- | --- |
| Desk | Light (on/off + brightness), Scene select, Effect select, Paused switch, Next/Previous effect & scene, Devices online/total, Effect FPS |
| Each device | Brightness light, Effect select |
| HUD (Turzx Monitor) | Light (monitoring + brightness), Theme select, Scene select, Monitoring switch, Next/Previous theme & scene, Theme/Scene/Monitoring/Panels online sensors, Restart panel |

State refreshes about every 2 seconds. Scene and effect lists come from Lights3D’s catalogs.

HUD is RGBJunkie HUD for TURZX / Turing smart screens. Leave HUD running (tray is fine). The integration talks to HUD’s companion API on port **14222**. That API listens on the PC itself; Home Assistant on another machine needs that port reachable. If HUD is closed, desk entities keep working and HUD entities stay unavailable until HUD is back. If Lights3D is closed, HUD entities keep working and desk entities stay unavailable until Lights3D is back.

Existing setups with host, port `14224`, and token keep working. You do not need to remove and re-add the integration.

## Troubleshooting

- **Could not reach Lights3D or HUD**: Lights3D bridge off, HUD not running, wrong IP, or firewall blocking TCP `14224` / `14222`
- **Token rejected**: copy a fresh token from **Settings → Remote**, or use **Reconfigure** / reauth on the integration
- **Empty scene/effect lists**: wait a few polls after Lights3D finishes loading, or restart Lights3D with the bridge on
- **Off then on jumps to a low brightness**: fixed in current builds; update Lights3D and this integration

More detail: [INFO.md](INFO.md)

## Support

- Lights3D app: [RGBJunkie-Layout3D issues](https://github.com/RGBJunkie/RGBJunkie-Layout3D/issues)
- This integration: [Issues](https://github.com/RGBJunkie/homeassistant-rgbjunkie/issues)

## License

MIT
