"""Pure slot-selection rules for one agent in one shift. No DB, no I/O.

Rules (agreed):
  1. Fill slots in a fixed order, never reusing a call:
       complaint -> long_duration -> random
  2. Complaint slot: a complaint call, picked randomly (seeded) if several.
  3. Long slot: highest duration_ratio strictly above 1.0 among the remaining calls.
     (A call that is both complaint and long takes the complaint slot.)
  4. Random slot: a random call from the remaining ones.
  5. Any empty complaint/long slot is backfilled with a random remaining call,
     labelled `random_backfill`.
  6. With fewer than 3 calls, every call is selected.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass

SLOT_COMPLAINT = "complaint"
SLOT_LONG_DURATION = "long_duration"
SLOT_RANDOM = "random"
SLOT_RANDOM_BACKFILL = "random_backfill"

LONG_RATIO_THRESHOLD = 1.0


@dataclass(frozen=True)
class CallCandidate:
    call_id: int
    is_complaint: bool
    duration_ratio: float | None  # duration / average duration of the call type


@dataclass(frozen=True)
class Pick:
    candidate: CallCandidate
    slot_type: str


def agent_rng(seed: int, agent_id: int) -> random.Random:
    """Reproducible RNG per (run seed, agent): same seed -> same picks."""
    return random.Random(f"{seed}:{agent_id}")


def select_slots(candidates: Sequence[CallCandidate], rng: random.Random) -> list[Pick]:
    # Sorted so the result depends only on the seed, not on query order.
    remaining = sorted(candidates, key=lambda c: c.call_id)
    picks: list[Pick] = []
    empty_slots = 0

    def take(candidate: CallCandidate, slot_type: str) -> None:
        remaining.remove(candidate)
        picks.append(Pick(candidate, slot_type))

    # 1. Complaint slot
    complaints = [c for c in remaining if c.is_complaint]
    if complaints:
        take(rng.choice(complaints), SLOT_COMPLAINT)
    else:
        empty_slots += 1

    # 2. Long-duration slot (ties -> lowest call_id)
    longs = [
        c
        for c in remaining
        if c.duration_ratio is not None and c.duration_ratio > LONG_RATIO_THRESHOLD
    ]
    if longs:
        take(max(longs, key=lambda c: (c.duration_ratio, -c.call_id)), SLOT_LONG_DURATION)
    else:
        empty_slots += 1

    # 3. Random slot
    if remaining:
        take(rng.choice(remaining), SLOT_RANDOM)

    # 4. Backfill empty slots
    for _ in range(empty_slots):
        if not remaining:
            break
        take(rng.choice(remaining), SLOT_RANDOM_BACKFILL)

    return picks