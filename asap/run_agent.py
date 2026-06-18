#!/usr/bin/env python3
"""Start or exercise one ASAP agent instance.

Local agent capability tests use `python -m asap.agents.<agent> --task ...`.
This runner is for the final Band collaboration layer and its structured bridge
fallback modes.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from asap.config import get_instance
from asap.transports.band import BandAgentRuntime, BandDirectory


def _read_message(message_file: str | None) -> str:
    if message_file:
        return Path(message_file).read_text(encoding="utf-8")
    return sys.stdin.read()


def _print_outbounds(outbounds) -> None:
    if not outbounds:
        print("[]")
        return
    for index, outbound in enumerate(outbounds, start=1):
        if index > 1:
            print("\n--- ASAP OUTBOUND MESSAGE ---\n")
        print(outbound.text)


async def run(
    instance_name: str,
    manifest: str | None = None,
    *,
    mode: str = "sdk",
    message_file: str | None = None,
) -> None:
    manifest_path = Path(manifest) if manifest else None
    instance = get_instance(instance_name, manifest_path)
    directory = BandDirectory.load(manifest_path)
    runtime = BandAgentRuntime(instance, directory=directory)

    if mode == "once":
        message = _read_message(message_file)
        outbounds = await runtime.handle_room_message(message)
        _print_outbounds(outbounds)
        return

    if mode == "bridge":
        message = _read_message(message_file)
        outbounds = await runtime.handle_room_message(message)
        _print_outbounds(outbounds)
        return

    print(f"Starting {instance.name} ({instance.agent_class}) on Band as {instance.handle}")
    if mode == "auto":
        print("Auto mode uses the Band SDK runtime. If structured callbacks are unavailable, use --mode once/bridge as fallback.")
    await runtime.run()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Start one configured ASAP Band agent or structured bridge")
    parser.add_argument("agent", help="Agent instance name from agent_manifest.local.json/example")
    parser.add_argument("--manifest", help="Optional manifest path")
    parser.add_argument("--mode", choices=["sdk", "once", "bridge", "auto"], default="sdk")
    parser.add_argument("--message-file", help="Read one Band room message from a file instead of stdin")
    args = parser.parse_args()
    asyncio.run(run(args.agent, args.manifest, mode=args.mode, message_file=args.message_file))


if __name__ == "__main__":
    main()
