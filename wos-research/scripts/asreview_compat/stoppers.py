# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/models/stoppers.py
# Adapted: import path only. Logic unchanged.
#
# Used by relevance.py for the "consecutive irrelevant" stopping rule
# (NConsecutiveIrrelevant): stop after N records below the relevance threshold
# are scored in a row. safe_stop handles empty/full-set edge cases.

import pandas as pd

from sklearn.base import BaseEstimator

__all__ = [
    "LastRelevant",
    "NLabeled",
    "QuantileLabeled",
    "IsFittable",
    "NConsecutiveIrrelevant",
]


def safe_stop(stop_method):
    """Decorator to ensure safe stopping conditions."""

    def wrapper(self, results, data):
        if len(data) == 0:
            return True
        if len(results) == len(data):
            return True
        return stop_method(self, results, data)

    return wrapper


def raise_if_not_simulate(stop_method):
    """Decorator to only use the stopping mechanism in simulation."""

    def wrapper(self, results, data):
        if isinstance(data, (pd.DataFrame, pd.Series)):
            data_check = data
        else:
            data_check = pd.Series(data)

        if data_check.isna().any():
            raise ValueError("Stopper mechanism requires all data to be labeled.")

        return stop_method(self, results, data)

    return wrapper


class LastRelevant(BaseEstimator):
    """Stop after last relevant record."""

    name = "last_relevant"
    label = "Last Relevant"

    @safe_stop
    @raise_if_not_simulate
    def stop(self, results, data):
        if sum(data) == sum(results["label"]):
            return True
        return False


class NLabeled(BaseEstimator):
    """Stop the review after n have been labeled."""

    name = "n_labeled"
    label = "N Labeled"

    def __init__(self, n):
        self.n = n

    @safe_stop
    def stop(self, results, data):
        if not isinstance(self.n, (int, tuple)):
            raise ValueError("StopperN requires an integer or a tuple of integers")

        if self.n == -1:
            return False

        if isinstance(self.n, int) and len(results) >= self.n:
            return True

        if isinstance(self.n, tuple):
            n_relevant, n_irrelevant = self.n
            if (
                sum(results["label"] == 1) >= n_relevant
                and sum(results["label"] == 0) >= n_irrelevant
            ):
                return True

        return False


class QuantileLabeled(BaseEstimator):
    """Stop the review after a certain quantile of the records have been labeled."""

    name = "q_labeled"
    label = "Quantile Labeled"

    def __init__(self, quantile):
        self.quantile = quantile

    @safe_stop
    def stop(self, results, data):
        if len(results) / len(data) >= self.quantile:
            return True
        return False


class IsFittable(NLabeled):
    """Stop the review after both classes are found."""

    name = "is_fittable"
    label = "Is Fittable"

    def __init__(self):
        super().__init__(n=(1, 1))


class NConsecutiveIrrelevant(BaseEstimator):
    """Stop the review after n irrelevant records have been labeled in a row."""

    name = "n_consecutive_irrelevant"
    label = "N Consecutive Irrelevant"

    def __init__(self, n):
        self.n = n

    @safe_stop
    def stop(self, results, data):
        if len(results) > self.n and sum(results["label"].iloc[-self.n :]) == 0:
            return True
        return False
