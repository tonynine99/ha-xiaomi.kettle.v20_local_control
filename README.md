# Xiaomi Smart Kettle 2 Pro (`xiaomi.kettle.v20`) — Local Home Assistant Integration

[Русская документация (README_RU.md)](README_RU.md)

Original, cloud-free, production-grade local Home Assistant driver for **Xiaomi Smart Kettle 2 Pro** (`xiaomi.kettle.v20`). Communicates directly over local 2.4 GHz Wi-Fi via encrypted MiIO/MIoT UDP packets (`port 54321`) using only your kettle's local **IPv4 address** and **32-character hexadecimal token**.

## Confirmed Hardware & Firmware Baseline

| Parameter | Confirmed Value |
| :--- | :--- |
| **Model** | `xiaomi.kettle.v20` |
| **Product** | Xiaomi Smart Kettle 2 Pro (`MJJYSH01-A` / `BHR9107EU`) |
| **Hardware Platform** | `ESP32` |
| **Baseline Firmware** | `2.2.7_0016` (newer compatible firmwares allowed) |
| **Minimum HA Version** | `2024.12.0` |
| **Cloud Dependency** | **NONE** (100% local) |

## Physical Safety Notice
- **Minimum water level:** `0.5 L` | **Maximum water level:** `1.7 L`
- Only use this appliance to boil water on its supplied base.
- The MIoT protocol does **not** expose a water-level sensor. Never operate the kettle dry.
- Heating commands are automatically blocked if the kettle is lifted off its base (`Kettle position = Lifted`) or reports an active hardware fault.
- Unattended automation heating is **disabled by default** and requires explicit opt-in in Integration Options.

## Action Buttons Behavior & Conditions
The Xiaomi Smart Kettle 2 Pro firmware implements two physical heating algorithms (`Boil` to 99 °C and `Heat` without boiling). Each button maps directly to a specific hardware workflow:

| Button | Target Temp Used | Keep-Warm Temp Used | Hardware Behavior & Base Ring LEDs |
| :--- | :--- | :--- | :--- |
| **Start boiling** | `99 °C` | Off (`auto-keep-warm = False`) | Boils water to 99 °C and turns off completely. |
| **Start boiling with keep-warm** | `99 °C` | **Keep-warm temperature** (`40–90 °C`) | Both white rings light up during boiling -> after 99 °C, right ring turns off and water cools naturally -> when water drops 1 °C below Keep-warm temp, left ring turns blue and maintains heat for `Keep-warm duration`. |
| **Start heating** | **Target temperature** (`40–99 °C`) | Off (`auto-keep-warm = False`) | Heats water directly to `Target temperature` without boiling and turns off. |
| **Start heating with keep-warm** | **Keep-warm temperature** (`40–90 °C`) | **Keep-warm temperature** (`40–90 °C`) | Hardware binds heating and holding to the same temperature (`Keep-warm temperature`), heats directly without boiling, and maintains it with a blue ring. |
| **Stop heating** | — | — | Executes confirmed hardware `stop-work` action (`SIID 3 / AIID 1`) and returns to `Standby`. |

## Customizing Knob Presets (Slots 1–6)
Factory slots 1–4 (`Milk 45°C`, `Honey 60°C`, `Tea 70°C`, `Coffee 85°C`) are automatically localized in the UI and synchronize both `Target temperature` and `Keep-warm temperature` upon selection. Empty slots 5–6 remain hidden from the dropdown until configured via **Developer Tools -> Actions -> `xiaomi_kettle_v20.set_preset`**:

```yaml
action: xiaomi_kettle_v20.set_preset
data:
  slot: 5
  target_temperature: 80
  name: "Green Tea"
```

## Compact Daily Dashboard Card (Lovelace YAML)
```yaml
type: vertical-stack
cards:
  - type: horizontal-stack
    cards:
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_current_water_temperature
        name: Water
        color: orange
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_status
        name: Status
        color: blue
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_kettle_position
        name: Base
        color: green

  - type: horizontal-stack
    cards:
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_start_boiling
        name: Boil
        icon: mdi:kettle-steam
        tap_action:
          action: toggle
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_start_boiling_with_keep_warm
        name: Boil + Keep
        icon: mdi:kettle-steam-outline
        tap_action:
          action: toggle
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_stop_heating
        name: Stop
        icon: mdi:kettle-off
        tap_action:
          action: toggle

  - type: entities
    show_header_toggle: false
    entities:
      - entity: select.xiaomi_smart_kettle_2_pro_active_knob_preset
        name: Drink Preset
      - entity: button.xiaomi_smart_kettle_2_pro_start_heating_with_keep_warm
        name: Heat to Preset & Keep
      - entity: number.xiaomi_smart_kettle_2_pro_keep_warm_temperature
        name: Keep-Warm Temperature
      - entity: switch.xiaomi_smart_kettle_2_pro_auto_keep_warm
        name: Auto Keep-Warm After Boil
```

## Installation via HACS (Custom Repository)
1. Open **HACS** in Home Assistant -> click the three dots (top right) -> **Custom repositories**.
2. Paste `https://github.com` and select category **Integration**.
3. Click **Add**, find **Xiaomi Smart Kettle 2 Pro (Local)**, and click **Download**.
4. Restart Home Assistant -> **Settings -> Devices & Services -> Add Integration** -> **Xiaomi Smart Kettle 2 Pro (Local)**.

## Credits & Attribution
- Brand and device icons created on [Flaticon](https://flaticon.com "Flaticon").

## Disclaimer
This is an independent, community-developed open-source project and is **not** affiliated with, endorsed by, or sponsored by Xiaomi Inc., Xiaomi Corporation, or any of its subsidiaries. All product names, model numbers, and trademarks are the property of their respective owners. This integration is provided "as is", without warranty of any kind; use it responsibly and at your own risk.
