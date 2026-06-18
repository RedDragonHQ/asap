#!/usr/bin/env python3
"""Export a safe static ASAP dashboard snapshot from Band REST.

This is a local developer tool. It performs read-only Band REST calls and writes a
JSON file consumed by the static dashboard. It does not create rooms, send
messages, start cases, call DeepSeek, or invoke scanner tools.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from dashboard.band_readonly import BandReadOnlyClient, BandReadOnlyError
from dashboard.case_snapshot import build_case_snapshot, room_list_snapshot

DEFAULT_OUT = Path(__file__).resolve().parent / "data" / "demo-case.json"


async def list_rooms(page_size: int, manifest: str | None) -> None:
    client = BandReadOnlyClient(manifest_path=Path(manifest) if manifest else None)
    rooms = await client.list_rooms(page_size=page_size)
    for room in room_list_snapshot(rooms):
        print(
            json.dumps(
                {
                    "id": room.get("id"),
                    "title": room.get("title"),
                    "task_id": room.get("task_id"),
                    "updated_at": room.get("updated_at"),
                },
                ensure_ascii=False,
            )
        )


async def export_snapshot(chat_id: str, output: Path, page_size: int, manifest: str | None) -> None:
    client = BandReadOnlyClient(manifest_path=Path(manifest) if manifest else None)
    room, participants, messages = await client.room_snapshot(chat_id, page_size=page_size)
    snapshot = build_case_snapshot(room, participants, messages, mode="static_snapshot")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote static ASAP dashboard snapshot: {output}")
    print(f"Case: {snapshot['case']['case_id']} target={snapshot['case']['target']} status={snapshot['case']['status']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export read-only Band room state into a static ASAP dashboard snapshot")
    parser.add_argument("--manifest", help="Optional ASAP agent manifest path")
    parser.add_argument("--list-rooms", action="store_true", help="List recent rooms visible to the dashboard reader agent")
    parser.add_argument("--chat-id", help="Band chat/room id to export")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Output JSON path")
    parser.add_argument("--page-size", type=int, default=150)
    args = parser.parse_args()

    try:
        if args.list_rooms:
            asyncio.run(list_rooms(args.page_size, args.manifest))
            return
        if not args.chat_id:
            parser.error("--chat-id is required unless --list-rooms is used")
        asyncio.run(export_snapshot(args.chat_id, Path(args.out), args.page_size, args.manifest))
    except BandReadOnlyError as exc:
        raise SystemExit(f"Band read failed: {exc}") from exc


if __name__ == "__main__":
    main()
