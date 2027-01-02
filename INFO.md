# Home Assistant + RGBJunkie

Control Lights3D and HUD from Home Assistant. Each app runs a small LAN bridge with its own token, and one RGBJunkie entry per PC reads both.

## What you get

- **Desk blob**: one device for the whole desktop (on/off, brightness, scene, desk effect, pause, next/previous buttons, health sensors).
- **Each device**: one HA device per online controller, with brightness and an effect select (including **Use desk effect**).
- **HUD**: one HA device for all panels, plus one for each panel, with on/off and brightness. Pick themes on each panel, and scenes on the HUD device.
- **PC sensors**: the hardware readings HUD already takes for its themes (CPU, GPU, memory, network, last boot) as sensors on the HUD device. The main ones start switched on and every other reading starts switched off. Needs HUD 0.3.37 or newer.
- **Pictures**: galleries of effects, scenes, and themes where you tap one to use it, plus the picture of what is showing now. Needs Lights3D 0.2.37 and HUD 0.3.36, or newer.
- **Dashboard cards**: **RGBJunkie** controls a desk, device, or panel, and **RGBJunkie Gallery** shows its effects, scenes, or themes as pictures you can tap. Edit a dashboard, choose **Add card**, and search for RGBJunkie.

Use either app alone, or both. If one goes away, the other keeps working.

On Home Assistant 2025.3 or newer, the integration page lists the devices in two groups, **Lights3D** and **HUD**.

## Setup in Lights3D and HUD

In each app you want to control:

1. Open **Settings → Remote**.
2. Turn on the Home Assistant switch.
3. Copy the **token**.

Lights3D listens on port **14224** and HUD on **14225**. Leave the switch off when you are not using Home Assistant.

## Install the HA integration

Preferred: add this GitHub repo as a HACS custom repository (category **Integration**), install **RGBJunkie**, restart, then add the integration.

Manual: copy `custom_components/rgbjunkie` into Home Assistant’s `custom_components` folder, restart, then add the integration.

1. **Settings → Devices & services → Add integration → RGBJunkie**
2. Enter the PC’s LAN IP and paste the Lights3D token, the HUD token, or both.

## Notes

- State updates about every 2 seconds.
- Device brightness scales the parts bound to that controller. Desk brightness is still the global scale.
- Per-device effects use the same scopes as Controllers / Effects in Lights3D.
- Do not run another lighting app against the same hardware while Lights3D is driving it.
- If the token changes, use **Reconfigure** on the integration (or accept the reauth prompt).
- If Home Assistant asks for a new token and the tokens in the apps are the same, save the form. A brief rejection while an app starts can leave that prompt up.
- To add HUD to an entry that already has Lights3D, use **Reconfigure** and paste the HUD token.
- HUD needs version **0.3.36** or newer.
- Once a day the integration sends rgbjunkie.com a random id for this install, plus the versions and which apps are in use. No tokens, addresses, or names.

## Diagnostics

Download diagnostics from the integration’s device page. Tokens are redacted.
