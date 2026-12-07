# SPDX-License-Identifier: AGPL-3.0-only
"""Weighted closing rule for PAM segments (app/pam/consensus.py), pure parts."""
import os
import re

import pytest

from app.pam.consensus import (EXPERIENCE_K_DEFAULT, WEIGHTED_THRESHOLD_DEFAULT,
                               closing_decision, grade_votes, majority_decision,
                               verifier_weight)

MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                         '0012_weighted_consensus.sql')


def test_defaults_match_the_trigger():
    sql = open(MIGRATION, encoding='utf-8').read()
    th = re.search(r'c_threshold_default CONSTANT numeric := ([0-9.]+);', sql).group(1)
    k = re.search(r'c_k_default CONSTANT numeric := ([0-9.]+);', sql).group(1)
    assert float(th) == WEIGHTED_THRESHOLD_DEFAULT == 1.49
    assert float(k) == EXPERIENCE_K_DEFAULT == 10


def test_settings_ranges_match_the_trigger():
    from app.pam import pam_settings as ps
    sql = open(MIGRATION, encoding='utf-8').read()
    assert 'BETWEEN 1.0 AND 3.0' in sql and ps.SETTINGS[ps.THRESHOLD_KEY][1:] == (1.0, 3.0)
    assert 'BETWEEN 0 AND 100' in sql and ps.SETTINGS[ps.EXPERIENCE_K_KEY][1:] == (0.0, 100.0)


def test_verifier_weight():
    assert verifier_weight(0, 0) == 0.0
    assert verifier_weight(10, 10) == pytest.approx(0.5)
    assert verifier_weight(10, 10, k=0) == 1.0


@pytest.mark.parametrize('votes,expected', [
    ({}, None), ({1: 1}, None), ({1: 1, 2: 1}, 1), ({1: 0, 2: 0}, 0),
    ({1: 1, 2: 0}, None), ({1: 1, 2: 1, 3: 0}, 1), ({1: 0, 2: 0, 3: 1}, 0),
    ({1: 1, 2: 1, 3: 0, 4: 0}, None),
])
def test_majority_decision(votes, expected):
    assert majority_decision(votes) == expected


def test_closing_decision_weighted():
    w = {1: 0.5, 2: 0.5, 3: 0.5, 8: 0.98, 9: 0.98}.get
    assert closing_decision({1: 1, 2: 1}, w) is None              # two newcomers
    assert closing_decision({1: 1, 2: 1, 3: 1}, w) == 1           # three newcomers
    assert closing_decision({8: 0, 9: 0}, w) == 0                 # two experts reject
    assert closing_decision({8: 1, 1: 1}, w) is None              # 1.48 < 1.49
    assert closing_decision({8: 1, 9: 1, 1: 0}, w) is None        # 1.96 - 0.5 = 1.46
    assert closing_decision({1: 1, 2: 1}, None) == 1              # no weights: majority
    assert closing_decision({1: 1, 2: 1}, w, closed=True) == 1    # closed: majority only
    assert closing_decision({1: 1, 2: 1}, w, threshold=1.0) == 1


def test_weighted_never_flips_the_majority_side():
    w = {1: 0.0, 2: 0.0, 9: 0.99}.get
    # Heads say yes (2 of 3), the expert says no: wait, never close on "no".
    assert closing_decision({1: 1, 2: 1, 9: 0}, w, threshold=1.0) is None


def test_grade_votes():
    segs = [
        (7, {1: 1, 2: 1, 3: 0}),     # 1: others 1 yes 1 no -> tie; 3: others yes -> wrong
        (7, {1: 1, 2: 1, 4: 1}),     # all agree
        (7, {5: 1}),                 # alone: nothing
        (8, {1: 0, 2: 0, 3: 0}),
    ]
    g = grade_votes(segs)
    assert g[(3, 7)] == (1, 0)
    assert g[(1, 7)] == (1, 1)       # only the unanimous segment graded
    assert g[(4, 7)] == (1, 1)
    assert g[(1, 8)] == (2 - 1, 1)
    assert (5, 7) not in g


def test_settings_parse():
    from app.pam import pam_settings as ps
    assert ps.parse(ps.THRESHOLD_KEY, '1,49') == 1.49
    assert ps.parse(ps.THRESHOLD_KEY, '0.9') is None
    assert ps.parse(ps.EXPERIENCE_K_KEY, 'x') is None
    assert ps.fallback(ps.THRESHOLD_KEY) == 1.49


def test_display_status_of_a_waiting_segment():
    from app.pam.utils import _verification_display_status as st
    assert st(None, 2, 2, 'pending') == 'single_confirmed'
    assert st(None, 2, 0, 'pending') == 'single_rejected'
    assert st(None, 3, 2, 'completed') == 'consensus_confirmed'
    assert st(None, 2, 2) == 'consensus_confirmed'                # legacy callers
    assert st(1, 2, 2, 'pending') == 'consensus_confirmed'        # dvm wins
