# Home Assistant + RGBJunkie

Control your desk and Turzx Monitor HUD from Home Assistant. Lights3D owns the USB lighting devices. HA talks to a small LAN bridge on the PC running Lights3D, and to HUD’s companion API when RGBJunkie HUD is running.

## What you get

- **Desk blob**: one device for the whole desktop (on/off, brightness, scene, desk effect, pause, next/previous buttons, health sensors).
- **Each device**: one HA device per online controller, with brightness and an effect select (including **Use desk effect**).
- **HUD (Turzx Monitor)**: when RGBJunkie HUD is running, one HA device for the HUD plus each connected panel. Controls monitoring, brightness, theme, and scene.

HUD can be set up without Lights3D. Lights3D can be set up without HUD. If both are configured and one later goes away, the other keeps working.

## Setup in Lights3D

1. Open **Settings → Remote**.
2. Turn on **Allow Home Assistant to control this desk**.
3. Copy the **token**.
4. Note the port (**14224**) and this PC’s LAN IP (the address other machines on your network use to reach it).

Leave the bridge off when you are not using Home Assistant. Skip this section if this PC only runs HUD.

## Install the HA integration

Preferred: add this GitHub repo as a HACS custom repository (category **Integration**), install **RGBJunkie Lights3D**, restart, then add the integration.

Manual: copy `custom_components/rgbjunkie` into Home Assistant’s `custom_components` folder, restart, then add the integration.

1. **Settings → Devices & services → Add integration → RGBJunkie Lights3D**
2. Enter host (PC LAN IP). Add port `14224` and the token if you use Lights3D. Leave the token empty for HUD-only.

## Notes

- State updates about every 2 seconds.
- Device brightness scales the parts bound to that controller. Desk brightness is still the global scale.
- Per-device effects use the same scopes as Controllers / Effects in Lights3D.
- Do not run another lighting app against the same hardware while Lights3D is driving it.
- If the token changes, use **Reconfigure** on the integration (or accept the reauth prompt).
- HUD support uses the HUD companion API on port **14222**. HUD must be running. The companion API listens on the PC; Home Assistant on another host needs that port reachable. No HUD token or extra HUD setting is required.
- Existing config entries with host, port **14224**, and token keep working without being removed and re-added.

## Diagnostics

Download diagnostics from the integration’s device page. The token is redacted.
