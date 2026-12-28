"""Pure-Python fan regulation and adaptive polling helpers for Lasian Eriste."""

from __future__ import annotations

from dataclasses import dataclass

from .const import (
    FAN_AUTO_LEVEL,
    FAN_COOLDOWN_S,
    FAN_EMERGENCY_FLUE_C,
    FAN_HYSTERESIS_C,
    FAN_MAX_LEVEL,
    FAN_PARK_LEVEL,
    FAN_PARK_STATES,
    FAN_REGULATION_MIN_LEVEL,
    FAN_REGULATION_ACTIVE_STATES,
    FAN_UP_THRESHOLDS,
    POLL_IDLE_STATES,
    POLL_INTERVAL_ACTIVE_S,
    POLL_INTERVAL_IDLE_S,
)


@dataclass(slots=True, frozen=True)
class FanDecision:
    """Decision returned by the flue-temperature fan regulator."""

    action: str
    target_level: int | None
    reason: str


def compute_poll_interval(state_code: int | None) -> int:
    """Return adaptive read-only polling interval in seconds."""
    if state_code in POLL_IDLE_STATES:
        return POLL_INTERVAL_IDLE_S
    return POLL_INTERVAL_ACTIVE_S


def compute_target_fan_level(
    flue_c: int,
    current_level: int | None,
    *,
    thresholds: tuple[tuple[int, int], ...] = FAN_UP_THRESHOLDS,
    hysteresis_c: int = FAN_HYSTERESIS_C,
) -> int:
    """Compute target ventilation level (V1..V6) with downward hysteresis."""
    raw_level = FAN_REGULATION_MIN_LEVEL
    for threshold_c, level in thresholds:
        if flue_c >= threshold_c:
            raw_level = level

    if (
        current_level is None
        or not (FAN_REGULATION_MIN_LEVEL <= current_level <= FAN_MAX_LEVEL)
    ):
        return raw_level

    if raw_level >= current_level:
        return raw_level

    threshold_by_level = {level: threshold_c for threshold_c, level in thresholds}
    level = current_level
    while level > FAN_REGULATION_MIN_LEVEL:
        threshold_c = threshold_by_level.get(level)
        if threshold_c is None or flue_c > threshold_c - hysteresis_c:
            break
        level -= 1
    return level


def decide_fan_level(
    state_code: int,
    flue_c: int,
    current_level: int | None,
    last_change_mono: float | None,
    now_mono: float,
    *,
    cooldown_s: float = FAN_COOLDOWN_S,
    hysteresis_c: int = FAN_HYSTERESIS_C,
    emergency_flue_c: int = FAN_EMERGENCY_FLUE_C,
) -> FanDecision:
    """Decide whether to change the internal fan speed based on stove state and flue temp."""
    if state_code not in FAN_REGULATION_ACTIVE_STATES:
        if state_code in FAN_PARK_STATES:
            if current_level is None:
                return FanDecision(
                    action="skip_inactive_state",
                    target_level=None,
                    reason=f"état {state_code} (niveau inconnu)",
                )
            if current_level == FAN_PARK_LEVEL:
                return FanDecision(
                    action="parked",
                    target_level=FAN_PARK_LEVEL,
                    reason=f"prêt à V{FAN_PARK_LEVEL} (état {state_code})",
                )
            return FanDecision(
                action="park",
                target_level=FAN_PARK_LEVEL,
                reason=f"pré-positionnement V{FAN_PARK_LEVEL} (état {state_code})",
            )
        return FanDecision(
            action="skip_inactive_state",
            target_level=None,
            reason=f"état {state_code} inactif",
        )

    target = compute_target_fan_level(
        flue_c,
        current_level,
        hysteresis_c=hysteresis_c,
    )

    if current_level == target:
        return FanDecision(
            action="unchanged",
            target_level=target,
            reason=f"déjà à V{target}",
        )

    if last_change_mono is not None and (now_mono - last_change_mono) < cooldown_s:
        is_emergency_up = flue_c >= emergency_flue_c and (
            current_level is None
            or current_level == FAN_AUTO_LEVEL
            or target > current_level
        )
        if is_emergency_up:
            return FanDecision(
                action="apply",
                target_level=target,
                reason=f"urgence fumées {flue_c} °C -> V{target}",
            )
        remaining = int(cooldown_s - (now_mono - last_change_mono))
        return FanDecision(
            action="cooldown",
            target_level=target,
            reason=f"temporisation ({remaining} s)",
        )

    return FanDecision(
        action="apply",
        target_level=target,
        reason=f"fumées {flue_c} °C -> V{target}",
    )
