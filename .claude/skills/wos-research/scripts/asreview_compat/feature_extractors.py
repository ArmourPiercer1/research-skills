# Vendored from ASReview (Apache-2.0), Copyright 2019-2025 The ASReview Authors.
# Source: references/asreview/asreview/models/feature_extractors.py
# Logic unchanged; vendored to avoid pulling ASReview's heavy deps.
#
# Used by relevance.py for two purposes:
#   (1) candidate-term extraction for Rocchio query rewriting (Tfidf vocab +
#       ngram=(1,2), sublinear_tf, max_df=0.95 — the ELAS u4 config); and
#   (2) optional PRF reranking via an SVM over TF-IDF features.
# NB: this is a TF-IDF *feature extractor*, NOT a BM25 scorer. relevance.py
# implements BM25 separately as the lexical scoring channel.

from sklearn.base import BaseEstimator
from sklearn.base import TransformerMixin
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline

__all__ = ["Tfidf", "OneHot"]


class TextMerger(TransformerMixin, BaseEstimator):
    """Merge text columns into a single column."""

    def __init__(self, columns, sep=" "):
        self.columns = columns
        self.sep = sep

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return X[self.columns].fillna("").apply(lambda x: self.sep.join(x), axis=1)


class Tfidf(Pipeline):
    """TF-IDF feature extraction. Based on sklearn TfidfVectorizer.

    ELAS u4 config (the ASReview default, tuned on SYNERGY):
        ngram_range=(1, 2), sublinear_tf=True, min_df=1, max_df=0.95.
    """

    name = "tfidf"
    label = "TF-IDF"

    def __init__(
        self,
        columns=["title", "abstract"],
        sep=" ",
        lowercase=True,
        stop_words=None,
        token_pattern=r"(?u)\b\w\w+\b",
        ngram_range=(1, 1),
        max_df=1.0,
        min_df=1,
        max_features=None,
        vocabulary=None,
        binary=False,
        norm="l2",
        use_idf=True,
        smooth_idf=True,
        sublinear_tf=False,
        **kwargs,
    ):
        self.columns = columns
        self.sep = sep
        self.lowercase = lowercase
        self.stop_words = stop_words
        self.token_pattern = token_pattern
        self.ngram_range = tuple(ngram_range)
        self.max_df = max_df
        self.min_df = min_df
        self.max_features = max_features
        self.vocabulary = vocabulary
        self.binary = binary
        self.norm = norm
        self.use_idf = use_idf
        self.smooth_idf = smooth_idf
        self.sublinear_tf = sublinear_tf
        super().__init__(
            [
                ("text_merger", TextMerger(columns=self.columns, sep=self.sep)),
                (
                    "tfidf",
                    TfidfVectorizer(
                        lowercase=self.lowercase,
                        stop_words=self.stop_words,
                        token_pattern=self.token_pattern,
                        ngram_range=self.ngram_range,
                        max_df=self.max_df,
                        min_df=self.min_df,
                        max_features=self.max_features,
                        vocabulary=self.vocabulary,
                        binary=self.binary,
                        norm=self.norm,
                        use_idf=self.use_idf,
                        smooth_idf=self.smooth_idf,
                        sublinear_tf=self.sublinear_tf,
                        **kwargs,
                    ),
                ),
            ]
        )


class OneHot(Pipeline):
    """One-hot feature extraction. CountVectorizer with binary=True."""

    name = "onehot"
    label = "OneHot"

    def __init__(
        self,
        columns=["title", "abstract"],
        sep=" ",
        lowercase=True,
        stop_words=None,
        token_pattern=r"(?u)\b\w\w+\b",
        ngram_range=(1, 1),
        max_df=1.0,
        min_df=1,
        max_features=None,
        vocabulary=None,
        **kwargs,
    ):
        self.columns = columns
        self.sep = sep
        self.lowercase = lowercase
        self.token_pattern = token_pattern
        self.stop_words = stop_words
        self.max_df = max_df
        self.min_df = min_df
        self.max_features = max_features
        self.ngram_range = tuple(ngram_range)
        self.vocabulary = vocabulary
        super().__init__(
            [
                ("text_merger", TextMerger(columns=self.columns, sep=self.sep)),
                (
                    "onehot",
                    CountVectorizer(
                        lowercase=self.lowercase,
                        token_pattern=self.token_pattern,
                        stop_words=self.stop_words,
                        max_df=self.max_df,
                        min_df=self.min_df,
                        max_features=self.max_features,
                        ngram_range=self.ngram_range,
                        vocabulary=self.vocabulary,
                        binary=True,
                        **kwargs,
                    ),
                ),
            ]
        )
