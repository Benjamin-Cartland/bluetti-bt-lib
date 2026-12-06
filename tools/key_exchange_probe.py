"""Find out whether the encrypted key exchange is stable, and whether contention breaks it.

Run with the pipx venv python:
  ~/.local/share/pipx/venvs/bluetti-bt-lib-sidieje/bin/python tools/key_exchange_probe.py \
      -m <MAC> -t AP300 -e --cycles 20
Add -e for the encrypted stations (Elite V2 models, AP300, EL10, Charger 2).

Every cycle is a FRESH BLE connection + key exchange + read + disconnect, so
the handshake is exercised repeatedly instead of once per long-lived link.
That is what reproduces the Home Assistant failure: the station refuses the
peer-pubkey reply write with GATT error 14 (Unlikely Error) and the handshake
is abandoned.

Two things to compare:

  baseline     one poller, cycles spaced out. If the handshake fails here,
               the cause is the library or the station itself.

  contention   several pollers on the station at once (mimics another
               integration, e.g. bluetti_modbus, polling the same device).
               If failures only appear here, the cause is contention.

Results are saved as JSON under tools/results/<TYPE>_<MAC>/ so runs can be
kept as reference material.
"""

import argparse
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone

from bluetti_bt_lib.bluetooth.device_reader import DeviceReader, DeviceReaderConfig
from bluetti_bt_lib.utils.device_builder import build_device

log = logging.getLogger("bluetti-keytest")

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_RESULTS_DIR = os.path.join(_HERE, "results")

# build_device() parses "<TYPE><serial>" names and DEVICE_NAME_RE requires the
# trailing digits, so a fixed dummy serial lets a bare --type value through.
_DUMMY_SERIAL = "12345678"


def _bt_lib_version():
    try:
        from importlib.metadata import version

        return version("bluetti-bt-lib")
    except Exception:  # noqa: BLE001 - version is best-effort metadata
        return "unknown"


def _jsonable(value):
    """Coerce a register value into something JSON can store."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (bytes, bytearray)):
        return value.hex()
    return str(value)


async def one_cycle(mac, dev_type, encryption, label, dump_data):
    """One fresh connect + key exchange + read + disconnect cycle."""
    outcome = {
        "label": label,
        "ok": False,
        "fields": 0,
        "error": None,
        "handshake_failed": False,
        "seconds": 0.0,
    }
    device = build_device(dev_type + _DUMMY_SERIAL)
    if device is None:
        outcome["error"] = f"unknown device type {dev_type!r}"
        return outcome
    reader = DeviceReader(
        mac,
        device,
        asyncio.Future,
        DeviceReaderConfig(timeout=60, use_encryption=encryption),
    )
    started = time.monotonic()
    try:
        data = await reader.read()
        # Capture the handshake flag before disconnect resets any state.
        outcome["handshake_failed"] = bool(reader.handshake_failed)
        outcome["seconds"] = round(time.monotonic() - started, 2)
        if data is None:
            outcome["error"] = "read() returned None (see library log above)"
        else:
            outcome["ok"] = True
            outcome["fields"] = len(data)
            if dump_data:
                outcome["data"] = {str(k): _jsonable(v) for k, v in data.items()}
    except Exception as err:  # report, don't crash the whole run
        outcome["seconds"] = round(time.monotonic() - started, 2)
        outcome["error"] = f"{type(err).__name__}: {err}"
    finally:
        try:
            await reader.disconnect()
        except Exception:  # noqa: BLE001 - teardown is best-effort
            pass
    return outcome


async def run_worker(worker, mac, dev_type, encryption, cycles, interval, dump_data):
    outcomes = []
    for cycle in range(1, cycles + 1):
        label = f"w{worker}-c{cycle}"
        outcome = await one_cycle(mac, dev_type, encryption, label, dump_data)
        outcomes.append(outcome)
        if outcome["ok"]:
            state = "ok"
        elif outcome["handshake_failed"]:
            state = "FAIL (key exchange)"
        else:
            state = f"FAIL ({outcome['error']})"
        log.info(
            "[%s] %s in %.1fs (%d fields)",
            label,
            state,
            outcome["seconds"],
            outcome["fields"],
        )
        if interval and cycle < cycles:
            await asyncio.sleep(interval)
    return outcomes


def save_results(args, outcomes, concurrency):
    """Write a JSON record of this run under the per-station results folder."""
    ok = [o for o in outcomes if o["ok"]]
    failed = [o for o in outcomes if not o["ok"]]
    kex_failed = [o for o in failed if o["handshake_failed"]]

    station_dir = os.path.join(
        args.results_dir,
        f"{args.type}_{args.mac.replace(':', '').upper()}",
    )
    os.makedirs(station_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = os.path.join(station_dir, f"{stamp}.json")

    record = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "device_type": args.type,
            "mac": args.mac,
            "encryption": args.encryption,
            "cycles_per_worker": args.cycles,
            "concurrency": concurrency,
            "interval_seconds": args.interval,
            "bt_lib_version": _bt_lib_version(),
            "script": os.path.basename(__file__),
        },
        "summary": {
            "total": len(outcomes),
            "ok": len(ok),
            "failed": len(failed),
            "key_exchange_failed": len(kex_failed),
            "avg_ok_seconds": round(sum(o["seconds"] for o in ok) / len(ok), 2)
            if ok
            else None,
        },
        "cycles": outcomes,
    }
    with open(path, "w", encoding="utf-8") as fh:
        # default=str is a safety net: _jsonable already coerces register
        # values, but an unexpected type must never crash a saved run.
        json.dump(record, fh, indent=2, default=str)
    return path


async def async_main(args):
    if build_device(args.type + _DUMMY_SERIAL) is None:
        log.error("Unknown device type %r", args.type)
        return 2

    concurrency = max(1, args.concurrency)
    log.info(
        "Testing %s at %s | encryption=%s | cycles=%d | concurrency=%d | interval=%.1fs",
        args.type,
        args.mac,
        args.encryption,
        args.cycles,
        concurrency,
        args.interval,
    )

    if concurrency == 1:
        outcomes = await run_worker(
            0, args.mac, args.type, args.encryption, args.cycles, args.interval,
            args.dump_data,
        )
    else:
        gathered = await asyncio.gather(
            *(
                run_worker(
                    i, args.mac, args.type, args.encryption, args.cycles,
                    args.interval, args.dump_data,
                )
                for i in range(concurrency)
            )
        )
        outcomes = [o for worker_outcomes in gathered for o in worker_outcomes]

    ok = [o for o in outcomes if o["ok"]]
    failed = [o for o in outcomes if not o["ok"]]
    kex_failed = [o for o in failed if o["handshake_failed"]]

    print("\n===== Summary =====")
    print(f"device            : {args.type} @ {args.mac}")
    print(f"encryption        : {args.encryption}")
    print(f"concurrency       : {concurrency}")
    print(f"total cycles      : {len(outcomes)}")
    print(f"ok                : {len(ok)}")
    print(f"failed            : {len(failed)}")
    print(f"  key-exchange    : {len(kex_failed)}")
    if ok:
        avg = sum(o["seconds"] for o in ok) / len(ok)
        print(f"avg ok duration   : {avg:.1f}s")
    if failed:
        print("failures:")
        for o in failed:
            tag = "key-exchange" if o["handshake_failed"] else (o["error"] or "unknown")
            print(f"  [{o['label']}] {tag}")

    if not args.no_save:
        path = save_results(args, outcomes, concurrency)
        print(f"\nresults saved   : {path}")

    print(
        "\nInterpretation: failures in the BASELINE (concurrency=1) point at the "
        "library or the station; failures only under CONCURRENCY point at "
        "contention (e.g. another integration polling the same device)."
    )
    return 0 if not failed else 1


def main():
    parser = argparse.ArgumentParser(
        description="Bluetti key-exchange / polling stability probe"
    )
    parser.add_argument(
        "-m",
        "--mac",
        default="28:37:2F:83:02:BE",
        help="station MAC (default: the AP300 :BE)",
    )
    parser.add_argument(
        "-t",
        "--type",
        default="AP300",
        help="device type, e.g. AP300 or EL10 (default: AP300)",
    )
    parser.add_argument(
        "-e",
        "--encryption",
        action="store_true",
        help="enable the encrypted handshake (REQUIRED for AP300/AC300)",
    )
    parser.add_argument("--cycles", type=int, default=20, help="cycles per worker (default: 20)")
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="seconds between cycles within a worker (default: 2)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="number of simultaneous pollers (default: 1)",
    )
    parser.add_argument(
        "--results-dir",
        default=_DEFAULT_RESULTS_DIR,
        help="where to write JSON results (default: tools/results)",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="do not write a JSON result file",
    )
    parser.add_argument(
        "--no-dump-data",
        action="store_true",
        help="do not save the register values read each cycle",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        help="logging level (default: WARNING; DEBUG shows handshake frames)",
    )
    args = parser.parse_args()
    args.dump_data = not args.no_dump_data

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.WARNING),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    raise SystemExit(asyncio.run(async_main(args)))


if __name__ == "__main__":
    main()