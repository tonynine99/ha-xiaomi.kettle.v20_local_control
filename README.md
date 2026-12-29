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

## Customizing Knob Presets (Replacing Default Chinese Labels)
Factory firmware stores default Chinese labels in slots 1–4 (`泡奶`, `蜂蜜`, `煮茶`, `咖啡`). You can rename or reconfigure any slot (`1..6`) at any time via **Developer Tools -> Actions -> `xiaomi_kettle_v20.set_preset`**:
- `slot`: `1` to `6`
- `target_temperature`: `40` to `99`
- `name`: e.g., `"Green Tea"` or `"Зелёный чай"`

## Installation via HACS (Custom Repository)
1. Open **HACS** in Home Assistant -> click the three dots (top right) -> **Custom repositories**.
2. Paste this repository URL and select category **Integration**.
3. Click **Add**, find **Xiaomi Smart Kettle 2 Pro (Local)**, and click **Download**.
4. Restart Home Assistant.
5. Go to **Settings -> Devices & Services -> Add Integration** -> search for **Xiaomi Smart Kettle 2 Pro (Local)**.
6. Enter the kettle's local **IPv4 address** and **32-character hex token**.
