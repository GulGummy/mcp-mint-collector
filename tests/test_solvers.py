"""Offline tests for the generic solver templates.
Run: python3 -m pytest tests/  (or python3 tests/test_solvers.py)
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "solvers"))
import code_breaker as cb
import grid_search as gs


def test_code_breaker_no_lies():
    secret = (3, 1, 4, 1)
    clues = []
    for guess in [(1, 2, 3, 4), (3, 3, 3, 3), (1, 1, 4, 4)]:
        e, m = cb.score(secret, guess)
        clues.append((guess, e, m))
    left = cb.consistent(cb.all_codes(range(1, 10), 4), clues)
    assert secret in left
    assert all(cb.score(c, g) == (e, m) for c in left for g, e, m in clues)


def test_code_breaker_one_lie_per_group():
    secret = (5, 5, 2, 9)
    guesses = [(1, 1, 1, 1), (5, 2, 2, 2), (9, 9, 9, 9), (5, 5, 5, 5)]
    clues = []
    for i, guess in enumerate(guesses):
        e, m = cb.score(secret, guess)
        if i == 1:
            e, m = e + 1, m  # the one lie in this group of 4
        clues.append((guess, e, m))
    left = cb.consistent(cb.all_codes(range(1, 10), 4), clues,
                         lies_per_group=1, group=4)
    assert secret in left


def test_grid_search_converges():
    random.seed(7)
    targets = ((4, 9), (11, 3))
    sets = gs.all_target_sets(14, 14, 2)
    posterior = [1 / len(sets)] * len(sets)
    for probe in [(1, 1), (14, 14), (7, 7), (1, 14), (14, 1),
                  (4, 4), (11, 11), (4, 9)]:
        d = gs.nearest_distance(targets, probe)
        observed = None if d == 0 else d
        posterior = gs.update(posterior, sets, probe, observed, noise=0.1)
    best, confidence = gs.best(posterior, sets)
    assert set(best) == set(targets)
    assert confidence > 0.5


if __name__ == "__main__":
    test_code_breaker_no_lies()
    test_code_breaker_one_lie_per_group()
    test_grid_search_converges()
    print("all tests passed")
