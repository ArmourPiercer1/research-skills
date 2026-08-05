# Vendored ASReview compatibility layer (Apache-2.0).
# See each module's header for the upstream source path.
# This package intentionally has NO third-party deps of its own beyond
# numpy/sklearn/pandas (which relevance.py already pulls in).
#
# NOTE: submodules are imported LAZILY (not at package import time) so that
# `score`/`quality` (which only need numpy/sentence-transformers) don't force
# sklearn/pandas to be installed. `suggest` imports sklearn/pandas itself.

__all__ = [
    "Tfidf", "OneHot",
    "Max", "HybridMaxRandom", "HybridMaxUncertainty", "Uncertainty", "Random", "TopDown",
    "LastRelevant", "NLabeled", "QuantileLabeled", "IsFittable", "NConsecutiveIrrelevant",
    "Balanced",
    "loss", "ndcg", "wss_at_recall",
]


def __getattr__(name):
    # Lazy submodule imports — only triggered when an attribute is actually accessed.
    if name in {"Tfidf", "OneHot"}:
        from asreview_compat.feature_extractors import Tfidf, OneHot
        return {"Tfidf": Tfidf, "OneHot": OneHot}[name]
    if name in {"Max", "HybridMaxRandom", "HybridMaxUncertainty", "Uncertainty",
                "Random", "TopDown"}:
        from asreview_compat import queriers
        return getattr(queriers, name)
    if name in {"LastRelevant", "NLabeled", "QuantileLabeled", "IsFittable",
                "NConsecutiveIrrelevant"}:
        from asreview_compat import stoppers
        return getattr(stoppers, name)
    if name == "Balanced":
        from asreview_compat.balancers import Balanced
        return Balanced
    if name in {"loss", "ndcg", "wss_at_recall"}:
        from asreview_compat import metrics
        return getattr(metrics, name)
    raise AttributeError("module 'asreview_compat' has no attribute {!r}".format(name))

