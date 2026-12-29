"""Generic grid-search solver template.

Puzzle shape: one or more hidden targets on a W x H grid; a probe
at (x, y) returns the Manhattan distance to the nearest target,
possibly with noise (off by one with some probability), and a
special marker when probing exactly on a target. Keep a posterior
over all target sets, probe where expected information gain is
highest, submit the most likely set once confident.
"""
import itertools
import math


def all_target_sets(width, height, targets):
    cells = [(x, y) for x in range(1, width + 1)
             for y in range(1, height + 1)]
    return list(itertools.combinations(cells, targets))


def nearest_distance(target_set, probe):
    return min(abs(x - probe[0]) + abs(y - probe[1])
               for x, y in target_set)


def likelihood(observed, true_distance, noise=0.1):
    """P(observed | true) with off-by-one noise; observed None
    means the probe hit a target exactly."""
    if observed is None:
        return 1.0 if true_distance == 0 else 0.0
    if true_distance == 0:
        return 0.0
    if observed == true_distance:
        return 1 - 2 * noise
    if abs(observed - true_distance) == 1:
        return noise
    return 0.0


def update(posterior, target_sets, probe, observed, noise=0.1):
    weights = [p * likelihood(observed,
                              nearest_distance(ts, probe), noise)
               for p, ts in zip(posterior, target_sets)]
    total = sum(weights)
    if total == 0:
        raise ValueError("no target set fits the readings; "
                         "recheck the noise model")
    return [w / total for w in weights]


def best(posterior, target_sets):
    i = max(range(len(posterior)), key=lambda i: posterior[i])
    return target_sets[i], posterior[i]
