#!/usr/bin/env python3
"""
Festival dates, the month call, GET links with their cache times, and Tamil-script names.

No server needed. Run with:

    uv run python test_festivals.py
"""

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import (
    MuhurtaRequest,
    PanchangRequest,
    _panchang_cache_seconds,
    app,
    compute_panchang,
    get_festivals,
    limiter,
    scan_muhurta_dates,
)

limiter.enabled = False
client = TestClient(app)
CHENNAI = {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5}
WHERE = "latitude=13.0827&longitude=80.2707&timezone=5.5"
TAMIL = re.compile(r"[\u0b80-\u0bff ]+")

# Chennai, 2026, from mypanchang.com (Drik, Lahiri). Every date of the year is listed.
PUBLISHED_2026 = {
    "pradosham": (
        "01-01 01-16 01-30 02-14 03-01 03-16 03-30 04-15 04-29 05-14 05-28 06-12 "
        "06-27 07-12 07-26 08-10 08-25 09-08 09-24 10-08 10-23 11-06 11-22 12-06 12-21"
    ),
    "ekadasi": (
        "01-14 01-29 02-13 02-27 03-15 03-29 04-13 04-27 05-13 05-27 06-11 06-25 "
        "07-10 07-25 08-09 08-23 09-07 09-22 10-06 10-22 11-05 11-20 12-04 12-20"
    ),
    "amavasai": "01-18 02-17 03-18 04-17 05-16 06-14 07-14 08-12 09-10 10-10 11-08 12-08",
    "pournami": ("01-03 02-01 03-03 04-01 05-01 05-30 06-29 07-29 08-27 09-26 10-25 11-24 12-23"),
    "sankatahara_chaturthi": (
        "01-06 02-05 03-06 04-05 05-05 06-04 07-03 08-02 08-31 09-29 10-29 11-27 12-26"
    ),
    "chaturthi": "01-22 02-21 03-22 04-20 05-20 06-18 07-17 08-16 09-14 10-14 11-13 12-13",
    "shashti": "01-24 02-22 03-24 04-22 05-21 06-20 07-19 08-18 09-16 10-16 11-15 12-15",
    "shivaratri": "01-16 02-15 03-17 04-15 05-15 06-13 07-12 08-11 09-09 10-08 11-07 12-07",
    "krithigai": ("01-27 02-23 03-23 04-19 05-16 06-13 07-10 08-07 09-03 09-30 10-27 11-24 12-21"),
    "arudra_darshan": "01-03 12-24",
    "bhogi": "01-13",
    "pongal": "01-14",
    "mattu_pongal": "01-15",
    "kaanum_pongal": "01-16",
    "thai_amavasai": "01-18",
    "thai_krithigai": "01-27",
    "thai_poosam": "02-01",
    "maha_shivaratri": "02-15",
    "masi_magam": "03-02",
    "rama_navami": "03-26",
    "panguni_uthiram": "04-01",
    "tamil_new_year": "04-14",
    "chitra_pournami": "05-01",
    "vaikasi_visakam": "05-30",
    "aadi_perukku": "08-03",
    "aadi_krithigai": "08-07",
    "aadi_amavasai": "08-12",
    "aadi_pooram": "08-14",
    "varalakshmi_vratham": "08-28",
    "krishna_jayanthi": "09-04",
    "vinayagar_chaturthi": "09-14",
    "mahalaya_amavasai": "10-10",
    "ayudha_pooja": "10-19",
    "vijayadasami": "10-20",
    "deepavali": "11-08",
    "skanda_shashti": "11-15",
    "karthigai_deepam": "11-24",
    "vaikunta_ekadasi": "12-20",
}

# Tamil Nadu government holiday lists. Pongal 2026 is left out: the Sun entered Makara at
# mid-afternoon on 14 January, so the thirukanitha date is the 14th, but the holiday was the 15th.
TN_HOLIDAYS = {
    2025: {
        "pongal": "01-14",
        "thai_poosam": "02-11",
        "tamil_new_year": "04-14",
        "krishna_jayanthi": "08-16",
        "vinayagar_chaturthi": "08-27",
        "ayudha_pooja": "10-01",
        "vijayadasami": "10-02",
        "deepavali": "10-20",
    },
    2026: {
        "thai_poosam": "02-01",
        "tamil_new_year": "04-14",
        "krishna_jayanthi": "09-04",
        "vinayagar_chaturthi": "09-14",
        "ayudha_pooja": "10-19",
        "vijayadasami": "10-20",
        "deepavali": "11-08",
    },
    2027: {
        "pongal": "01-15",
        "thai_poosam": "01-22",
        "tamil_new_year": "04-14",
        "krishna_jayanthi": "08-25",
        "vinayagar_chaturthi": "09-04",
        "ayudha_pooja": "10-08",
        "vijayadasami": "10-09",
        "deepavali": "10-28",
    },
}


def _dates_by_id(year):
    dates = defaultdict(list)
    for day, found in get_festivals(date(year, 1, 1), date(year, 12, 31), **CHENNAI).items():
        for festival in found:
            dates[festival["id"]].append(day.strftime("%m-%d"))
    return dates


def test_2026_matches_published_almanac():
    assert {k: " ".join(v) for k, v in _dates_by_id(2026).items()} == PUBLISHED_2026


def test_tamil_nadu_holidays():
    for year, holidays in TN_HOLIDAYS.items():
        dates = _dates_by_id(year)
        for name, expected in holidays.items():
            assert dates[name] == [expected], (year, name, dates[name])


def test_twenty_years_are_regular():
    """No festival is missed or repeated, and vrathams come round at the right interval."""
    days = defaultdict(list)
    for day, found in get_festivals(date(2020, 1, 1), date(2039, 12, 31), **CHENNAI).items():
        for festival in found:
            days[festival["id"]].append(day)
    fortnightly = {"ekadasi": (13, 17), "pradosham": (13, 17)}
    for name, dates in days.items():
        monthly = (26, 31) if len(dates) > 200 else (330, 400)
        low, high = fortnightly.get(name, monthly)
        gaps = [(later - day).days for day, later in zip(dates, dates[1:], strict=False)]
        assert low <= min(gaps) and max(gaps) <= high, (name, min(gaps), max(gaps))
        if low == 330:
            assert 19 <= len(dates) <= 21, (name, len(dates))


def test_one_day_agrees_with_range():
    """Asking for one day gives what a longer range gives for it."""
    whole = get_festivals(date(2026, 11, 1), date(2026, 11, 30), **CHENNAI)
    for day, found in whole.items():
        assert get_festivals(day, day, **CHENNAI) == {day: found}


def test_month():
    response = client.get(f"/api/month?year=2026&month=11&{WHERE}")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "public, max-age=3600, s-maxage=86400"
    days = response.json()["days"]
    assert [d["date"] for d in days] == [f"2026-11-{n:02d}" for n in range(1, 31)]
    for entry in days[::7]:
        full = compute_panchang(PanchangRequest(date=entry["date"], time="12:00", **CHENNAI))
        same = ("weekday", "tamil_month", "tamil_month_script", "tamil_day", "sunrise")
        for key in (*same, "sunset", "special_yoga", "festivals"):
            assert entry[key] == full[key], (entry["date"], key)
        for key in ("rahu_kalam", "yamagandam", "gulikai_kalam"):
            assert entry[key] == full["inauspicious_timings"][key]
        for key in ("tithi", "nakshatra"):
            assert entry[key]["number"] == full[key]["number"]
    for query, status in (
        ("year=2026&month=13", 422),
        ("year=1800&month=1", 422),
        ("month=1", 422),
    ):
        assert client.get(f"/api/month?{query}&{WHERE}").status_code == status
    polar = client.get("/api/month?year=2026&month=12&latitude=69.65&longitude=18.96&timezone=1")
    assert polar.status_code == 422 and "cache-control" not in polar.headers


def test_links_give_the_same_answer_as_post():
    link = client.get(f"/api/panchang?date=2026-12-26&time=10:00&{WHERE}")
    post = client.post("/api/panchang", json={"date": "2026-12-26", "time": "10:00", **CHENNAI})
    assert link.status_code == post.status_code == 200
    assert link.json() == post.json()
    assert "cache-control" not in post.headers
    today = client.get(f"/api/today?{WHERE}")
    assert today.headers["cache-control"] == "public, max-age=60, s-maxage=60"
    assert today.json()["current"]["as_of_source"] == "now"
    bad = client.get(f"/api/panchang?date=2026-13-01&{WHERE}")
    assert bad.status_code == 422 and "cache-control" not in bad.headers


def test_cache_times():
    ist = timezone(timedelta(hours=5.5))
    now = datetime(2026, 12, 26, 23, 0, tzinfo=ist)

    def seconds(day, time=None):
        return _panchang_cache_seconds(PanchangRequest(date=day, time=time, **CHENNAI), now)

    assert seconds("2026-12-25") == 86400
    assert seconds("2026-12-26") == 60
    assert seconds("2026-12-26", "09:00") == 86400
    # Tomorrow becomes "today" in an hour, and then its current block follows the clock.
    assert seconds("2026-12-27") == 3600
    assert seconds("2027-06-01") == 86400


def test_tamil_script_names():
    data = compute_panchang(PanchangRequest(date="2026-12-23", time="10:00", **CHENNAI))
    names = [data["tamil_month_script"], data["weekday"]["tamil_script"]]
    names += [data["moon_sign"]["tamil"], data["lagnam"]["tamil"]]
    for key in ("tithi", "nakshatra", "naama_yoga", "karana"):
        names.append(data[key]["tamil"])
        names += [entry["tamil"] for entry in data[f"{key}_list"]]
        names += [data["current"][key]["tamil"], data["current"][key]["next"]["tamil"]]
    for part in ("current_moon", "chandrashtamam"):
        names += [data["chandrashtamam"][part][key]["tamil"] for key in ("rasi", "nakshatra")]
    names += [festival["tamil"] for festival in data["festivals"]]
    assert all(TAMIL.fullmatch(name) for name in names), names
    assert data["tamil_month_script"] == "மார்கழி"
    assert data["weekday"] == {"english": "Wednesday", "tamil": "Budhan", "tamil_script": "புதன்"}
    # Full moon and new moon have their own names.
    for day, name in (("2026-12-23", "பௌர்ணமி"), ("2026-12-08", "அமாவாசை")):
        noon = compute_panchang(PanchangRequest(date=day, time="12:00", **CHENNAI))
        assert noon["current"]["tithi"]["tamil"] == name


def test_muhurta_scan_still_works():
    request = MuhurtaRequest(start_date="2026-05-01", end_date="2026-05-31", **CHENNAI)
    assert scan_muhurta_dates(request)


if __name__ == "__main__":
    tests = [fn for name, fn in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"  ✓ {test.__name__}")
    print(f"✅ {len(tests)} festival, month and link tests passed")
