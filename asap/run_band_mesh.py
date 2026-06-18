#!/usr/bin/env python3
"""Start all representative ASAP agents on Band."""
from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from asap.config import load_agent_instances
from asap.transports.band import BandAgentRuntime, BandDirectory, BandCaseStore


logger = logging.getLogger(__name__)


async def _run_runtime_with_retry(runtime: BandAgentRuntime, *, retry_delay: float = 30.0) -> None:
    while True:
        try:
            await runtime.run()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("ASAP Band runtime %s crashed; retrying in %.1fs", runtime.core.name, retry_delay)
            await asyncio.sleep(retry_delay)


async def main_async(manifest: str | None = None, *, mode: str = "sdk") -> None:
    manifest_path = Path(manifest) if manifest else None
    instances = load_agent_instances(manifest_path)
    directory = BandDirectory.from_instances(instances)
    case_store = BandCaseStore()
    runtimes = [BandAgentRuntime(instance, directory=directory, case_store=case_store) for instance in instances]
    print("Starting ASAP representative mesh on Band:")
    for instance in instances:
        print(f"- {instance.name} ({instance.agent_class}) as {instance.handle}")
    if mode in {"sdk", "auto"}:
        if mode == "auto":
            print("Auto mode uses the Band SDK runtime. Use run_agent --mode once/bridge for structured fallback checks.")
        await asyncio.gather(*(_run_runtime_with_retry(runtime) for runtime in runtimes))
        return
    print("Mesh bridge mode does not connect to Band directly. Use run_agent --mode once for deterministic per-agent bridge checks.")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Start representative ASAP Band mesh")
    parser.add_argument("--manifest", help="Optional manifest path")
    parser.add_argument("--mode", choices=["sdk", "bridge", "auto"], default="sdk")
    args = parser.parse_args()
    asyncio.run(main_async(args.manifest, mode=args.mode))


if __name__ == "__main__":
    main()
