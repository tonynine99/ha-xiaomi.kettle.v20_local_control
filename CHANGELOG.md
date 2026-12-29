# Changelog

All notable changes to this project will be documented in this file.

## - 2026-12-29

### Added
- Original, cloud-free local MiIO/MIoT driver for **Xiaomi Smart Kettle 2 Pro** (`xiaomi.kettle.v20`, firmware `2.2.7_0016`, hardware `ESP32`).
- Native `AES-128-CBC` binary framing, MD5 checksum verification, and non-blocking `asyncio` UDP transport.
- Serialized `CommandEngine` supporting `boil`, `warm`, `warm_with_keep`, `boil_with_keep`, and confirmed `stop-work` (`SIID 3 / AIID 1`).
- Mandatory `SafetyEngine` checking kettle lifting state (`SIID 3 / PIID 7`), active hardware faults (`SIID 2 / PIID 2`), and explicit opt-in for unattended automation heating.
- Full native Home Assistant entity suite across `sensor`, `binary_sensor`, `switch`, `number`, `select`, and `button` platforms.
- Physical 6-slot knob preset manager (`SIID 4`) with Unicode support, unknown-field preservation, and snapshot restore.
- Built-in Diagnostic Laboratory with MIoT property discovery, IP masking, secret redaction, and JSON report export.
- Home Assistant Repairs integration and in-place `reconfigure` / `reauth` config flows.
- English (`en.json`) and Russian (`ru.json`) UI localizations.
