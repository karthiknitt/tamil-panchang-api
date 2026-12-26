#!/usr/bin/env python3
"""
Unit tests for the time-aware "current" block and karana_list of compute_panchang().

Pure function tests (no server needed). Run with:

    uv run python test_time_aware.py

Reference day: 2026-12-21, Chennai. Bharani nakshatra ends and Karthigai begins at
about 13:08 IST, so the same date asked at 11:00 and at 14:00 must give different
"current" nakshatras while the classic sunrise-based fields stay the same.
"""

from datetime import datetime, timedelta

from app import (
    UTC,
    PanchangRequest,
    _element_nakshatra,
    compute_panchang,
    get_chandrashtamam,
    get_element_at,
    local_datetime_to_jd,
)

CHENNAI = {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5}
DATE = "2026-12-21"


def _panchang(time=None, date=DATE):
    return compute_panchang(PanchangRequest(date=date, time=time, **CHENNAI))


def _parse(iso):
    return datetime.fromisoformat(iso)


def test_nakshatra_changes_within_day():
    morning = _panchang("11:00")
    afternoon = _panchang("14:00")

    # Classic fields are sunrise-based and do not depend on the requested time.
    assert morning["nakshatra"] == afternoon["nakshatra"]
    assert morning["nakshatra"]["name"] == "Bharani"

    assert morning["current"]["nakshatra"]["name"] == "Bharani"
    assert morning["current"]["nakshatra"]["next"]["name"] == "Karthigai"
    assert afternoon["current"]["nakshatra"]["name"] == "Karthigai"

    # The boundary agrees between the two requests and with nakshatra_list (minute scan).
    change = _parse(morning["current"]["nakshatra"]["end_iso"])
    assert change == _parse(afternoon["current"]["nakshatra"]["start_iso"])
    assert change.strftime("%H:%M") in ("13:08", "13:09")
    listed_end = morning["nakshatra_list"][0]["end"]
    assert abs(
        change - change.replace(hour=int(listed_end[:2]), minute=int(listed_end[3:5]), second=0)
    ) <= timedelta(minutes=2)


def test_every_element_brackets_the_moment():
    data = _panchang("11:00")
    current = data["current"]
    as_of = _parse(current["as_of_iso"])
    assert current["as_of_source"] == "requested"
    for key in ("tithi", "nakshatra", "naama_yoga", "karana", "moon_sign"):
        element = current[key]
        start, end = _parse(element["start_iso"]), _parse(element["end_iso"])
        assert start <= as_of < end, key
        assert element["next"]["start_iso"] == element["end_iso"], key
        assert element["next"]["number"] != element["number"], key


def test_transition_is_precise():
    """Just before the computed end the element is unchanged; just after, it has moved on."""
    as_of = datetime(2026, 12, 21, 11, 0, tzinfo=UTC) - timedelta(hours=5, minutes=30)
    jd = local_datetime_to_jd(as_of)
    element = get_element_at(_element_nakshatra, jd, 5.5, DATE)
    end_jd = local_datetime_to_jd(_parse(element["end_iso"]))
    two_seconds = 2 / 86400
    assert _element_nakshatra(end_jd - two_seconds)["number"] == element["number"]
    assert _element_nakshatra(end_jd + two_seconds)["number"] == element["next"]["number"]


def test_karana_list_covers_tamil_day():
    data = _panchang("11:00")
    karanas = data["karana_list"]
    assert len(karanas) >= 2
    assert karanas[0]["start"] == data["sunrise"]
    for prev, nxt in zip(karanas, karanas[1:], strict=False):
        assert prev["end"] == nxt["start"]
        assert prev["name"] != nxt["name"] or prev["number"] != nxt["number"]
    # Karana in force at 11:00 must be one of the listed karanas.
    assert data["current"]["karana"]["name"] in {k["name"] for k in karanas}


def test_time_slots_and_dependants():
    current = _panchang("11:00")["current"]
    assert current["hora"] is not None and current["gowri"] is not None
    assert current["hora"]["start"] <= "11:00:00" < current["hora"]["end"]
    # Slot lookup is to the second: Monday's hora 9 starts at 14:00:31.
    assert _panchang("14:00")["current"]["hora"]["hora_number"] == 8
    assert _panchang("14:01")["current"]["hora"]["hora_number"] == 9
    assert current["gowri"]["start"] <= "11:00:00" < current["gowri"]["end"]
    assert isinstance(current["active_inauspicious"], list)
    # Nakshatra-derived fields follow the *current* nakshatra.
    assert current["chandrashtamam"]["current_moon"]["nakshatra"]["name"] == "Bharani"
    after = _panchang("14:00")["current"]
    assert after["chandrashtamam"]["current_moon"]["nakshatra"]["name"] == "Karthigai"


def test_chandrashtamam_counts_from_the_birth_position():
    """The Moon is in the 8th rasi / 17th star counted from the affected birth rasi / star."""

    def affected(moon_rasi, moon_star, star_name):
        result = get_chandrashtamam(moon_rasi - 1, moon_star - 1, star_name)["chandrashtamam"]
        return result["rasi"]["name"], result["nakshatra"]["name"]

    # Moon in Vrischika / Anusham is Chandrashtamam for Mesha / Aswini.
    assert affected(8, 17, "Anusham") == ("Mesha", "Aswini")
    assert affected(8, 18, "Kettai") == ("Mesha", "Bharani")
    # Wraps around: Moon in Mesha / Bharani is Chandrashtamam for Kanya / Hastham.
    assert affected(1, 2, "Bharani") == ("Kanya", "Hastham")

    # Counting forward again from every affected birth position returns to the Moon.
    for rasi in range(12):
        for star in range(27):
            born = get_chandrashtamam(rasi, star, "")["chandrashtamam"]
            assert (born["rasi"]["number"] - 1 + 7) % 12 == rasi
            assert (born["nakshatra"]["number"] - 1 + 16) % 27 == star

    # Both the sunrise block and the "current" block of a real day use the rule.
    data = _panchang("11:00")
    for block in (data["chandrashtamam"], data["current"]["chandrashtamam"]):
        assert block["current_moon"]["rasi"]["name"] == "Mesha"
        assert block["chandrashtamam"]["rasi"]["name"] == "Kanya"
        assert block["chandrashtamam"]["nakshatra"]["name"] == "Hastham"
        assert "Kanya" in block["description"] and "Kanya" in block["advice"]


def test_before_sunrise_and_defaults():
    early = _panchang("05:00")["current"]
    assert early["before_sunrise"] is True
    # 05:00 on Monday still belongs to Sunday's Tamil day: its night hora 23 (Venus).
    assert early["hora"]["hora_number"] == 23
    assert early["hora"]["planet"] == "Venus"
    assert early["hora"]["start"] <= "05:00:00" < early["hora"]["end"]
    assert early["gowri"] is not None
    # Just after midnight, the slot comes from the night half of the previous day.
    after_midnight = _panchang("00:30", "2026-12-22")["current"]
    assert after_midnight["hora"]["hora_number"] == 19

    # A past date without a time describes sunrise.
    past = _panchang(None, "2024-11-27")
    assert past["current"]["as_of_source"] == "sunrise"
    assert past["current"]["as_of"] == past["sunrise"]
    assert past["current"]["nakshatra"]["name"] == past["nakshatra"]["name"]


def test_time_validation():
    for bad in ("24:00", "9:00", "11:60", "noon"):
        try:
            PanchangRequest(date=DATE, time=bad, **CHENNAI)
        except ValueError:
            continue
        raise AssertionError(f"time={bad!r} should be rejected")
    PanchangRequest(date=DATE, time="23:59:59", **CHENNAI)


def main():
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
        print(f"  ✓ {test.__name__}")
    print(f"✅ {len(tests)} time-aware panchang tests passed")


if __name__ == "__main__":
    main()
