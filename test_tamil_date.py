#!/usr/bin/env python3
"""
Unit tests for the Tamil calendar date (tamil_month / tamil_day). No server needed.
"""

from datetime import date, timedelta

from app import TAMIL_MONTHS, PanchangRequest, compute_panchang, get_tamil_date

CHENNAI = (13.0827, 80.2707, 5.5)
NEW_YORK = (40.7128, -74.0060, -5.0)

# Day 1 of each month as printed in published Tamil calendars for 2026.
PUBLISHED_MONTH_STARTS = {
    "Thai": date(2026, 1, 14),
    "Maasi": date(2026, 2, 13),
    "Panguni": date(2026, 3, 15),
    "Chithirai": date(2026, 4, 14),
    "Vaikasi": date(2026, 5, 15),
    "Aani": date(2026, 6, 15),
    "Aadi": date(2026, 7, 17),
    "Aavani": date(2026, 8, 17),
    "Purattasi": date(2026, 9, 17),
    "Aippasi": date(2026, 10, 18),
    "Karthigai": date(2026, 11, 17),
    "Margazhi": date(2026, 12, 16),
}


def test_reported_date():
    """23 Dec 2026 is Margazhi 8 (was a day behind: the sankranti fell after sunrise)."""
    panchang = compute_panchang(
        PanchangRequest(date="2026-12-23", latitude=13.0827, longitude=80.2707, timezone=5.5)
    )
    assert (panchang["tamil_month"], panchang["tamil_day"]) == ("Margazhi", 8)
    # Sunrise values are not affected by the sunset rule
    assert panchang["lagnam"]["sidereal_longitude"] == 246.96


def test_month_starts_match_published_calendar():
    for month, start in PUBLISHED_MONTH_STARTS.items():
        assert get_tamil_date(start, *CHENNAI) == (month, 1), month
        previous_month, last_day = get_tamil_date(start - timedelta(days=1), *CHENNAI)
        assert previous_month == TAMIL_MONTHS[TAMIL_MONTHS.index(month) - 1], month
        assert 29 <= last_day <= 32, month


def test_sankranti_just_after_sunset_starts_next_day():
    """14 Mar 2025: sankranti at 18:50, sunset at 18:19, so Panguni 1 is the 15th."""
    assert get_tamil_date(date(2025, 3, 14), *CHENNAI)[0] == "Maasi"
    assert get_tamil_date(date(2025, 3, 15), *CHENNAI) == ("Panguni", 1)


def test_days_are_consecutive():
    """Every day is the previous day + 1, or day 1 of the following month."""
    for location in (CHENNAI, NEW_YORK):
        day = date(2026, 1, 1)
        month, number = get_tamil_date(day, *location)
        for _ in range(730):
            day += timedelta(days=1)
            next_month, next_number = get_tamil_date(day, *location)
            if next_month == month:
                assert next_number == number + 1, day
            else:
                assert next_month == TAMIL_MONTHS[(TAMIL_MONTHS.index(month) + 1) % 12], day
                assert next_number == 1, day
                assert 29 <= number <= 32, day
            month, number = next_month, next_number


def test_polar_location():
    """Places without a sunset that day still get a date."""
    assert get_tamil_date(date(2026, 12, 23), 78.22, 15.65, 1.0)[0] == "Margazhi"


if __name__ == "__main__":
    test_reported_date()
    test_month_starts_match_published_calendar()
    test_sankranti_just_after_sunset_starts_next_day()
    test_days_are_consecutive()
    test_polar_location()
    print("All Tamil date tests passed")
