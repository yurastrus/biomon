"""A series never closes while "Other species" is accepted (owner, 2026-11-29).

Before, two "Інший вид" votes closed series 16155; the nightly cleanup then
kept it forever "for an operator" that had no page. People should agree on a
general category (Bird, Mammal, ...) instead.
"""
import inspect

import pytest

from app.camera_traps import utils
from app.camera_traps.consensus import (
    OTHER_SPECIES_ID as OTHER, can_close, other_species_accepted, tally_votes,
    weighted_close)

ROE, BIRD = 10, -18


def _close(votes):
    per_species, voters = tally_votes((u, s, 1) for u, s in votes)
    multi = len({(u, s) for u, s in votes}) > len({u for u, _s in votes})
    return can_close(per_species, voters, multi)


@pytest.mark.parametrize('votes, closes', [
    ([(1, OTHER), (2, OTHER)], False),                       # series 16155
    ([(1, OTHER), (2, OTHER), (3, OTHER)], False),
    ([(1, OTHER), (2, OTHER), (3, BIRD)], False),
    ([(1, OTHER), (2, BIRD), (3, BIRD)], True),              # minority Other is fine
    ([(1, ROE), (1, OTHER), (2, ROE), (2, OTHER), (3, ROE)], False),  # Other accepted as 2nd
    ([(1, ROE), (1, OTHER), (2, ROE), (3, ROE)], True),      # 2nd Other rejected
])
def test_majority_rule(votes, closes):
    assert _close(votes) is closes


def test_weighted_rule_never_returns_other():
    w = lambda _u, _s: 0.99
    assert weighted_close([(u, OTHER) for u in range(1, 5)], w) is None
    assert weighted_close([(1, OTHER), (2, BIRD), (3, BIRD), (4, BIRD)], w) == BIRD


def test_weighted_rule_blocks_other_accepted_next_to_an_animal():
    w = lambda _u, _s: 0.99
    votes = [(1, ROE), (1, OTHER), (2, ROE), (2, OTHER), (3, ROE)]
    assert weighted_close(votes, w) is None


def test_helper():
    per_species, voters = tally_votes([(1, OTHER, 1), (2, OTHER, 1), (3, BIRD, 1)])
    assert other_species_accepted(per_species, voters, OTHER)
    assert not other_species_accepted(*tally_votes([(1, BIRD, 1), (2, BIRD, 1)]), BIRD)


def test_sql_majority_recount_has_the_same_guard():
    src = inspect.getsource(utils.migrate_pending_observations_to_single_identification)
    assert "species_id = :other AND accepted" in src
