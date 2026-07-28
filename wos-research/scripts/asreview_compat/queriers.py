# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/models/queriers.py
# Adapted: import path adjusted for this package. Logic unchanged.
#
# Used by relevance.py to rerank retrieved records by committee per_doc (Max),
# and to surface committee-disagreement records for LLM re-ranking
# (HybridMaxUncertainty: 95% max + 5% uncertainty, where "uncertainty" maps to
# records nearest the relevance threshold).

import numpy as np
from sklearn.base import BaseEstimator
from sklearn.utils import check_random_state

from asreview_compat.mixin import QueryMixin

__all__ = [
    "Max",
    "HybridMaxRandom",
    "HybridMaxUncertainty",
    "Uncertainty",
    "Random",
    "TopDown",
]


def _random_array(n, random_state=None):
    row_indices = np.arange(n)
    check_random_state(random_state).shuffle(row_indices)
    return row_indices


def _mix_indices(query_idx_1, query_idx_2, mix_probability=0.95, random_state=None):
    query_idx_mix = []
    i = 0
    j = 0

    while i < len(query_idx_1) and j < len(query_idx_2):
        if check_random_state(random_state).rand() < mix_probability:
            query_idx_mix.append(query_idx_1[i])
            i = i + 1
        else:
            query_idx_mix.append(query_idx_2[j])
            j = j + 1

    indexes = np.unique(query_idx_mix, return_index=True)[1]
    return [query_idx_mix[i] for i in sorted(indexes)]


class Random(QueryMixin, BaseEstimator):
    """Random query strategy."""

    name = "random"
    label = "Random"

    def __init__(self, random_state=None):
        self.random_state = random_state

    def query(self, p):
        return _random_array(len(p), random_state=self.random_state)


class TopDown(QueryMixin, BaseEstimator):
    """Top-down query strategy."""

    name = "top_down"
    label = "Top-down"

    def query(self, p):
        return np.arange(len(p))


class Uncertainty(QueryMixin, BaseEstimator):
    """Uncertainty query strategy.

    Choose the most uncertain samples according to the model (i.e. closest to
    0.5 probability). If decision functions are used, the samples closest to
    the decision boundary are chosen (0).
    """

    name = "uncertainty"
    label = "Uncertainty"

    def __init__(self, u: float = None, proba: bool = True):
        self.u = u
        self.proba = proba

    def query(self, p):
        if self.u is None and self.proba:
            u = 0.5
        elif self.u is None and not self.proba:
            u = 0
        else:
            u = self.u

        try:
            return np.argsort(np.abs(p - u), kind="stable")
        except TypeError:
            raise TypeError("Probabilities or decision functions should be provided")


class Max(QueryMixin, BaseEstimator):
    """Maximum query strategy. Choose the most likely samples to be included."""

    name = "max"
    label = "Maximum"

    def query(self, p):
        try:
            return np.argsort(-p, kind="stable")
        except TypeError:
            raise TypeError("Probabilities or decision functions should be provided")


class HybridMaxUncertainty(QueryMixin, BaseEstimator):
    """95% Maximum and 5% Uncertainty query strategy."""

    name = "max_uncertainty"
    label = "Mixed (95% Maximum and 5% Uncertainty)"

    def __init__(self, probability=0.95, u=None, proba=None, random_state=None):
        self.probability = probability
        self.u = u
        self.proba = proba
        self.random_state = random_state

    def query(self, p):
        return _mix_indices(
            Max().query(p),
            Uncertainty(u=self.u, proba=self.proba).query(p),
            self.probability,
            self.random_state,
        )


class HybridMaxRandom(QueryMixin, BaseEstimator):
    """95% Maximum and 5% Random query strategy."""

    name = "max_random"
    label = "Mixed (95% Maximum and 5% Random)"

    def __init__(self, probability=0.95, random_state=None):
        self.probability = probability
        self.random_state = random_state

    def query(self, p):
        return _mix_indices(
            Max().query(p),
            _random_array(len(p), self.random_state),
            self.probability,
            self.random_state,
        )
