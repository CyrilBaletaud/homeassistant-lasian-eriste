"""Async TCP client for the Lasian Eriste TiEmme/2WC Wi-Fi module."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import re

from .const import (
    CMD_FIRMWARE,
    CMD_READ_FAN,
    CMD_READ_SETPOINT,
    CMD_READ_STANDBY,
    CMD_STATUS,
    DEFAULT_PORT,
    DEFAULT_TIMEOUT,
    FAN_AUTO_LEVEL,
    FAN_MIN_LEVEL,
    FAN_PREFIX,
    MAX_TEMP,
    MIN_TEMP,
    SETPOINT_PREFIX,
    STANDBY_PREFIX,
    STOVE_STATE_LABELS,
)

_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")


class LasianError(Exception):
    """Base exception for Lasian Eriste communication errors."""


class LasianConnectionError(LasianError):
    """Raised when the TCP connection or socket read/write fails."""


class LasianProtocolError(LasianError):
    """Raised when the module returns an error or malformed 2WC frame."""


class LasianValueError(LasianError):
    """Raised when a requested setpoint value is outside valid bounds."""


@dataclass(slots=True, frozen=True)
class StoveStatus:
    """Decoded 19-byte real-time status frame from 0310."""

    raw_hex: str
    state_code: int
    state_label: str
    b2: int
    flue_c: int
    ambient_c: float
    stove_clock: str


@dataclass(slots=True, frozen=True)
class DeviceProbeResult:
    """Result of probing firmware, status, setpoint, and fan level from the module."""

    firmware: str
    setpoint_c: float
    min_c: float
    max_c: float
    raw_record: str
    status: StoveStatus | None = None
    fan_level: int | None = None


@dataclass(slots=True, frozen=True)
class SetpointWriteResult:
    """Result of setting the thermostat setpoint on the module."""

    previous_c: float
    target_c: float
    applied_c: float
    changed: bool
    attempts: int


@dataclass(slots=True, frozen=True)
class FanWriteResult:
    """Result of setting the internal room fan level (030E023F) on the module."""

    previous_level: int
    target_level: int
    applied_level: int
    changed: bool
    attempts: int


@dataclass(slots=True, frozen=True)
class StandbyWriteResult:
    """Result of toggling the Stand-by mode (030E02B9) on the module."""

    previous: bool
    target: bool
    applied: bool
    changed: bool
    attempts: int


def parse_firmware(hex_str: str) -> str:
    """Decode the 0311 firmware hex payload (e.g. '110000523033303030303031' -> 'R03000001')."""
    cleaned = hex_str.strip()
    if not cleaned or len(cleaned) % 2 != 0 or not _HEX_RE.match(cleaned):
        raise LasianProtocolError(f"Invalid firmware payload: {hex_str!r}")
    raw = bytes.fromhex(cleaned)
    if len(raw) >= 4 and raw[0] == 0x11:
        suffix = raw[3:]
        if all(32 <= b <= 126 for b in suffix):
            return suffix.decode("ascii")
    return cleaned


def parse_setpoint_record(record: str) -> tuple[float, float, float]:
    """Parse a 17-byte (34 hex char) 12005a record into (current_c, min_c, max_c)."""
    rec = record.strip().lower()
    if len(rec) != 34 or not rec.startswith(SETPOINT_PREFIX) or not _HEX_RE.match(rec):
        raise LasianProtocolError(f"Unexpected setpoint record: {record!r}")
    current_c = int(rec[6:10], 16) / 10.0
    min_c = int(rec[10:14], 16) / 10.0
    max_c = int(rec[14:18], 16) / 10.0
    return current_c, min_c, max_c


def parse_fan_record(record: str) -> tuple[int, int, int]:
    """Parse a 17-byte (34 hex char) 0e023f record into (current_level, min_level, max_level)."""
    rec = record.strip().lower()
    if len(rec) != 34 or not rec.startswith(FAN_PREFIX) or not _HEX_RE.match(rec):
        raise LasianProtocolError(f"Unexpected fan record: {record!r}")
    current_level = int(rec[6:10], 16)
    min_level = int(rec[10:14], 16)
    max_level = int(rec[14:18], 16)
    return current_level, min_level, max_level


def parse_standby_record(record: str) -> bool:
    """Parse a 17-byte (34 hex char) 0e02b9 record into Stand-by enabled bool."""
    rec = record.strip().lower()
    if len(rec) != 34 or not rec.startswith(STANDBY_PREFIX) or not _HEX_RE.match(rec):
        raise LasianProtocolError(f"Unexpected standby record: {record!r}")
    val = int(rec[6:10], 16)
    if val not in (0, 1):
        raise LasianProtocolError(f"Unexpected standby value {val} in record: {record!r}")
    return bool(val)


def parse_status_record(hex_str: str) -> StoveStatus:
    """Parse a 19-byte 0310 hex payload into StoveStatus."""
    cleaned = hex_str.strip().lower()
    if not cleaned or len(cleaned) % 2 != 0 or not _HEX_RE.match(cleaned):
        raise LasianProtocolError(f"Invalid 0310 payload: {hex_str!r}")
    raw = bytes.fromhex(cleaned)
    if len(raw) < 18 or raw[0] != 0x10:
        raise LasianProtocolError(f"Unexpected 0310 status frame: {hex_str!r}")
    state_code = raw[5]
    state_label = STOVE_STATE_LABELS.get(state_code, f"Code {state_code}")
    flue_c = int.from_bytes(raw[3:5], "big", signed=False)
    ambient_c = int.from_bytes(raw[10:12], "big", signed=False) / 10.0
    stove_clock = f"{raw[8]:02x}:{raw[9]:02x}"
    return StoveStatus(
        raw_hex=cleaned,
        state_code=state_code,
        state_label=state_label,
        b2=raw[2],
        flue_c=flue_c,
        ambient_c=ambient_c,
        stove_clock=stove_clock,
    )


class Lasian2WCClient:
    """Serialized, single-request-per-socket client for 2WC over raw TCP port 80."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._lock = asyncio.Lock()

    async def _exchange(self, commands: list[str]) -> list[str]:
        """Open one TCP connection, send a 2WC command batch, read JSON reply, and close."""
        payload = json.dumps(
            ["2WC", str(len(commands)), *commands],
            separators=(",", ":"),
        ).encode("utf-8")

        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout,
            )
            writer.write(payload)
            await asyncio.wait_for(writer.drain(), timeout=self.timeout)

            chunks: list[bytes] = []
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self.timeout
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                try:
                    chunk = await asyncio.wait_for(
                        reader.read(4096),
                        timeout=min(remaining, 0.5 if chunks else remaining),
                    )
                except TimeoutError:
                    break
                if not chunk:
                    break
                chunks.append(chunk)
                stripped = b"".join(chunks).strip()
                if stripped.startswith(b"[") and stripped.endswith(b"]"):
                    break
        except (OSError, TimeoutError) as exc:
            raise LasianConnectionError(
                f"Failed communicating with {self.host}:{self.port}: {exc}"
            ) from exc
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
                except Exception:  # noqa: BLE001
                    pass

        raw_bytes = b"".join(chunks).strip()
        if not raw_bytes:
            raise LasianConnectionError(
                f"Empty response from {self.host}:{self.port} for {commands}"
            )

        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LasianProtocolError(
                f"Invalid JSON from {self.host}:{self.port}: {raw_bytes!r}"
            ) from exc

        if not isinstance(parsed, list) or not parsed:
            raise LasianProtocolError(f"Unexpected JSON structure: {parsed!r}")

        if parsed[0] == "ERR":
            raise LasianProtocolError(f"Module returned error: {parsed!r}")

        if parsed[0] != "2WC" or len(parsed) != len(commands) + 2:
            raise LasianProtocolError(
                f"Unexpected 2WC reply length/header: {parsed!r}"
            )

        return [str(item) for item in parsed[2:]]

    async def async_probe(self) -> DeviceProbeResult:
        """Read firmware ID, live status, setpoint, and fan level in a single TCP connection."""
        async with self._lock:
            fw_hex, status_hex, rec, fan_hex = await self._exchange(
                [CMD_FIRMWARE, CMD_STATUS, CMD_READ_SETPOINT, CMD_READ_FAN]
            )
        firmware = parse_firmware(fw_hex)
        status = parse_status_record(status_hex)
        current_c, min_c, max_c = parse_setpoint_record(rec)
        fan_level, _, _ = parse_fan_record(fan_hex)
        return DeviceProbeResult(
            firmware=firmware,
            setpoint_c=current_c,
            min_c=min_c,
            max_c=max_c,
            raw_record=rec.lower(),
            status=status,
            fan_level=fan_level,
        )

    async def async_read_setpoint(self) -> tuple[str, float, float, float]:
        """Read current setpoint record and decoded (current_c, min_c, max_c)."""
        async with self._lock:
            (rec,) = await self._exchange([CMD_READ_SETPOINT])
        current_c, min_c, max_c = parse_setpoint_record(rec)
        return rec.lower(), current_c, min_c, max_c

    async def async_read_status_and_setpoint(
        self,
    ) -> tuple[StoveStatus, float, float, float]:
        """Read 0310 status and 0312005A setpoint in a single TCP connection."""
        async with self._lock:
            status_hex, rec = await self._exchange([CMD_STATUS, CMD_READ_SETPOINT])
        status = parse_status_record(status_hex)
        current_c, min_c, max_c = parse_setpoint_record(rec)
        return status, current_c, min_c, max_c

    async def async_read_telemetry(self) -> tuple[StoveStatus, float, int, bool]:
        """Read 0310, 0312005A, 030E023F, and 030E02B9 in one connection."""
        async with self._lock:
            status_hex, sp_hex, fan_hex, sb_hex = await self._exchange(
                [CMD_STATUS, CMD_READ_SETPOINT, CMD_READ_FAN, CMD_READ_STANDBY]
            )
        status = parse_status_record(status_hex)
        current_c, _, _ = parse_setpoint_record(sp_hex)
        fan_level, _, _ = parse_fan_record(fan_hex)
        standby_enabled = parse_standby_record(sb_hex)
        return status, current_c, fan_level, standby_enabled

    async def async_set_setpoint(
        self,
        target_c: float,
        *,
        max_attempts: int = 3,
        retry_delays: tuple[float, ...] = (5.0, 15.0),
        step_delay: float = 1.5,
    ) -> SetpointWriteResult:
        """Read-modify-write setpoint register 12005A with readback verification and retries."""
        rounded_target = round(float(target_c), 1)
        if not (MIN_TEMP <= rounded_target <= MAX_TEMP):
            raise LasianValueError(
                f"Target temperature {target_c} °C outside allowed range {MIN_TEMP}..{MAX_TEMP} °C"
            )
        target_int = round(rounded_target * 10)
        target_hex = f"{target_int:04x}"

        async with self._lock:
            last_error: LasianError | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    (record,) = await self._exchange([CMD_READ_SETPOINT])
                    record = record.lower()
                    current_c, min_c, max_c = parse_setpoint_record(record)
                    if not (min_c <= rounded_target <= max_c):
                        raise LasianValueError(
                            f"Target {rounded_target} °C outside stove bounds {min_c}..{max_c} °C"
                        )

                    if round(current_c * 10) == target_int:
                        return SetpointWriteResult(
                            previous_c=current_c,
                            target_c=rounded_target,
                            applied_c=current_c,
                            changed=False,
                            attempts=attempt,
                        )

                    await asyncio.sleep(step_delay)
                    write_cmd = f"05{record[:6]}{target_hex}{record[10:]}"
                    (echo_rec,) = await self._exchange([write_cmd])
                    echo_c, _, _ = parse_setpoint_record(echo_rec)
                    if round(echo_c * 10) != target_int:
                        raise LasianProtocolError(
                            f"Write echo mismatch: expected {rounded_target} °C, got {echo_c} °C"
                        )

                    await asyncio.sleep(step_delay)
                    (verify_rec,) = await self._exchange([CMD_READ_SETPOINT])
                    applied_c, _, _ = parse_setpoint_record(verify_rec)
                    if round(applied_c * 10) != target_int:
                        raise LasianProtocolError(
                            f"Readback mismatch: expected {rounded_target} °C, got {applied_c} °C"
                        )

                    return SetpointWriteResult(
                        previous_c=current_c,
                        target_c=rounded_target,
                        applied_c=applied_c,
                        changed=True,
                        attempts=attempt,
                    )
                except (LasianConnectionError, LasianProtocolError) as exc:
                    last_error = exc
                    if attempt >= max_attempts:
                        break
                    delay = retry_delays[min(attempt - 1, len(retry_delays) - 1)]
                    await asyncio.sleep(delay)

            assert last_error is not None
            raise last_error

    async def async_set_fan_level(
        self,
        target_level: int,
        *,
        max_attempts: int = 3,
        retry_delays: tuple[float, ...] = (5.0, 15.0),
        step_delay: float = 1.5,
    ) -> FanWriteResult:
        """Read-modify-write internal fan register 0E023F with readback verification."""
        if isinstance(target_level, bool) or not isinstance(target_level, int):
            raise LasianValueError(
                f"Fan level must be an integer in {FAN_MIN_LEVEL}..{FAN_AUTO_LEVEL}, got {target_level!r}"
            )
        if not (FAN_MIN_LEVEL <= target_level <= FAN_AUTO_LEVEL):
            raise LasianValueError(
                f"Target fan level {target_level} outside allowed range {FAN_MIN_LEVEL}..{FAN_AUTO_LEVEL}"
            )
        target_hex = f"{target_level:04x}"

        async with self._lock:
            last_error: LasianError | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    (record,) = await self._exchange([CMD_READ_FAN])
                    record = record.lower()
                    current_level, min_level, max_level = parse_fan_record(record)
                    if not (min_level <= target_level <= max_level):
                        raise LasianValueError(
                            f"Target fan level {target_level} outside stove bounds {min_level}..{max_level}"
                        )

                    if current_level == target_level:
                        return FanWriteResult(
                            previous_level=current_level,
                            target_level=target_level,
                            applied_level=current_level,
                            changed=False,
                            attempts=attempt,
                        )

                    await asyncio.sleep(step_delay)
                    write_cmd = f"05{record[:6]}{target_hex}{record[10:]}"
                    (echo_rec,) = await self._exchange([write_cmd])
                    echo_level, _, _ = parse_fan_record(echo_rec)
                    if echo_level != target_level:
                        raise LasianProtocolError(
                            f"Fan write echo mismatch: expected V{target_level}, got V{echo_level}"
                        )

                    await asyncio.sleep(step_delay)
                    (verify_rec,) = await self._exchange([CMD_READ_FAN])
                    applied_level, _, _ = parse_fan_record(verify_rec)
                    if applied_level != target_level:
                        raise LasianProtocolError(
                            f"Fan readback mismatch: expected V{target_level}, got V{applied_level}"
                        )

                    return FanWriteResult(
                        previous_level=current_level,
                        target_level=target_level,
                        applied_level=applied_level,
                        changed=True,
                        attempts=attempt,
                    )
                except (LasianConnectionError, LasianProtocolError) as exc:
                    last_error = exc
                    if attempt >= max_attempts:
                        break
                    delay = retry_delays[min(attempt - 1, len(retry_delays) - 1)]
                    await asyncio.sleep(delay)

            assert last_error is not None
            raise last_error

    async def async_set_standby(
        self,
        enabled: bool,
        *,
        max_attempts: int = 3,
        retry_delays: tuple[float, ...] = (5.0, 15.0),
        step_delay: float = 1.5,
    ) -> StandbyWriteResult:
        """Read-modify-write Stand-by register 0E02B9 with readback verification."""
        target = bool(enabled)
        target_int = 1 if target else 0
        target_hex = f"{target_int:04x}"

        async with self._lock:
            last_error: LasianError | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    (record,) = await self._exchange([CMD_READ_STANDBY])
                    record = record.lower()
                    current = parse_standby_record(record)

                    if current == target:
                        return StandbyWriteResult(
                            previous=current,
                            target=target,
                            applied=current,
                            changed=False,
                            attempts=attempt,
                        )

                    await asyncio.sleep(step_delay)
                    write_cmd = f"05{record[:6]}{target_hex}{record[10:]}"
                    (echo_rec,) = await self._exchange([write_cmd])
                    echo_val = parse_standby_record(echo_rec)
                    if echo_val != target:
                        raise LasianProtocolError(
                            f"Standby write echo mismatch: expected {target}, got {echo_val}"
                        )

                    await asyncio.sleep(step_delay)
                    (verify_rec,) = await self._exchange([CMD_READ_STANDBY])
                    applied = parse_standby_record(verify_rec)
                    if applied != target:
                        raise LasianProtocolError(
                            f"Standby readback mismatch: expected {target}, got {applied}"
                        )

                    return StandbyWriteResult(
                        previous=current,
                        target=target,
                        applied=applied,
                        changed=True,
                        attempts=attempt,
                    )
                except (LasianConnectionError, LasianProtocolError) as exc:
                    last_error = exc
                    if attempt >= max_attempts:
                        break
                    delay = retry_delays[min(attempt - 1, len(retry_delays) - 1)]
                    await asyncio.sleep(delay)

            assert last_error is not None
            raise last_error
