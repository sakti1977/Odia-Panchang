"""
Daily "authentic Odia food outside Odisha" caption section.

Data lives in data/odia_joints.json. Handles (instagram / facebook) are filled
only when verified from the place's own site or a reliable profile; a blank
handle means the caption names the place in plain text and never tags it.

Selection is deterministic by date (no randomness), so reruns of the same day
always pick the same places.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "odia_joints.json"

JOINTS_HEADING = "🍛 ଓଡ଼ିଆ ସ୍ୱାଦ — ଓଡ଼ିଶା ବାହାରେ"
JOINTS_NOTE = "ଯିବା ପୂର୍ବରୁ ଖୋଲା ଅଛି କି ନାହିଁ ଯାଞ୍ଚ କରିନିଅନ୍ତୁ।"
JOINTS_PER_DAY = 2


@lru_cache(maxsize=1)
def load_joints() -> tuple[dict, ...]:
    with open(DATA_PATH, encoding="utf-8") as fh:
        doc = json.load(fh)
    return tuple(doc.get("joints") or [])


def _city_interleaved(joints: tuple[dict, ...]) -> list[dict]:
    """Round-robin across cities so consecutive picks are rarely the same city."""
    by_city: dict[str, list[dict]] = {}
    for j in sorted(joints, key=lambda x: x["id"]):
        by_city.setdefault(j["city"], []).append(j)
    cities = sorted(by_city, key=lambda c: (-len(by_city[c]), c))
    order: list[dict] = []
    i = 0
    while any(by_city.values()):
        c = cities[i % len(cities)]
        if by_city[c]:
            order.append(by_city[c].pop(0))
        i += 1
    return order


def joints_for_date(day: str | date, count: int = JOINTS_PER_DAY) -> list[dict]:
    """Pick `count` distinct joints for a date, rotating through the whole list."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    order = _city_interleaved(load_joints())
    if not order:
        return []
    count = max(0, min(count, len(order)))
    start = (d.toordinal() * count) % len(order)
    return [order[(start + k) % len(order)] for k in range(count)]


def _joint_lines(j: dict) -> str:
    handle = (j.get("instagram") or "").strip().lstrip("@")
    name = j["name"]
    title = f"📍 {name} (@{handle})" if handle else f"📍 {name}"
    line2 = f"{j['area']}, {j['city_or']}"
    lines = [title, line2]
    if j.get("signature_dish_or"):
        lines.append(f"🍽️ {j['signature_dish_or']}")
    if j.get("google_maps_url"):
        lines.append(f"🗺️ {j['google_maps_url']}")
    return "\n".join(lines)


def joints_caption_block(day: str | date, count: int = JOINTS_PER_DAY) -> str:
    picks = joints_for_date(day, count)
    if not picks:
        return ""
    head = f"{JOINTS_HEADING}\n{JOINTS_NOTE}"
    return "\n\n".join([head] + [_joint_lines(j) for j in picks])


def joints_hashtags() -> str:
    return "#OdiaFood"
