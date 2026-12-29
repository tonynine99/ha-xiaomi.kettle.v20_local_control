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
- Heating commands are automatically blocked if the kettle is lifted off its base (`kettle_lifted = on`) or reports an active hardware fault.
- Unattended automation heating is **disabled by default** and requires explicit opt-in in Integration Options.

## Installation via HACS (Custom Repository)
1. Open **HACS** in Home Assistant -> click the three dots (top right) -> **Custom repositories**.
2. Paste this repository URL and select category **Integration**.
3. Click **Add**, find **Xiaomi Smart Kettle 2 Pro (Local)**, and click **Download**.
4. Restart Home Assistant.
5. Go to **Settings -> Devices & Services -> Add Integration** -> search for **Xiaomi Smart Kettle 2 Pro (Local)**.
6. Enter the kettle's local **IPv4 address** and **32-character hex token**.

## Entities Overview
- **Sensors:** Current temperature, Target temperature, Keep-warm temperature, Keep-warm duration, Actual warming duration, Status (`standby`, `heating`, `boiling`, `cooling`, `keeping_warm`), Active operating mode, Current knob preset, Fault code, Firmware, Hardware, Latency, Last update, Diagnostic status.
- **Binary Sensors:** Connected, Heating, Boiling, Cooling, Keeping warm, Kettle lifted, Hardware fault, Command pending, Diagnostic warning.
- **Switches:** Power (safe boil/stop), Auto keep-warm, No disturb, Custom knob temp, Remember temp after lifting, Boiling reminder, Keep-warm reminder.
- **Numbers:** Target temperature (`40–99 °C`), Keep-warm temperature (`40–90 °C`), Keep-warm duration (`60–1440 min`).
- **Selects:** Operating mode (`idle`, `boil`, `warm`, `warm_with_keep`, `boil_with_keep`), Hardware target mode, Active knob preset (`slot_1`..`slot_6`).
- **Buttons:** Start boiling, Start heating, Start heating with keep-warm, Start boiling with keep-warm, Stop heating, Refresh device, Run diagnostics, Export diagnostics.

## Custom Services
- `xiaomi_kettle_v20.boil` / `heat` / `keep_warm` / `boil_with_keep_warm` / `stop`
- `xiaomi_kettle_v20.set_preset` (configure knob slots `1..6` with Unicode labels)
- `xiaomi_kettle_v20.refresh`
- `xiaomi_kettle_v20.run_diagnostics` & `xiaomi_kettle_v20.export_diagnostics` (exports sanitized JSON report with masked IP and zero token exposure)
