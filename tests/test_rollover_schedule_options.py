"""Tests for the instructor's rollover schedule choices (sponsor feedback):
which days the class meets, so holiday warnings only fire on real class
days, and which breaks the class meets through (some graduate programs
don't take Fall/Spring Break)."""

import datetime as dt

import pytest

from chalk.rollover.meeting_days import (
    class_dates_in_week,
    format_meeting_days,
    meeting_days_changed_flag,
    parse_meeting_days,
    usual_row_weekday,
    with_meeting_days,
)
from chalk.rollover.preview import roll_over_course
from tests.test_rollover_preview import CALENDARS, _is6640_ten_week_course, _with_university_dates
from tests.test_rollover_season_change import CALENDARS as SEASON_CALENDARS
from tests.test_rollover_season_change import _course

MON, TUE, WED, THU, FRI = range(5)


# ---- parsing meeting patterns ----------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("MW 10:45-12:05", (MON, WED)),
        ("TR 2:00 PM", (TUE, THU)),
        ("TTh 9:10-10:30", (TUE, THU)),
        ("MWF", (MON, WED, FRI)),
        ("Tuesdays and Thursdays, 6-9pm", (TUE, THU)),
        ("Mon/Wed", (MON, WED)),
        ("Wednesday evenings", (WED,)),
        ("Online async", ()),
        ("", ()),
        ("TBA, Room WEB 1230", ()),
    ],
)
def test_parse_meeting_days(pattern, expected):
    assert parse_meeting_days(pattern) == expected


def test_format_meeting_days():
    assert format_meeting_days((THU, TUE)) == "Tue/Thu"


def test_class_dates_in_week_use_the_meeting_days_of_that_week():
    week_start = dt.date(2027, 8, 30)  # a Monday

    assert class_dates_in_week(week_start, (TUE, THU)) == [dt.date(2027, 8, 31), dt.date(2027, 9, 2)]
    assert class_dates_in_week(week_start, ()) == [week_start]


def test_meeting_days_changed_flag_only_when_the_syllabus_named_other_days():
    assert meeting_days_changed_flag("MW 10:45", (TUE, THU)) is not None
    assert meeting_days_changed_flag("MW 10:45", (MON, WED)) is None
    assert meeting_days_changed_flag("Online async", (TUE, THU)) is None
    assert meeting_days_changed_flag("MW 10:45", ()) is None


# ---- meeting days narrow the holiday warnings -----------------------------------


def _flags_by_week(preview) -> dict[int, list[str]]:
    return {c.week_number: c.flags for c in preview.week_changes if c.week_number is not None}


def test_without_meeting_days_a_monday_holiday_is_flagged_from_the_week_start():
    # Week 3 of Fall 2027 starts Mon Sep 6 — Labor Day.
    _, preview = roll_over_course(_is6640_ten_week_course(), target_term="Fall 2027", calendars=CALENDARS)

    assert any("Labor Day" in flag for flag in _flags_by_week(preview)[3])


def test_a_tue_thu_class_is_not_warned_about_a_monday_holiday():
    _, preview = roll_over_course(
        _is6640_ten_week_course(), target_term="Fall 2027", calendars=CALENDARS, meeting_days=(TUE, THU)
    )

    assert _flags_by_week(preview)[3] == []


def test_a_mon_wed_class_is_warned_about_a_monday_holiday():
    _, preview = roll_over_course(
        _is6640_ten_week_course(), target_term="Fall 2027", calendars=CALENDARS, meeting_days=(MON, WED)
    )

    assert any("Labor Day 2027 is Sep 6" in flag for flag in _flags_by_week(preview)[3])


def test_a_break_covering_a_thursday_class_mid_week_moves_the_week():
    # Week 8 starts Mon Oct 11; Fall Break 2027 runs Sat Oct 9 – Sun Oct 17,
    # so it covers the Thursday class and Week 8 moves past it.
    _, preview = roll_over_course(
        _is6640_ten_week_course(), target_term="Fall 2027", calendars=CALENDARS, meeting_days=(THU,)
    )

    assert any("covers Week 8's class days, so Week 8 and the weeks after it move a week later" in flag for flag in preview.general_flags)
    assert not any("Fall Break" in flag for flags in _flags_by_week(preview).values() for flag in flags)


def test_thanksgiving_is_caught_for_a_tue_thu_class_even_though_the_week_starts_monday():
    fall_course = _course(term="Fall 2026", term_start=dt.date(2026, 8, 24), weeks_count=16, breaks=[])

    # Meeting through Fall Break, so the weeks stay where they are.
    through = frozenset({"Fall Break"})
    _, without_days = roll_over_course(
        fall_course, target_term="Fall 2027", calendars=SEASON_CALENDARS, breaks_not_observed=through
    )
    _, tue_thu = roll_over_course(
        fall_course,
        target_term="Fall 2027",
        calendars=SEASON_CALENDARS,
        meeting_days=(TUE, THU),  # Tuesday still meets, so the week stays and is flagged
        breaks_not_observed=through,
    )

    # Week 14 starts Mon Nov 22, 2027; Thanksgiving Break is Thu Nov 25 – Sun Nov 28.
    assert not any("Thanksgiving" in flag for flag in _flags_by_week(without_days)[14])
    assert any("Thanksgiving" in flag for flag in _flags_by_week(tue_thu)[14])


def test_picking_days_that_differ_from_the_syllabus_adds_a_reminder():
    course = _is6640_ten_week_course()
    course = course.model_copy(
        update={"course": course.course.model_copy(update={"meeting_pattern": "MW 9:00"})}
    )

    _, preview = roll_over_course(
        course, target_term="Fall 2027", calendars=CALENDARS, meeting_days=(TUE, THU)
    )

    assert any("Tue/Thu" in flag and "MW 9:00" in flag for flag in preview.general_flags)


# ---- breaks the class meets through ---------------------------------------------


def test_a_break_not_observed_is_dropped_from_the_schedule_and_not_flagged():
    new_course_data, preview = roll_over_course(
        _is6640_ten_week_course(),
        target_term="Fall 2027",
        calendars=CALENDARS,
        breaks_not_observed=frozenset({"Fall Break"}),
    )

    assert [week for week in new_course_data.weeks if week.is_break] == []
    assert all("Fall Break" not in flag for flag in _flags_by_week(preview)[8])
    assert any(
        "meets through Fall Break" in flag and "Removed from the schedule: Fall Break" in flag
        for flag in preview.general_flags
    )


def test_single_day_holidays_are_still_flagged_when_a_break_is_not_observed():
    _, preview = roll_over_course(
        _is6640_ten_week_course(),
        target_term="Fall 2027",
        calendars=CALENDARS,
        breaks_not_observed=frozenset({"Fall Break"}),
    )

    assert any("Labor Day" in flag for flag in _flags_by_week(preview)[3])


def test_university_dates_still_list_a_break_the_class_meets_through():
    new_course_data, _ = roll_over_course(
        _with_university_dates(_is6640_ten_week_course()),
        target_term="Fall 2027",
        calendars=CALENDARS,
        breaks_not_observed=frozenset({"Fall Break"}),
    )

    fall_break = next(d for d in new_course_data.university_dates if d.event == "Fall Break")
    assert (fall_break.date_start, fall_break.date_end) == (dt.date(2027, 10, 9), dt.date(2027, 10, 17))


def test_season_change_only_adds_the_breaks_the_class_observes():
    spring_course = _course(
        term="Spring 2027",
        term_start=dt.date(2027, 1, 11),
        weeks_count=16,
        breaks=[("Spring Break", dt.date(2027, 3, 6), dt.date(2027, 3, 14))],
    )

    new_course_data, _ = roll_over_course(
        spring_course,
        target_term="Fall 2027",
        calendars=SEASON_CALENDARS,
        breaks_not_observed=frozenset({"Fall Break"}),
    )

    assert [week.label for week in new_course_data.weeks if week.is_break] == [
        "Thanksgiving Break (11/25 - 11/28)"
    ]


# ---- a once-a-week class is dated on its meeting day (Nov 9 UAT) ---------------


def _new_dates(course, **kwargs) -> dict[int, dt.date]:
    new_course, _ = roll_over_course(course, target_term="Fall 2027", calendars=CALENDARS, **kwargs)
    return {week.week_number: week.date for week in new_course.weeks if not week.is_break}


def test_a_wednesday_class_with_a_row_per_week_is_dated_on_wednesdays():
    # Fall 2027 starts Mon Aug 23; Dave's Wednesday class had Week 1 on that Monday.
    dates = _new_dates(_is6640_ten_week_course(), meeting_days=(WED,))

    assert dates[1] == dt.date(2027, 8, 25)
    assert dates[10] == dt.date(2027, 11, 3)  # Weeks 8-10 a week later, past Fall Break
    assert all(day.weekday() == WED for day in dates.values())


def test_added_weeks_are_dated_on_the_meeting_day_too():
    dates = _new_dates(_is6640_ten_week_course(), meeting_days=(WED,), target_duration_weeks=12)

    assert dates[11] == dt.date(2027, 11, 10)
    assert dates[12] == dt.date(2027, 11, 17)


def test_a_row_per_week_with_two_meeting_days_is_dated_on_the_first_one():
    dates = _new_dates(_is6640_ten_week_course(), meeting_days=(TUE, THU))

    assert dates[1] == dt.date(2027, 8, 24)


def test_without_meeting_days_a_row_per_week_stays_on_the_week_start():
    dates = _new_dates(_is6640_ten_week_course())

    assert dates[1] == dt.date(2027, 8, 23)


def test_the_new_label_carries_the_meeting_day_date():
    new_course, _ = roll_over_course(
        _is6640_ten_week_course(), target_term="Fall 2027", calendars=CALENDARS, meeting_days=(WED,)
    )

    assert new_course.weeks[0].label == "Week 1 (8/25)"


def test_the_usual_row_weekday_guesses_the_class_day():
    course = _is6640_ten_week_course()  # rows on Mondays
    wednesdays = [
        week.model_copy(update={"date": week.date + dt.timedelta(days=2)}) if not week.is_break else week
        for week in course.weeks
    ]

    assert usual_row_weekday(course.weeks) == (MON,)
    assert usual_row_weekday(wednesdays) == (WED,)
    assert usual_row_weekday([]) == ()


def test_the_usual_row_weekday_is_empty_when_the_rows_disagree():
    weeks = [
        week.model_copy(update={"date": week.date + dt.timedelta(days=week.week_number % 3)})
        for week in _is6640_ten_week_course().weeks
        if not week.is_break
    ]

    assert usual_row_weekday(weeks) == ()


# ---- Class time follows the days picked (Dec 9 UAT) ---------------------------------


@pytest.mark.parametrize(
    ("pattern", "days", "expected"),
    [
        # Dave: Thursday last term, Wednesday this term; only the time is left to check.
        ("Thursday 6:00 - 10:00 pm (start 10/1)", (2,), "Wednesday 6:00 - 10:00 pm (start 10/1)"),
        ("Tuesdays 5PM - 6PM", (0, 2), "Mondays and Wednesdays 5PM - 6PM"),
        ("Tues & Thurs 9:10-10:30", (0, 2, 4), "Mon, Wed and Fri 9:10-10:30"),
        ("Tue/Thu 9:10-10:30", (0, 2), "Mon/Wed 9:10-10:30"),
        ("MW 10:45-12:05", (1, 3), "TR 10:45-12:05"),
        ("", (2,), "Wednesday"),  # no time yet: the instructor adds it
        ("6:00 - 8:45 pm", (2,), "Wednesday 6:00 - 8:45 pm"),
        ("Thursday 6:00 - 10:00 pm", (), "Thursday 6:00 - 10:00 pm"),  # no days picked: unchanged
    ],
)
def test_the_class_time_takes_the_days_picked(pattern, days, expected):
    assert with_meeting_days(pattern, days) == expected
