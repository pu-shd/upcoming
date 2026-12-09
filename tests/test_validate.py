"""The plausibility gates, against the end-of-semester shapes that tripped them.

From 2026-12-09, when every Publish run failed for a day although nothing upstream was
wrong: cee's ICS dropped its seven oldest, already-held seminars.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from tests.support import FIXTURES
from upcoming.build import build_from_file
from upcoming.validate import gate_diff_threshold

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
