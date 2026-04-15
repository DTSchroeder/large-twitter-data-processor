"""High-level Dataset class — the main entry point for working with v3 datasets.

Usage:
    import fubu
    ds = fubu.load("/path/to/corona_v3")

    # Iterate statuses (streaming, memory-efficient)
    for status in ds.statuses():
        if status.has_labels and status.labels.is_conspiracy:
            print(ds.text(status.text_id))

    # Dictionary lookups
    ds.text(42)           # Resolve text ID to string
    ds.hashtag(7)         # Resolve hashtag ID to string

    # Edge list
    edges_df = ds.edges_dataframe()

    # Index queries
    timeline = ds.user_timeline(user_id=123456789)
    day_bucket = ds.statuses_on_date(date(2020, 3, 15))
    interactions = ds.tweet_interactions(tweet_id=987654321)
"""

from __future__ import annotations

import os
from datetime import date, datetime
from typing import Iterator, Optional

from fubu.dictionaries import MentionDictionary, StringDictionary
from fubu.edges import Edge, iter_edges, load_edges_pandas
from fubu.interactions import Interaction, InteractionIndex
from fubu.statuses import Status, count_statuses, iter_statuses
from fubu.temporal import Bucket, TemporalIndex
from fubu.timeline import TimelineEntry, UserTimelineIndex


class Dataset:
    """A loaded FUBU v3 dataset."""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path)

        # Validate directory exists
        if not os.path.isdir(self.path):
            raise FileNotFoundError(f"Dataset directory not found: {self.path}")

        # Lazy-loaded components
        self._texts: Optional[StringDictionary] = None
        self._urls: Optional[StringDictionary] = None
        self._hashtags: Optional[StringDictionary] = None
        self._symbols: Optional[StringDictionary] = None
        self._languages: Optional[StringDictionary] = None
        self._locations: Optional[StringDictionary] = None
        self._mentions: Optional[MentionDictionary] = None

        self._user_timeline_index: Optional[UserTimelineIndex] = None
        self._temporal_index: Optional[TemporalIndex] = None
        self._interaction_index: Optional[InteractionIndex] = None

    # === Paths ===

    def _subdir(self, name: str) -> str:
        return os.path.join(self.path, name)

    @property
    def compact_statuses_path(self) -> str:
        return self._subdir("compact_statuses")

    @property
    def sorted_statuses_path(self) -> str:
        return self._subdir("compact_statuses_sorted")

    @property
    def edge_list_path(self) -> str:
        return os.path.join(self.path, "edge_list_labeled.csv")

    # === Dictionaries (lazy-loaded) ===

    def _dict_dir(self, name: str) -> str:
        return os.path.join(self.path, "field_to_field_id", name)

    @property
    def texts(self) -> StringDictionary:
        if self._texts is None:
            self._texts = StringDictionary(self._dict_dir("texts"))
        return self._texts

    @property
    def urls(self) -> StringDictionary:
        if self._urls is None:
            self._urls = StringDictionary(self._dict_dir("urls"))
        return self._urls

    @property
    def hashtags(self) -> StringDictionary:
        if self._hashtags is None:
            self._hashtags = StringDictionary(self._dict_dir("tags"))
        return self._hashtags

    @property
    def symbols(self) -> StringDictionary:
        if self._symbols is None:
            self._symbols = StringDictionary(self._dict_dir("symbols"))
        return self._symbols

    @property
    def languages(self) -> StringDictionary:
        if self._languages is None:
            self._languages = StringDictionary(self._dict_dir("lang"))
        return self._languages

    @property
    def locations(self) -> StringDictionary:
        if self._locations is None:
            self._locations = StringDictionary(self._dict_dir("locations"))
        return self._locations

    @property
    def mention_ids(self) -> MentionDictionary:
        if self._mentions is None:
            self._mentions = MentionDictionary(self._dict_dir("mentions"))
        return self._mentions

    # === Convenience resolvers ===

    def text(self, field_id: int) -> Optional[str]:
        """Resolve a text field ID to the actual string."""
        return self.texts.get(field_id)

    def hashtag(self, field_id: int) -> Optional[str]:
        return self.hashtags.get(field_id)

    def url(self, field_id: int) -> Optional[str]:
        return self.urls.get(field_id)

    def language(self, field_id: int) -> Optional[str]:
        return self.languages.get(field_id)

    def location(self, field_id: int) -> Optional[str]:
        return self.locations.get(field_id)

    def resolve_hashtags(self, status: Status) -> list[str]:
        """Resolve all hashtag IDs on a status to strings."""
        return [self.hashtags[h] for h in status.hashtag_ids]

    def resolve_urls(self, status: Status) -> list[str]:
        return [self.urls[u] for u in status.url_ids]

    # === Statuses ===

    def statuses(self, sorted: bool = False) -> Iterator[Status]:
        """Iterate over all statuses (streaming).

        Args:
            sorted: If True, read from compact_statuses_sorted/ (chronological order).
                    If False (default), read from compact_statuses/.
        """
        folder = self.sorted_statuses_path if sorted else self.compact_statuses_path
        return iter_statuses(folder)

    def status_count(self) -> int:
        """Count total statuses (reads only chunk headers)."""
        return count_statuses(self.compact_statuses_path)

    # === Edge list ===

    def edges(self) -> Iterator[Edge]:
        """Iterate over edges in the contact network."""
        return iter_edges(self.edge_list_path)

    def edges_dataframe(self):
        """Load edge list as pandas DataFrame. Requires: pip install fubu[edges]"""
        return load_edges_pandas(self.edge_list_path)

    # === User Timeline Index ===

    @property
    def _timeline_idx(self) -> UserTimelineIndex:
        if self._user_timeline_index is None:
            self._user_timeline_index = UserTimelineIndex(self._subdir("user_timeline_index"))
        return self._user_timeline_index

    def user_timeline(self, user_id: int) -> list[TimelineEntry]:
        """Get a user's timeline (sorted by timestamp)."""
        return self._timeline_idx.get_timeline(user_id)

    def user_timeline_range(self, user_id: int, start: int, end: int) -> list[TimelineEntry]:
        """Get a user's timeline within a Unix timestamp range."""
        return self._timeline_idx.get_timeline_range(user_id, start, end)

    # === Temporal Index ===

    @property
    def _temporal_idx(self) -> TemporalIndex:
        if self._temporal_index is None:
            self._temporal_index = TemporalIndex(self._subdir("temporal_index"))
        return self._temporal_index

    def statuses_on_date(self, d: date) -> Optional[Bucket]:
        """Find the status bucket for a specific date."""
        return self._temporal_idx.find_day(d)

    def statuses_at_hour(self, dt: datetime) -> Optional[Bucket]:
        """Find the status bucket for a specific hour."""
        return self._temporal_idx.find_hour(dt)

    def daily_buckets(self) -> list[Bucket]:
        """Get all daily buckets (for time series analysis)."""
        return self._temporal_idx.all_days()

    def daily_buckets_range(self, start: date, end: date) -> list[Bucket]:
        """Get daily buckets in a date range."""
        return self._temporal_idx.days_in_range(start, end)

    # === Interaction Index ===

    @property
    def _interaction_idx(self) -> InteractionIndex:
        if self._interaction_index is None:
            self._interaction_index = InteractionIndex(self._subdir("interaction_index"))
        return self._interaction_index

    def tweet_interactions(self, tweet_id: int) -> list[Interaction]:
        """Get all interactions (retweets, replies, quotes) for a tweet."""
        return self._interaction_idx.get_interactions(tweet_id)

    def tweet_retweets(self, tweet_id: int) -> list[Interaction]:
        return self._interaction_idx.get_retweets(tweet_id)

    def tweet_replies(self, tweet_id: int) -> list[Interaction]:
        return self._interaction_idx.get_replies(tweet_id)

    def tweet_quotes(self, tweet_id: int) -> list[Interaction]:
        return self._interaction_idx.get_quotes(tweet_id)

    # === Info ===

    def info(self) -> dict:
        """Get basic dataset information."""
        info = {"name": self.name, "path": self.path}

        cs_path = self.compact_statuses_path
        if os.path.isdir(cs_path):
            info["status_count"] = self.status_count()
            chunks = len([f for f in os.listdir(cs_path) if f.isdigit() or f.replace("0", "").isdigit() or f == "000"])
            info["status_chunks"] = chunks

        if os.path.isfile(self.edge_list_path):
            info["has_edge_list"] = True
            size = os.path.getsize(self.edge_list_path)
            info["edge_list_size_mb"] = round(size / 1024 / 1024, 1)

        for name in ("texts", "urls", "tags", "symbols", "lang", "locations", "mentions"):
            d = self._dict_dir(name)
            if os.path.isdir(d):
                info[f"dict_{name}"] = True

        for idx_name in ("user_timeline_index", "temporal_index", "interaction_index"):
            info[f"has_{idx_name}"] = os.path.isdir(self._subdir(idx_name))

        return info

    def __repr__(self) -> str:
        return f"Dataset({self.name!r})"

    def close(self):
        """Close all open memory-mapped index files."""
        if self._user_timeline_index is not None:
            self._user_timeline_index.close()
        if self._temporal_index is not None:
            self._temporal_index.close()
        if self._interaction_index is not None:
            self._interaction_index.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
