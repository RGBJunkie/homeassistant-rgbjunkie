# RGBJunkie for Home Assistant

Control [RGBJunkie Lights3D](https://github.com/RGBJunkie/RGBJunkie-Layout3D) and RGBJunkie HUD from Home Assistant over your LAN.

Setup guide: [rgbjunkie.com/RGBJunkieHomeAssistant](https://www.rgbjunkie.com/RGBJunkieHomeAssistant/)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/RGBJunkie/homeassistant-rgbjunkie/actions/workflows/validate.yml/badge.svg)](https://github.com/RGBJunkie/homeassistant-rgbjunkie/actions/workflows/validate.yml)

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=rgbjunkie)

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/N0S024BG65)

Lights3D and HUD each have a Home Assistant bridge with its own token. One RGBJunkie entry per PC reads both.

## What you get

- **The whole desk** as one device: on/off, brightness, scene, desk effect, pause, next/previous, health sensors
- **Each controller** as its own device: brightness + effect (including **Use desk effect**)
- **HUD** as one device: every panel on/off, brightness, scene, next/previous, and your **PC's sensors** (CPU, GPU, memory, network and more)
- **Each HUD panel** as its own device: on/off, brightness, theme, and restart on serial panels
- **Two dashboard cards**: one to control a desk, device, or panel, and one with your effects, scenes, or themes as pictures

Use Lights3D, HUD, or both. If one is closed, the other keeps working.

The integration page lists devices in two groups, **Lights3D** and **HUD**. You can rename a group. If you delete one while its token is still set, it comes back. Groups need Home Assistant **2025.3** or newer. Older versions show one list.

## Requirements

- Home Assistant **2024.11** or newer on the same network
- The PC’s LAN IP
- **Lights3D**, **HUD**, or both, with Home Assistant allowed in **Settings → Remote** and the token from there

Lights3D uses port **14224**. HUD uses port **14225** and needs version **0.3.36** or newer.

## Install with HACS

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Add `https://github.com/RGBJunkie/homeassistant-rgbjunkie` as category **Integration**
3. Install **RGBJunkie**
4. Restart Home Assistant
5. **Settings → Devices & services → Add integration → RGBJunkie**
6. Enter the PC’s LAN IP and paste the Lights3D token, the HUD token, or both

Or use the My Home Assistant button above after the integration is installed.

## Manual install

1. Copy `custom_components/rgbjunkie` into your Home Assistant `config/custom_components/` folder
2. Restart Home Assistant
3. Add the integration as above

## Get the tokens

Do this in each app you want to control:

1. Open **Settings → Remote**
2. Turn on the Home Assistant switch
3. Copy the token

Use the PC’s LAN IP (not `127.0.0.1` unless Home Assistant runs on the same machine). Leave the switch off when you are not using Home Assistant.

## Already set up with Lights3D?

You do not need to remove anything. Update the integration, restart Home Assistant, open **Settings → Devices & services → RGBJunkie → ⋮ → Reconfigure**, and paste the HUD token.

## Entities

| Area | Entities |
| --- | --- |
| Desk | Gallery, Effect picture, Light (on/off + brightness), Scene select, Effect select, Paused switch, Next/Previous effect & scene, Devices online/total, Effect FPS |
| Each device | Brightness light, Effect select, Effect picture |
| HUD | Gallery, Light (all panels), Scene select, Next/Previous theme & scene, Scene/Panels online sensors, PC sensors (see below) |
| Each HUD panel | Gallery, Theme picture, Light (on/off + brightness), Theme select, Restart panel (serial panels) |

State refreshes about every 2 seconds. Lists of scenes, effects, and themes come from the apps.

A HUD theme is drawn for one screen shape, so you pick themes on each panel. To change every panel at once, use a scene. Next/Previous theme moves each panel to the next theme that fits it.

## PC sensors

HUD already reads your PC's hardware for its themes, so it can send the same readings to Home Assistant. You don't need AIDA64 or LibreHardwareMonitor running just for Home Assistant. This needs **HUD 0.3.37** or newer. With an older HUD, everything else keeps working and there are no PC sensors.

These sensors on the HUD device start switched on, when your PC has them:

- **CPU**: load, temperature, clock, power
- **GPU**: load, temperature, hot spot temperature, memory temperature, clock, power, fan, memory used
- **Memory**: load, used, available
- **Network**: download and upload, all real adapters added up
- **Last boot**

Every other reading HUD has is added too, switched off: each core, each fan, motherboard and VRM temperatures, drives, each network adapter, GPU memory total and load, and so on. Turn on the ones you want from the HUD device page. Keeping them off means the recorder doesn't store hundreds of values nobody looks at.

The sensors refresh about every 6 seconds. Temperatures, clocks, power and network speed use Home Assistant's own units, so you can change the unit on the entity (Mbps to MB/s, for example). Readings HUD only takes while a theme shows them (volume, drive letters, PC info, ping, FPS) are not sent.

## Dashboard cards

Two cards come with the integration, so there is nothing else to install. Edit a dashboard, choose **Add card**, and search for **RGBJunkie**.

- **RGBJunkie**: the picture of what is on now, with power, brightness, next/previous, and lists to pick an effect, scene, or theme. **Browse** opens the pictures inside the card.
- **RGBJunkie Gallery**: your effects, scenes, or themes as pictures, right on the dashboard. Tap one to use it.

Each card shows one thing: the desk, one Lights3D device, HUD, or one HUD panel. Pick which one in the card's settings. The gallery can also show only effects or only scenes, with small or large pictures.

If a card is missing after an update, restart Home Assistant and refresh the page. In the phone app, close the app and open it again.

In YAML, `device` is the ID at the end of the address of the device's page:

```yaml
type: custom:rgbjunkie-gallery-card # or custom:rgbjunkie-card
device: 0123456789abcdef0123456789abcdef
name: My desk # optional
show: scene # optional, gallery only: effect, scene, or theme
size: large # optional, gallery only
```

The cards need the same app versions as the pictures below. With an older app they show names instead of pictures.

## Pictures

Pictures need **Lights3D 0.2.37** and **HUD 0.3.36**, or newer. With an older app, everything else keeps working and the pictures are not listed.

- **Gallery**: open it, choose **Browse media**, and tap a picture to use it. The desk has effects and scenes, HUD has scenes, and each panel has the themes that fit it. Home Assistant lists a gallery as a media player because that is where it keeps its picture browser. It never plays sound.
- **Effect picture** and **Theme picture**: what is showing now, ready for a dashboard picture card.

A scene uses the picture of an effect or theme in it. An effect or theme without a picture shows only its name in the gallery, and its picture entity is unavailable while it is on.

Scripts can pick from a gallery too:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.my_pc_gallery
data:
  media_content_type: effect # or scene, or theme on a HUD panel
  media_content_id: Waves
```

## Troubleshooting

- **Lights3D or HUD did not answer**: the app is closed, its Home Assistant switch is off, the IP is wrong, or a firewall blocks TCP `14224` (Lights3D) or `14225` (HUD)
- **Token rejected**: copy a fresh token from **Settings → Remote** in that app and use **Reconfigure**
- **Home Assistant asks for a new token, but the tokens are the same**: save the form. A brief rejection while Lights3D or HUD starts can leave that prompt up. Home Assistant tries the same tokens again before it asks
- **Empty scene/effect lists**: wait a few seconds after the app finishes loading
- **A device is unavailable, or Home Assistant says an entity is no longer provided**: Lights3D or HUD does not list that device now. It may be off or unplugged. If it is gone for good, open its device page and choose **⋮ → Delete**. A WLED controller that gets a new IP address keeps its entities, as long as it has its own name in Lights3D
- **A device is listed twice, and one copy is dead**: an older version did this when Lights3D gave the device a new ID. Update both Lights3D and the integration, and the two become one again with its area and entity names. Lights3D now tells Home Assistant when an ID changes, so it does not happen again
- **Off then on jumps to a low brightness**: fixed in current builds; update Lights3D and this integration

Once a day the integration tells rgbjunkie.com that this Home Assistant setup is using it. It sends a random id made on this install, the integration version, the Home Assistant version, and whether Lights3D, HUD, the dashboard cards, or HUD sensors are in use. No tokens, addresses, or names are sent.

More detail: [INFO.md](INFO.md)

## Support

- Lights3D app: [RGBJunkie-Layout3D issues](https://github.com/RGBJunkie/RGBJunkie-Layout3D/issues)
- This integration: [Issues](https://github.com/RGBJunkie/homeassistant-rgbjunkie/issues)
- Buy me a coffee: [Ko-fi](https://ko-fi.com/rgbjunkie) or [Patreon](https://www.patreon.com/c/RGBJunkie)

## License

MIT
