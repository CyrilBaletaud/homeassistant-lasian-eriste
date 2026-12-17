#!/usr/bin/env python3
"""Standalone zero-polling local scheduler for Lasian Eriste (overnight test)."""

from __future__ import annotations

import argparse
import asyncio
from datetime import date, datetime, timedelta
import importlib.util
import logging
from pathlib import Path
import signal
import sys
import types

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "lasian_eriste"


def _load_lasian_modules():
    """Load const.py and api.py without requiring homeassistant installed."""
    pkg_parent = types.ModuleType("custom_components")
    pkg_parent.__path__ = [str(ROOT / "custom_components")]
    pkg = types.ModuleType("custom_components.lasian_eriste")
    pkg.__path__ = [str(PKG_DIR)]
    sys.modules.setdefault("custom_components", pkg_parent)
    sys.modules["custom_components.lasian_eriste"] = pkg

    loaded = {}
    for mod_name in ("const", "api"):
        spec = importlib.util.spec_from_file_location(
            f"custom_components.lasian_eriste.{mod_name}",
            PKG_DIR / f"{mod_name}.py",
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"custom_components.lasian_eriste.{mod_name}"] = mod
        spec.loader.exec_module(mod)
        loaded[mod_name] = mod
    return loaded["const"], loaded["api"]


const_mod, api_mod = _load_lasian_modules()


def parse_schedule_item(raw: str) -> tuple[int, int, float]:
    """Parse 'HH:MM=TEMP' into (hour, minute, temp_c)."""
    try:
        time_part, temp_part = raw.split("=", 1)
        hour_str, min_str = time_part.split(":", 1)
        hour, minute = int(hour_str), int(min_str)
        temp_c = round(float(temp_part), 1)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid schedule entry {raw!r}; expected HH:MM=TEMP (e.g. 06:00=20.0)"
        ) from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise argparse.ArgumentTypeError(f"Invalid time in {raw!r}")
    if not (const_mod.MIN_TEMP <= temp_c <= const_mod.MAX_TEMP):
        raise argparse.ArgumentTypeError(
            f"Temperature {temp_c} °C outside {const_mod.MIN_TEMP}..{const_mod.MAX_TEMP} °C"
        )
    return hour, minute, temp_c


def decode_0310(hex_str: str) -> str:
    """Decode key telemetry fields from a 19-byte 0310 frame."""
    raw = bytes.fromhex(hex_str)
    if len(raw) < 18:
        return f"raw={hex_str}"
    flue_c = int.from_bytes(raw[3:5], "big")
    ambient_c = int.from_bytes(raw[10:12], "big") / 10.0
    clock_str = f"{raw[8]:02x}:{raw[9]:02x}"
    return (
        f"b5(etat)={raw[5]} b2={raw[2]} h={clock_str} "
        f"fumees={flue_c}°C ambiante={ambient_c:.1f}°C "
        f"b12=0x{raw[12]:02x} b13={raw[13]} b16={raw[16]} b17=0x{raw[17]:02x}"
    )


def next_scheduled_event(
    schedule: tuple[tuple[int, int, float], ...],
    now: datetime,
    fired_keys: set[tuple[date, int, int]],
) -> tuple[datetime, float]:
    """Return the next (datetime, target_c) that has not yet fired."""
    candidates: list[tuple[datetime, float]] = []
    for day_offset in (0, 1):
        day = now.date() + timedelta(days=day_offset)
        for hour, minute, temp_c in schedule:
            key = (day, hour, minute)
            if key in fired_keys:
                continue
            dt = datetime(day.year, day.month, day.day, hour, minute, 0, tzinfo=now.tzinfo)
            if dt >= now.replace(second=0, microsecond=0):
                candidates.append((dt, temp_c))
    candidates.sort(key=lambda item: item[0])
    return candidates[0]


async def read_0310_summary(client) -> str:
    """Read 0310 status once (best-effort)."""
    async with client._lock:
        (status_hex,) = await client._exchange(["0310"])
    return decode_0310(status_hex)


async def read_status_and_setpoint(client) -> tuple[str, float]:
    """Read 0310 + 0312005A in a single 2WC batch."""
    async with client._lock:
        status_hex, rec = await client._exchange(["0310", const_mod.CMD_READ_SETPOINT])
    sp_c, _, _ = api_mod.parse_setpoint_record(rec)
    return decode_0310(status_hex), sp_c


def setup_logging(log_file: Path | None) -> logging.Logger:
    logger = logging.getLogger("lasian_scheduler")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_file is not None:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    return logger


async def interruptible_sleep(seconds: float, stop_event: asyncio.Event) -> None:
    """Sleep up to `seconds`, returning immediately if stop_event is set."""
    if seconds <= 0:
        return
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def run_scheduler(args: argparse.Namespace) -> int:
    schedule: tuple[tuple[int, int, float], ...] = (
        tuple(args.schedule) if args.schedule else const_mod.DEFAULT_SCHEDULE
    )
    log_path = None if args.probe_only else Path(args.log_file)
    logger = setup_logging(log_path)

    client = api_mod.Lasian2WCClient(host=args.host, port=args.port)

    logger.info("Démarrage test local Lasian Eriste (%s:%d)", args.host, args.port)
    logger.info(
        "Planning actif (zéro polling) : %s",
        ", ".join(f"{h:02d}:{m:02d}->{t:.1f}°C" for h, m, t in schedule),
    )

    try:
        probe = await client.async_probe()
        logger.info(
            "Probe initial OK : firmware=%s, consigne=%.1f °C (bornes=%.1f..%.1f °C)",
            probe.firmware,
            probe.setpoint_c,
            probe.min_c,
            probe.max_c,
        )
        await asyncio.sleep(1.5)
        status_summary = await read_0310_summary(client)
        logger.info("État initial 0310 : %s", status_summary)
    except api_mod.LasianError as err:
        logger.error("Échec probe initial : %s", err)
        return 1

    now = datetime.now().astimezone()
    fired_keys: set[tuple[date, int, int]] = set()
    next_dt, next_temp = next_scheduled_event(schedule, now, fired_keys)
    logger.info(
        "Prochain déclenchement : %s -> %.1f °C",
        next_dt.strftime("%Y-%m-%d %H:%M:%S"),
        next_temp,
    )

    if args.probe_only:
        return 0

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    while not stop_event.is_set():
        now = datetime.now().astimezone()
        due_slot: tuple[int, int, float] | None = None
        for hour, minute, target_c in schedule:
            key = (now.date(), hour, minute)
            if now.hour == hour and now.minute == minute and key not in fired_keys:
                fired_keys.add(key)
                due_slot = (hour, minute, target_c)
                break

        if due_slot is None:
            await interruptible_sleep(20.0, stop_event)
            continue

        hour, minute, target_c = due_slot
        logger.info(
            "=== Déclenchement créneau %02d:%02d -> %.1f °C ===",
            hour,
            minute,
            target_c,
        )

        try:
            before_0310 = await read_0310_summary(client)
            logger.info("Avant écriture (0310) : %s", before_0310)
            await asyncio.sleep(1.5)
        except api_mod.LasianError as err:
            logger.warning("Lecture 0310 avant écriture échouée (poursuite) : %s", err)

        if args.dry_run:
            logger.info("[DRY-RUN] Aucune écriture envoyée pour %.1f °C", target_c)
        else:
            try:
                res = await client.async_set_setpoint(target_c)
                logger.info(
                    "Résultat écriture : previous=%.1f °C -> applied=%.1f °C (changed=%s, attempts=%d)",
                    res.previous_c,
                    res.applied_c,
                    res.changed,
                    res.attempts,
                )
            except api_mod.LasianError as err:
                logger.error("ÉCHEC écriture %.1f °C : %s", target_c, err)

            if args.check_after > 0 and not stop_event.is_set():
                logger.info(
                    "Attente %ds avant vérification post-changement...",
                    args.check_after,
                )
                await interruptible_sleep(float(args.check_after), stop_event)
                if not stop_event.is_set():
                    try:
                        after_0310, after_sp = await read_status_and_setpoint(client)
                        logger.info(
                            "Vérification (+%ds) : consigne=%.1f °C | %s",
                            args.check_after,
                            after_sp,
                            after_0310,
                        )
                    except api_mod.LasianError as err:
                        logger.warning("Vérification post-changement échouée : %s", err)

        # Prune old days from fired_keys
        today = datetime.now().astimezone().date()
        fired_keys = {k for k in fired_keys if k[0] >= today}
        next_dt, next_temp = next_scheduled_event(
            schedule, datetime.now().astimezone(), fired_keys
        )
        logger.info(
            "Prochain déclenchement : %s -> %.1f °C",
            next_dt.strftime("%Y-%m-%d %H:%M:%S"),
            next_temp,
        )

    logger.info("Arrêt propre du scheduler local.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test local du scheduler Lasian Eriste (zéro polling)."
    )
    parser.add_argument("--host", default=const_mod.DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=const_mod.DEFAULT_PORT)
    parser.add_argument("--log-file", default=str(ROOT / "local_scheduler.log"))
    parser.add_argument(
        "--schedule",
        action="append",
        type=parse_schedule_item,
        help="Créneau HH:MM=TEMP (répétable). Défaut: 06:00=20.0, 17:00=21.0, 21:00=18.0",
    )
    parser.add_argument(
        "--check-after",
        type=int,
        default=180,
        help="Secondes après écriture pour une vérification 0310+consigne (0=désactivé).",
    )
    parser.add_argument(
        "--probe-only",
        action="store_true",
        help="Effectue uniquement la lecture initiale et quitte.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simule les créneaux sans envoyer de trame 05 d'écriture.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return asyncio.run(run_scheduler(args))


if __name__ == "__main__":
    raise SystemExit(main())
