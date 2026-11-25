# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/metrics.py (loss, ndcg — unchanged) +
# references/asreview docs for the WSS@R formula (ASReview v2 removed wss from
# the package; re-implemented here from the published definition).
#
# loss / ndcg are used to sanity-check ranking quality when a small set of
# known-relevant papers is available. wss_at_recall reports "work saved over
# sampling" at a given recall — the canonical ASReview evaluation metric.

__all__ = ["loss", "ndcg", "wss_at_recall"]

import numpy as np


def loss(labels: list[int]):
    """Compute the loss of the labels (ranking loss, ASReview definition).

    Arguments
    ---------
    labels: list
        List of binary labels in the order records were presented.

    Returns
    -------
    float
        The loss of the labels.
    """
    Ny = sum(labels)
    Nx = len(labels)
    if Ny == 0 or Nx == Ny:
        raise ValueError("Labels must contain two distinct classes.")
    return float(
        (Ny * (Nx - (Ny - 1) / 2) - np.cumsum(labels).sum()) / (Ny * (Nx - Ny))
    )


def ndcg(labels: list[int]):
    """Compute the Normalized Discounted Cumulative Gain (NDCG).

    Based on: https://doi.org/10.48550/arXiv.1304.6480
    """
    Ny = sum(labels)
    Nx = len(labels)
    if Ny == 0 or Nx == Ny:
        raise ValueError("Labels must contain two distinct classes.")

    dcg = np.sum(labels / np.log2(np.arange(2, Nx + 2)))
    idcg = np.sum(1 / np.log2(np.arange(2, Ny + 2)))

    return float(dcg / idcg)


def wss_at_recall(labels: list[int], recall: float = 0.95):
    """Work Saved over Sampling at a given recall.

    WSS@R = (N - R - n_R) / N, where:
      N   = total records,
      R   = total relevant records,
      n_R = number of records screened before reaching recall R.

    labels are in presentation order (the order the screener saw them).
    A value of 0.95 means 95% of records did not need screening to find R%
    of relevant ones. Returns 0.0 if there are no relevant records.
    """
    labels = list(labels)
    N = len(labels)
    R = sum(labels)
    if R == 0:
        return 0.0
    target = int(np.ceil(recall * R))
    cum = 0
    n_R = N  # fallback: screened everything
    for i, lab in enumerate(labels, start=1):
        if lab:
            cum += 1
            if cum >= target:
                n_R = i
                break
    return float((N - R - n_R) / N)
