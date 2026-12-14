"""The plausibility gates, against the end-of-semester shapes that tripped them.

Both regressions are from 2026-12-09, when every Publish run failed for a day although
nothing upstream was wrong: cee's ICS dropped its seven oldest, already-held seminars,
and materials lost its one past event with a real title, leaving the untitled spring
series as nearly the whole feed. On 2026-12-13 orfe followed: four fall seminars and
nothing posted for spring, under a floor of five. citp's floor of five was lowered the
same day, before it could trip.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from tests.support import FIXTURES
from upcoming.build import build_from_file
from upcoming.validate import gate_count_floor, gate_diff_threshold, gate_placeholder_rate

NOW = datetime(2026, 12, 9, 9, 13, tzinfo=UTC)


@dataclass(frozen=True)
class Stub:
    """Just the fields the gates read."""

    id: str
    title_is_placeholder: bool = False
    starts_at: str = "2027-01-01T00:00:00Z"


def record(uid: str, starts_at: str) -> dict[str, str]:
    return {"id": uid, "startsAt": starts_at}


# cee as published on 2026-11-16: seven events held before 2026-12-09, six after the
# first of them still listed upstream.
PAST = [record(f"past-{i}", f"2026-10-{20 + i}T16:30:00Z") for i in range(7)]
STILL_LISTED = [record(f"listed-{i}", f"2026-12-{10 + i}T17:30:00Z") for i in range(6)]


def test_events_that_already_happened_may_leave_the_feed(registry) -> None:
    """The cee regression: seven past events aging out is not a truncated response."""
    events = [Stub(r["id"]) for r in STILL_LISTED]
    result = gate_diff_threshold(events, registry.by_slug("cee"), PAST + STILL_LISTED, now=NOW)
    assert result.result == "pass", result.detail


def test_upcoming_events_vanishing_still_fails(registry) -> None:
    """Truncation is what the gate is for, and ignoring the past must not blunt it."""
    events = [Stub(STILL_LISTED[0]["id"])]
    result = gate_diff_threshold(events, registry.by_slug("cee"), PAST + STILL_LISTED, now=NOW)
    assert result.result == "fail"
    assert "5 of 6 upcoming events disappeared" in result.detail


def test_an_event_starting_exactly_now_still_counts_as_upcoming(registry) -> None:
    previous = [record(f"e{i}", "2026-12-09T09:13:00Z") for i in range(4)]
    result = gate_diff_threshold([], registry.by_slug("cee"), previous, now=NOW)
    assert result.result == "fail"


def test_an_unreadable_start_counts_as_upcoming(registry) -> None:
    """A record whose time cannot be read is not evidence that it is over."""
    previous = [record(f"e{i}", "not a time") for i in range(4)]
    result = gate_diff_threshold([], registry.by_slug("cee"), previous, now=NOW)
    assert result.result == "fail"


def test_the_build_hands_its_clock_to_the_gate(registry) -> None:
    """End to end: a real feed builds when only already-held events left it.

    The fixture's one event starts 2026-10-02; the seven it replaced were held in August.
    Without the clock the build reads that as 7 of 8 events vanishing and fails.
    """
    feed = FIXTURES / "feeds" / "cee" / "feed.ics"
    source = registry.by_slug("cee")
    kept = build_from_file(feed, source).events[0]
    previous = [record(f"aug-{i}", f"2026-08-{10 + i}T16:00:00Z") for i in range(7)]
    previous.append(record(kept.id, kept.starts_at))
    september = datetime(2026, 9, 1, tzinfo=UTC)

    assert build_from_file(feed, source, previous=previous, now=september).status == "ok"
    assert build_from_file(feed, source, previous=previous).status == "failed"


def test_materials_tolerates_an_untitled_spring_series(registry) -> None:
    """The materials regression: 14 of 16 synthesized once its titled event had passed."""
    events = [Stub(f"t{i}", title_is_placeholder=True) for i in range(14)]
    events += [Stub("symposium"), Stub("hyperuniformity")]
    result = gate_placeholder_rate(events, registry.by_slug("materials"))
    assert result.result == "pass", result.detail


def test_materials_still_alerts_when_every_title_is_synthesized(registry) -> None:
    """The band is wide, not open: losing the symposium's real title too should alert."""
    events = [Stub(f"t{i}", title_is_placeholder=True) for i in range(16)]
    result = gate_placeholder_rate(events, registry.by_slug("materials"))
    assert result.result == "fail"


def test_orfe_tolerates_a_break_with_four_fall_seminars_left(registry) -> None:
    """The orfe regression: upstream listed 4 held seminars and no spring ones yet."""
    events = [Stub(f"fall-{i}", starts_at=f"2026-12-0{i + 1}T21:30:00Z") for i in range(4)]
    result = gate_count_floor(events, registry.by_slug("orfe"))
    assert result.result == "pass", result.detail


def test_orfe_still_alerts_when_its_feed_empties(registry) -> None:
    """The floor is lowered, not removed: an empty orfe feed is still an outage."""
    assert gate_count_floor([], registry.by_slug("orfe")).result == "fail"


def test_citp_tolerates_a_break_with_few_events_left(registry) -> None:
    """citp shares orfe's floor of five, so the same thin calendar would trip it."""
    events = [Stub(f"left-{i}") for i in range(2)]
    assert gate_count_floor(events, registry.by_slug("citp")).result == "pass"
    assert gate_count_floor([], registry.by_slug("citp")).result == "fail"
