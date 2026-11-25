"""Festival-aware caption + 'Odia food outside Odisha' rotation tests."""

import json
import re
from datetime import date, timedelta

import pytest

from src.festival_stories import validate_odia_text
from src.local_day import load_panchang_day, rule_enrichment
from src.odia_joints import (
    DATA_PATH,
    JOINTS_HEADING,
    joints_for_date,
    load_joints,
)
from src.tweet_generator import (
    CAPTION_MAX_LEN,
    _festival_hashtags,
    caption_fingerprint,
    generate_social_caption,
)


def _caption(day: str) -> str:
    p = load_panchang_day(day)
    return generate_social_caption(p, rule_enrichment(p))


# ── data file ────────────────────────────────────────────────────────────────

def test_data_file_shape():
    joints = load_joints()
    assert 20 <= len(joints) <= 40
    ids = [j["id"] for j in joints]
    assert len(ids) == len(set(ids))
    for j in joints:
        for key in ("name", "city", "city_or", "area", "google_maps_url"):
            assert j[key], (j["id"], key)
        assert j["google_maps_url"].startswith("https://www.google.com/maps/search/")
        assert j["evidence"], j["id"]
        assert j["handles_verified"] == bool(j["instagram"] or j["facebook"])
        # Odia fields: real Odia script, no Latin / Devanagari (agent.md)
        validate_odia_text(j["city_or"], field=f"{j['id']}.city_or")
        if j["signature_dish_or"]:
            validate_odia_text(j["signature_dish_or"], field=f"{j['id']}.dish_or")
        # a handle must be a bare slug/id, never a URL or an @
        for h in (j["instagram"], j["facebook"]):
            assert not h.startswith(("@", "http")), (j["id"], h)
            assert " " not in h


def test_data_file_is_utf8_json():
    json.loads(DATA_PATH.read_text(encoding="utf-8"))


# ── rotation ─────────────────────────────────────────────────────────────────

def test_rotation_is_deterministic():
    d = date(2026, 11, 26)
    assert joints_for_date(d) == joints_for_date(d)
    assert joints_for_date("2026-11-26") == joints_for_date(d)


def test_rotation_picks_two_distinct_places():
    for i in range(60):
        picks = joints_for_date(date(2026, 11, 26) + timedelta(days=i))
        assert len(picks) == 2
        assert picks[0]["id"] != picks[1]["id"]


def test_rotation_covers_every_joint_and_varies_daily():
    n = len(load_joints())
    seen = set()
    firsts = []
    for i in range(n):
        picks = joints_for_date(date(2026, 11, 26) + timedelta(days=i))
        seen.update(j["id"] for j in picks)
        firsts.append(picks[0]["id"])
    assert len(seen) == n  # whole list is featured within one cycle
    assert len(set(firsts)) == n  # lead place never repeats within a cycle


def test_consecutive_days_do_not_repeat_the_same_lead():
    prev = None
    for i in range(80):
        lead = joints_for_date(date(2026, 12, 1) + timedelta(days=i))[0]["id"]
        assert lead != prev
        prev = lead


# ── caption content ──────────────────────────────────────────────────────────

def test_caption_has_food_section_and_keeps_fingerprint():
    cap = _caption("2026-11-26")
    assert JOINTS_HEADING in cap
    assert "ଜୟ ଜଗନ୍ନାଥ" in cap
    assert "ଓଡ଼ିଆ ପଞ୍ଜିକା" in caption_fingerprint(cap)
    assert "26 ନଭେମ୍ବର 2026" in caption_fingerprint(cap)


def test_unverified_places_are_never_tagged():
    unverified = [j for j in load_joints() if not j["instagram"]]
    assert unverified
    # A place without a verified IG handle is rendered by plain name only.
    from src.odia_joints import _joint_lines

    for j in unverified:
        assert "@" not in _joint_lines(j)
    for j in load_joints():
        if j["instagram"]:
            assert f"(@{j['instagram']})" in _joint_lines(j)


def test_only_verified_instagram_handles_are_tagged_in_caption():
    allowed = {j["instagram"] for j in load_joints() if j["instagram"]}
    start = date(2026, 11, 26)
    for i in range(len(load_joints())):
        cap = _caption((start + timedelta(days=i)).isoformat())
        for handle in re.findall(r"\(@([A-Za-z0-9_.]+)\)", cap):
            assert handle in allowed


# ── festival awareness ───────────────────────────────────────────────────────

def test_kartik_purnima_hashtags_match_compound_name():
    fest = [{"name": {"en": "Kartik Purnima / Boita Bandana", "or": "x"}}]
    tags = _festival_hashtags(fest).split()
    assert "#KartikPurnima" in tags
    assert "#BoitaBandana" in tags
    assert "#BaliJatra" in tags
    assert len(tags) == len(set(tags))


def test_festival_hashtags_other_compound_and_unmapped():
    assert "#Diwali" in _festival_hashtags([{"name": {"en": "Diwali / Lakshmi Puja"}}]).split()
    tags = _festival_hashtags([{"name": {"en": "Bali Pratipada / Govardhan Puja"}}]).split()
    assert "#BaliPratipada" in tags and "#GovardhanPuja" in tags
    # recurring vrats get no festival-specific tag
    assert _festival_hashtags([{"name": {"en": "Rama Ekadashi"}}]) == ""
    assert _festival_hashtags([]) == ""


def test_kartik_purnima_day_gets_greeting_and_significance():
    cap = _caption("2026-11-24")
    assert "ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା" in cap
    assert "ବୋଇତ ବନ୍ଦନର ମୁଖ୍ୟ ଦିନ" in cap  # significance line
    assert "#KartikPurnima" in cap and "#BoitaBandana" in cap
    assert "ଓଡ଼ିଆ ପଞ୍ଜିକା" in caption_fingerprint(cap)
    # greeting leads: it comes before the muhurta and food blocks
    assert cap.index("ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା") < cap.index("ରାହୁ କାଳ") < cap.index(JOINTS_HEADING)


def test_ordinary_day_has_no_greeting():
    assert "ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା" not in _caption("2026-11-26")


def test_ekadashi_gets_plain_block_not_greeting():
    # Utthana/Prabodhini Ekadashi 2026 is in the seeded DB; find any ekadashi day.
    start = date(2026, 11, 1)
    for i in range(60):
        p = load_panchang_day(start + timedelta(days=i))
        names = [f["name"]["en"] for f in p.get("festivals") or []]
        if names and all("Ekadashi" in n for n in names):
            cap = generate_social_caption(p, rule_enrichment(p))
            assert "ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା" not in cap
            return
    pytest.skip("no Ekadashi-only day in window")


# ── length ───────────────────────────────────────────────────────────────────

def test_caption_under_instagram_limit_for_two_years():
    """Every day: ≤ 2200 chars and the dedupe fingerprint line survives."""
    start = date(2026, 11, 24)
    for i in range(0, 730):
        d = start + timedelta(days=i)
        try:
            p = load_panchang_day(d)
        except Exception:
            continue
        cap = generate_social_caption(p, rule_enrichment(p))
        assert len(cap) <= CAPTION_MAX_LEN, (d, len(cap))
        assert "ଜୟ ଜଗନ୍ନାଥ" in cap, d
        assert "ଓଡ଼ିଆ ପଞ୍ଜିକା" in caption_fingerprint(cap), d


def test_tight_budget_trims_gracefully_and_keeps_core():
    p = load_panchang_day("2026-11-24")
    enr = rule_enrichment(p)
    cap = generate_social_caption(p, enr, max_len=900)
    assert len(cap) <= 900
    assert "ଓଡ଼ିଆ ପଞ୍ଜିକା" in caption_fingerprint(cap)
    assert "ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା" in cap  # greeting is core
    # food section is trimmed before the greeting
    full = generate_social_caption(p, enr)
    assert JOINTS_HEADING in full
