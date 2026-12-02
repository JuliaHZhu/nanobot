"""Tests for append-only strategy effectiveness."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from nanobot.strategy import StrategyStore


@pytest.fixture()
def store(tmp_path: Path) -> StrategyStore:
    return StrategyStore(tmp_path)


def test_raw_rate_treats_two_of_two_as_certain() -> None:
    from nanobot.strategy import Effectiveness

    lucky = Effectiveness(strategy="lucky", wins=2, losses=0)
    proven = Effectiveness(strategy="proven", wins=90, losses=10)

    assert lucky.rate == 1.0
    # ...but the lower bound does not: two tries cannot outrank a hundred.
    assert lucky.lower_bound < proven.lower_bound


def test_lower_bound_of_no_attempts_is_zero(store: StrategyStore) -> None:
    assert store.effectiveness("never-tried").lower_bound == 0.0
    assert store.effectiveness("never-tried").verdict == "untested"


def test_record_and_count(store: StrategyStore) -> None:
    store.record("map-first", "win")
    store.record("map-first", "win")
    store.record("map-first", "loss")

    effectiveness = store.effectiveness("map-first")
    assert (effectiveness.wins, effectiveness.losses) == (2, 1)
    assert effectiveness.attempts == 3
    assert abs(effectiveness.rate - 2 / 3) < 1e-9


def test_invalid_outcome_is_refused(store: StrategyStore) -> None:
    with pytest.raises(ValueError, match="outcome must be one of"):
        store.record("x", "maybe")
    with pytest.raises(ValueError, match="strategy name is required"):
        store.record("  ", "win")


def test_ranking_prefers_proven_over_lucky(store: StrategyStore) -> None:
    store.record("lucky", "win")
    store.record("lucky", "win")
    for _ in range(9):
        store.record("proven", "win")
    store.record("proven", "loss")

    ranked = store.ranking()

    assert [item.strategy for item in ranked][0] == "proven"


def test_losing_streak_becomes_avoided(store: StrategyStore) -> None:
    for _ in range(6):
        store.record("concept-first", "loss")

    assert [item.strategy for item in store.avoided()] == ["concept-first"]
    assert store.effectiveness("concept-first").verdict == "avoid"


def test_strong_record_is_pick(store: StrategyStore) -> None:
    for _ in range(10):
        store.record("checklist-first", "win")

    assert store.effectiveness("checklist-first").verdict == "pick"


def test_log_is_append_only(store: StrategyStore) -> None:
    attempt = store.record("x", "win", context="first try")

    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(store.path) as connection:
            connection.execute("UPDATE attempts SET outcome = 'loss' WHERE id = ?", (attempt.id,))

    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(store.path) as connection:
            connection.execute("DELETE FROM attempts WHERE id = ?", (attempt.id,))

    assert store.effectiveness("x").wins == 1


def test_context_is_kept_for_replay(store: StrategyStore) -> None:
    store.record("map-first", "win", context="2026-11 投稿：先画概念图，选刊很顺")

    attempts = store.attempts("map-first")
    assert attempts[0].context.startswith("2026-11")


def test_effectiveness_dict_is_reportable(store: StrategyStore) -> None:
    store.record("x", "win")
    store.record("x", "loss")

    payload = store.effectiveness("x").as_dict()

    assert payload["strategy"] == "x"
    assert payload["attempts"] == 2
    assert 0.0 <= payload["lower_bound"] <= payload["upper_bound"] <= 1.0
    assert payload["verdict"] in {"pick", "neutral", "avoid"}
