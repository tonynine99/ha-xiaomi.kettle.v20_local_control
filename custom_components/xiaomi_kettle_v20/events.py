"""Native MIoT event dispatcher and local state-transition fallback detector."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from .const import (
    EIID_BOILING_COMPLETE,
    EIID_BOILING_REMINDER,
    EIID_DRINK_NOTIFY,
    EIID_FAULT_HAPPEN,
    EIID_KEEP_WARM_COMPLETE,
    EIID_KEEP_WARM_REMINDER,
    EIID_START_BOILING,
    EIID_START_HEATING,
    EIID_START_KEEP_WARM,
    EVENT_DEVICE_EVENT,
    EVENT_FAULT_DETECTED,
    EVENT_INFERRED_TRANSITION,
    FAULT_NO_FAULT,
    KettleStatus,
    SIID_FUNCTION,
    SIID_TIMING,
)
from .models import KettleLiveState

_LOGGER = logging.getLogger(__name__)

MIOT_EVENT_NAMES: dict[tuple[int, int], str] = {
    (SIID_FUNCTION, EIID_FAULT_HAPPEN): "fault_happen",
    (SIID_FUNCTION, EIID_BOILING_REMINDER): "boiling_reminder",
    (SIID_FUNCTION, EIID_KEEP_WARM_REMINDER): "keep_warm_reminder",
    (SIID_FUNCTION, EIID_START_BOILING): "start_boiling",
    (SIID_FUNCTION, EIID_START_KEEP_WARM): "start_keep_warm",
    (SIID_FUNCTION, EIID_BOILING_COMPLETE): "boiling_complete",
    (SIID_FUNCTION, EIID_KEEP_WARM_COMPLETE): "keep_warm_complete",
    (SIID_FUNCTION, EIID_START_HEATING): "start_heating",
    (SIID_TIMING, EIID_DRINK_NOTIFY): "drink_notify",
}


@dataclass(slots=True, frozen=True)
class KettleEventRecord:
    """Structured record of either a native device event or inferred transition."""

    event_type: str
    source: str  # "native" or "inferred"
    timestamp: datetime
    data: dict[str, Any] = field(default_factory=dict)


class KettleEventManager:
    """Manages native device events and explicit polling-based transition events."""

    def __init__(self, hass: HomeAssistant, entry_id: str, device_name: str) -> None:
        self._hass = hass
        self._entry_id = entry_id
        self._device_name = device_name
        self._history: deque[KettleEventRecord] = deque(maxlen=50)
        self._native_supported: bool = False
        self._previous_state: KettleLiveState | None = None

    @property
    def native_events_supported(self) -> bool:
        """Return True if device has delivered native push events."""
        return self._native_supported

    @property
    def history(self) -> list[KettleEventRecord]:
        """Return recent event history."""
        return list(self._history)

    def record_native_event(
        self, siid: int, eiid: int, arguments: list[Any] | None = None
    ) -> KettleEventRecord:
        """Emit a genuine native MIoT push event onto the HA event bus."""
        self._native_supported = True
        now_utc = datetime.now(timezone.utc)
        name = MIOT_EVENT_NAMES.get((siid, eiid), f"unknown_{siid}_{eiid}")
        payload: dict[str, Any] = {
            "entry_id": self._entry_id,
            "device_name": self._device_name,
            "source": "native",
            "event": name,
            "siid": siid,
            "eiid": eiid,
            "arguments": arguments or [],
            "timestamp": now_utc.isoformat(),
        }
        record = KettleEventRecord(
            event_type=name,
            source="native",
            timestamp=now_utc,
            data=payload,
        )
        self._history.append(record)
        self._hass.bus.async_fire(EVENT_DEVICE_EVENT, payload)
        return record
    def evaluate_transitions(self, current: KettleLiveState) -> list[KettleEventRecord]:
        """Detect explicit state transitions from polling without fabricating native events."""
        prev = self._previous_state
        self._previous_state = current
        if prev is None:
            return []

        emitted: list[KettleEventRecord] = []

        # Status transitions
        if prev.status != current.status:
            if current.status == KettleStatus.HEATING:
                emitted.append(self._emit_inferred("heating_started", current))
            elif current.status == KettleStatus.BOILING:
                emitted.append(self._emit_inferred("boiling_started", current))
            elif (
                prev.status == KettleStatus.BOILING
                and current.status != KettleStatus.BOILING
            ):
                emitted.append(self._emit_inferred("boiling_completed", current))

            if current.status == KettleStatus.KEEPING_WARM:
                emitted.append(self._emit_inferred("keep_warm_started", current))
            elif (
                prev.status == KettleStatus.KEEPING_WARM
                and current.status != KettleStatus.KEEPING_WARM
            ):
                emitted.append(self._emit_inferred("keep_warm_completed", current))

        # Physical kettle lifting transitions
        if not prev.kettle_lifted and current.kettle_lifted:
            emitted.append(self._emit_inferred("kettle_lifted", current))
        elif prev.kettle_lifted and not current.kettle_lifted:
            emitted.append(self._emit_inferred("kettle_returned", current))

        # Hardware fault transitions
        if prev.fault != current.fault and current.fault != FAULT_NO_FAULT:
            fault_rec = self._emit_inferred("fault_detected", current)
            emitted.append(fault_rec)
            self._hass.bus.async_fire(EVENT_FAULT_DETECTED, fault_rec.data)

        return emitted

    def _emit_inferred(
        self, transition_name: str, state: KettleLiveState
    ) -> KettleEventRecord:
        """Record and fire a locally inferred state transition event."""
        now_utc = datetime.now(timezone.utc)
        payload: dict[str, Any] = {
            "entry_id": self._entry_id,
            "device_name": self._device_name,
            "source": "inferred",
            "transition": transition_name,
            "status": state.status.name.lower(),
            "temperature": state.temperature,
            "target_temperature": state.target_temperature,
            "fault": state.fault,
            "kettle_lifted": state.kettle_lifted,
            "timestamp": now_utc.isoformat(),
        }
        record = KettleEventRecord(
            event_type=transition_name,
            source="inferred",
            timestamp=now_utc,
            data=payload,
        )
        self._history.append(record)
        self._hass.bus.async_fire(EVENT_INFERRED_TRANSITION, payload)
        return record
