"""Generic code-breaker solver template.

Puzzle shape: hidden code of length L over an alphabet; a probe
returns (exact, misplaced) counts. Some clue groups may contain a
known number of lies. Enumerate all codes, keep those consistent
with every clue under the lie model, probe the candidate that
splits the remaining set best.
"""
import itertools


def score(code, guess):
    exact = sum(a == b for a, b in zip(code, guess))
    rest_code = [a for a, b in zip(code, guess) if a != b]
    rest_guess = [b for a, b in zip(code, guess) if a != b]
    misplaced = 0
    for g in rest_guess:
        if g in rest_code:
            rest_code.remove(g)
            misplaced += 1
    return exact, misplaced


def consistent(codes, clues, lies_per_group=0, group=4):
    """clues: list of (guess, exact, misplaced). Keep codes whose
    mismatched clues per consecutive group == lies_per_group
    (or <= lies_per_group while a group is incomplete)."""
    out = []
    for code in codes:
        ok = True
        for i in range(0, len(clues), group):
            chunk = clues[i:i + group]
            bad = sum(score(code, g) != (e, m) for g, e, m in chunk)
            if len(chunk) == group:
                if bad != lies_per_group:
                    ok = False
                    break
            elif bad > lies_per_group:
                ok = False
                break
        if ok:
            out.append(code)
    return out


def all_codes(alphabet, length):
    return list(itertools.product(alphabet, repeat=length))
