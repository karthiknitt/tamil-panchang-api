#!/usr/bin/env python3
"""
Compare compute_panchang() with published almanacs, across cities and days.

Pure function tests (no server needed). Run with:

    uv run python test_almanac.py

test_almanac_data.json holds one month for each of six cities from mypanchang.com, which
uses the same (Drik, Lahiri) method. Each day is
[day, tamil_day, sunrise, sunset, tithis, nakshatras], where tithis and nakshatras list
[number, end] for those that end before the next sunrise, or a null end for one that lasts
all day. All times are minutes after local midnight and can run past 24:00.
"""

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException

from app import (
    NAKSHATRAS_TAMIL,
    PanchangRequest,
    compute_panchang,
    get_amirthathi_yoga,
    get_karana,
    get_special_yoga,
)

CITIES = json.loads(Path(__file__).with_name("test_almanac_data.json").read_text())
CHENNAI = {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5}


def _panchang(day, time=None, **location):
    return compute_panchang(PanchangRequest(date=str(day), time=time, **location))


def _minutes(text, day):
    """'HH:MM:SS' or 'HH:MM:SS (YYYY-MM-DD)' to minutes after midnight of ``day``."""
    clock, _, suffix = text.partition(" ")
    hours, minutes, seconds = map(int, clock.split(":"))
    # Raises ValueError for dates that do not exist, such as 2026-11-31.
    end_day = date.fromisoformat(suffix.strip("()")) if suffix else day
    return (end_day - day).days * 1440 + hours * 60 + minutes + seconds / 60


def _cities_and_days():
    for city in CITIES:
        location = {k: city[k] for k in ("latitude", "longitude", "timezone")}
        for number, *expected in city["days"]:
            day = date.fromisoformat(f"{city['month']}-{number:02d}")
            yield f"{city['city']} {day}", day, _panchang(day, **location), expected


def test_six_cities_match_published_months():
    days = 0
    for label, day, data, expected in _cities_and_days():
        tamil_day, sunrise, sunset, tithis, nakshatras = expected
        assert data["tamil_day"] == tamil_day, label
        # The source uses the Sun's centre rather than its upper limb, so allow a few minutes.
        assert abs(_minutes(data["sunrise"], day) - sunrise) <= 6, label
        assert abs(_minutes(data["sunset"], day) - sunset) <= 6, label

        for field, published in (("tithi", tithis), ("nakshatra", nakshatras)):
            assert data[field]["number"] == published[0][0], (label, field)
            for entry, (number, end) in zip(data[f"{field}_list"], published, strict=False):
                assert entry["number"] == number, (label, field)
                if end is not None:
                    assert abs(_minutes(entry["end"], day) - end) <= 2, (label, field, entry, end)
        days += 1
    assert days == sum(len(c["days"]) for c in CITIES) >= 180


def test_lists_are_continuous_and_dates_exist():
    """Each entry starts when the previous one ends, on a date that exists."""
    for label, day, data, _ in _cities_and_days():
        for field in ("tithi_list", "nakshatra_list", "naama_yoga_list", "karana_list"):
            entries = data[field]
            assert entries[0]["start"] == data["sunrise"], (label, field)
            for previous, entry in zip(entries, entries[1:], strict=False):
                assert previous["end"] == entry["start"], (label, field)
            assert (
                1430
                <= _minutes(entries[-1]["end"], day) - _minutes(entries[0]["start"], day)
                <= 1450
            ), (label, field)


# prokerala.com, Chennai, December 2026: karanas from the one at sunrise, with end times.
PUBLISHED_KARANAS = {
    20: [("Vanija", "09:18"), ("Vishti", "20:15"), ("Bava", None)],
    21: [("Bava", "07:00"), ("Balava", "17:36"), ("Kaulava", "28:04"), ("Taitila", None)],
    22: [("Taitila", "14:24"), ("Garaja", "24:38"), ("Vanija", None)],
    23: [("Vanija", "10:47"), ("Vishti", "20:53"), ("Bava", None)],
    24: [("Bava", "06:58"), ("Balava", "17:02"), ("Kaulava", "27:07"), ("Taitila", None)],
    25: [("Taitila", "13:15"), ("Garaja", "23:26"), ("Vanija", None)],
    26: [("Vanija", "09:42"), ("Vishti", "20:05"), ("Bava", None)],
}


def _clock(text):
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def test_karana_matches_almanac():
    for number, published in PUBLISHED_KARANAS.items():
        day = date(2026, 12, number)
        data = _panchang(day, **CHENNAI)
        assert data["karana"]["name"] == published[0][0], day
        assert [k["name"] for k in data["karana_list"]] == [name for name, _ in published], day
        for entry, (_, end) in zip(data["karana_list"], published, strict=True):
            if end:
                assert abs(_minutes(entry["end"], day) - _clock(end)) <= 2, (day, entry)


def test_karana_cycle():
    """Kimstughna opens the lunar month, 7 karanas repeat 8 times, 3 fixed ones close it."""
    names = [get_karana(0, 6 * i + 3)["name"] for i in range(60)]
    movable = ["Bava", "Balava", "Kaulava", "Taitila", "Garaja", "Vanija", "Vishti"]
    assert names == ["Kimstughna", *movable * 8, "Shakuni", "Chatushpada", "Naga"]


# prokerala.com (thirukanithapanchangam.com for Saturday), Chennai.
PUBLISHED_DHURMUHURTHAM = {
    "2026-12-20": [("16:13", "16:58")],
    "2026-12-21": [("12:29", "13:14"), ("14:43", "15:28")],
    "2026-12-22": [("08:45", "09:30"), ("22:50", "23:41")],
    "2026-12-23": [("11:45", "12:30")],
    "2026-12-24": [("10:16", "11:00"), ("14:45", "15:30")],
    "2026-12-25": [("08:46", "09:31"), ("12:31", "13:16")],
    "2030-01-05": [("06:32", "07:18"), ("07:18", "08:03")],
}


def test_dhurmuhurtham_matches_almanac():
    for text, published in PUBLISHED_DHURMUHURTHAM.items():
        day = date.fromisoformat(text)
        result = _panchang(day, **CHENNAI)["inauspicious_timings"]["dhurmuhurtham"]
        assert len(result["periods"]) == len(published), day
        assert result["start"] == result["periods"][0]["start"], day
        for period, (start, end) in zip(result["periods"], published, strict=True):
            assert abs(_minutes(period["start"], day) - _clock(start)) <= 6, (day, period)
            assert abs(_minutes(period["end"], day) - _clock(end)) <= 6, (day, period)


def test_second_dhurmuhurtham_is_active_and_filtered():
    tuesday = _panchang("2026-12-22", time="23:00", **CHENNAI)
    assert "dhurmuhurtham" in tuesday["current"]["active_inauspicious"]
    night = tuesday["inauspicious_timings"]["dhurmuhurtham"]["periods"][1]
    for slot in tuesday["hora"]["night"] + tuesday["nalla_neram"]["night"]:
        start, end = slot["start"][:8], slot["end"][:8]
        if start > "17:00:00" and end > start:  # slots wholly before midnight
            assert end <= night["start"] or start >= night["end"], slot


# prokerala.com, Chennai: nakshatra at sunrise and after its change.
PUBLISHED_ANANDADI = {
    "2026-12-20": ["Ananda", "Kaladanda"],
    "2026-12-21": ["Chara", "Sthira"],
    "2026-12-22": ["Gada", "Matanga"],
    "2026-12-23": ["Shubha", "Amrita", "Musala"],
    "2026-12-24": ["Kana", "Siddhi"],
    "2026-12-25": ["Lambaka", "Utpata"],
    "2026-12-26": ["Mitra", "Manasa"],
    # thirukanithapanchangam.com; these cross the uncounted star Abhijit.
    "2030-01-01": ["Vajra", "Mudgara"],
    "2030-01-05": ["Rakshasa", "Sthira"],
}


def test_amirthathi_yoga_matches_almanac():
    for text, published in PUBLISHED_ANANDADI.items():
        day = date.fromisoformat(text)
        data = _panchang(day, **CHENNAI)
        weekday = day.isoweekday() % 7
        names = [get_amirthathi_yoga(weekday, n["number"])["name"] for n in data["nakshatra_list"]]
        assert names == published, day
        assert data["amirthathi_yoga"]["name"] == published[0], day


# The nakshatras that are not Siddha, by weekday from Sunday (Tamil Amirthathi yogam table),
# from snrj3412.blogspot.com and ungalvazhkkai.seithisaral.in. A third list, at
# thirukanithapanchangam.com, differs only in calling two of these Siddha rather than Marana:
# Tuesday + Sadayam and Friday + Makam.
SPECIAL_YOGA_LISTS = [
    {
        "Amrita": "Uthiram Moolam Uthiradam Thiruvonam Uthirattathi Revathi",
        "Marana": "Makam Visakam Anusham Kettai Avittam",
        "Prabalarishta": "Bharani",
    },
    {
        "Amrita": "Rohini Punarpoosam Swathi Thiruvonam",
        "Marana": "Karthigai Makam Visakam Pooradam Uthiradam Poorattathi",
        "Prabalarishta": "Chithirai",
    },
    {
        "Amrita": "Rohini Uthiram Moolam Uthirattathi",
        "Marana": "Thiruvathirai Visakam Kettai Sadayam Poorattathi",
        "Prabalarishta": "Uthiradam",
    },
    {
        "Amrita": "Karthigai Puram Uthiram Pooradam Uthiradam Poorattathi",
        "Marana": "Aswini Hastham Moolam Revathi",
        "Prabalarishta": "Avittam",
    },
    {
        "Amrita": "Aswini Punarpoosam Makam Swathi",
        "Marana": "Karthigai Rohini Mirugasiridam Thiruvathirai Uthiram Sadayam",
        "Prabalarishta": "Kettai",
    },
    {
        "Amrita": "Aswini Hastham Moolam",
        "Marana": "Rohini Poosam Ayilyam Makam Kettai Thiruvonam",
        "Prabalarishta": "Pooradam",
    },
    {
        "Amrita": "Rohini Makam Sadayam",
        "Marana": "Ayilyam Uthiram Hastham Chithirai Poorattathi",
        "Prabalarishta": "Revathi",
    },
]


def test_special_yoga_table():
    for weekday, lists in enumerate(SPECIAL_YOGA_LISTS):
        expected = {name: yoga for yoga, names in lists.items() for name in names.split()}
        assert set(expected) <= set(NAKSHATRAS_TAMIL)
        for number, name in enumerate(NAKSHATRAS_TAMIL, start=1):
            result = get_special_yoga(weekday, number)
            assert result["name"] == expected.get(name, "Siddha"), (weekday, name)
            assert "Unknown" not in result["type"]


def test_requested_date_is_used_everywhere():
    """The panchang day starts on the requested date at every longitude, all year."""
    for latitude, longitude, timezone in (
        (51.5, -0.1, 0),
        (40.7, -74.0, -5),
        (21.3, -157.9, -10),
        (-36.8, 174.8, 12),
        (13.1, 80.3, 5.5),
        (-13.8, -171.8, 13),
    ):
        for month in range(1, 13):
            day = date(2026, month, 28)
            data = _panchang(
                day, time="12:00", latitude=latitude, longitude=longitude, timezone=timezone
            )
            starts = datetime.fromisoformat(data["current"]["as_of_iso"])
            sunrise = datetime.fromisoformat(f"{day}T{data['sunrise']}").replace(
                tzinfo=starts.tzinfo
            )
            assert timedelta(hours=3) < starts - sunrise < timedelta(hours=9), (longitude, day)
            assert not data["current"]["before_sunrise"]
            # At noon the current tithi is one the day's own list contains.
            listed = {t["number"] for t in data["tithi_list"]}
            assert data["current"]["tithi"]["number"] in listed, (longitude, day)


def test_polar_night_is_a_clear_error():
    try:
        _panchang("2026-12-25", latitude=69.65, longitude=18.95, timezone=1)
    except HTTPException as error:
        assert error.status_code == 422
        assert re.search("does not rise", error.detail)
    else:
        raise AssertionError("expected an error")


if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"  ✓ {test.__name__}")
    print(f"✅ {len(tests)} almanac tests passed")
