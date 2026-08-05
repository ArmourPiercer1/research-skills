# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/models/mixin.py
# Unchanged.

__all__ = ["QueryMixin"]


class QueryMixin:
    """Mixin class for all query strategies in ASReview."""

    def query(self, p):
        """Rank the instances of the feature matrix.

        Arguments
        ---------
        p: numpy.ndarray
            The probability of inclusion for each record in the feature matrix.

        Returns
        -------
        numpy.ndarray
            The QueryStrategy ranks the row numbers of the feature matrix. It returns
            an array of shape (len(X),) containing the row indices in ranked
            order.
        """
        raise NotImplementedError
