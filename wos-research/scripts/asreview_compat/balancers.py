# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/models/balancers.py
# Logic unchanged. Used for class-imbalance when fitting a pseudo-label PRF
# classifier on the per_doc>=tau (relevant) vs <tau (irrelevant) split.

from sklearn.base import BaseEstimator
from sklearn.utils.class_weight import compute_sample_weight as _compute_sample_weight

__all__ = [
    "Balanced",
]


class Balanced(BaseEstimator):
    """Balanced sample weight.

    Parameters
    ----------
    ratio: float
        The ratio of the number of samples in class 0 to the number of samples
        in class 1.
    """

    name = "balanced"
    label = "Balanced Sample Weight"

    def __init__(self, ratio=1.0):
        self.ratio = ratio

    def compute_sample_weight(self, y):
        if len(set(y)) != 2:
            raise ValueError("Only binary classification is supported.")

        weights = _compute_sample_weight(
            {1: 1.0, 0: sum(y == 1) / (self.ratio * sum(y == 0))}, y=y
        )
        return weights * (len(y) / sum(weights))
