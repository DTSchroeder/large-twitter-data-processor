"""Read interaction_index/ binary files.

Binary format:
  tweets.bin — fixed 20-byte records, sorted by tweetId, no header:
    int64  tweetId
    int64  entryOffset     (index into interactions.bin, in record units)
    int32  count

  interactions.bin — fixed 33-byte records:
    byte   type            (1=retweet, 2=reply, 3=quote, 4=quote_in_reply_reply, 5=quote_in_reply_quote)
    int64  statusId
    int64  userId
    int64  timestamp       (Unix seconds)
    int64  statusOffset    (sequential status index)

All values big-endian.
"""

from __future__ import annotations

import mmap
import os
import struct
from dataclasses import dataclass
from typing import Optional

TWEET_RECORD_SIZE = 20  # 8 + 8 + 4
INTERACTION_RECORD_SIZE = 33  # 1 + 8 + 8 + 8 + 8

# Type codes
TYPE_RETWEET = 1
TYPE_REPLY = 2
TYPE_QUOTE = 3
TYPE_QUOTE_IN_REPLY_REPLY = 4
TYPE_QUOTE_IN_REPLY_QUOTE = 5

TYPE_NAMES = {
    TYPE_RETWEET: "retweet",
    TYPE_REPLY: "reply",
    TYPE_QUOTE: "quote",
    TYPE_QUOTE_IN_REPLY_REPLY: "quote_in_reply (reply)",
    TYPE_QUOTE_IN_REPLY_QUOTE: "quote_in_reply (quote)",
}


@dataclass(slots=True, frozen=True)
class Interaction:
    type: int
    status_id: int
    user_id: int
    timestamp: int  # Unix seconds
    status_offset: int

    @property
    def type_name(self) -> str:
        return TYPE_NAMES.get(self.type, f"unknown({self.type})")

    @property
    def is_retweet(self) -> bool:
        return self.type == TYPE_RETWEET

    @property
    def is_reply(self) -> bool:
        return self.type in (TYPE_REPLY, TYPE_QUOTE_IN_REPLY_REPLY)

    @property
    def is_quote(self) -> bool:
        return self.type in (TYPE_QUOTE, TYPE_QUOTE_IN_REPLY_QUOTE)


class InteractionIndex:
    """O(log n) lookup of replies, retweets, and quotes for any tweet."""

    def __init__(self, folder: str):
        tweets_path = os.path.join(folder, "tweets.bin")
        interactions_path = os.path.join(folder, "interactions.bin")

        self._tweets_file = open(tweets_path, "rb")
        self._interactions_file = open(interactions_path, "rb")

        tweets_size = os.path.getsize(tweets_path)
        interactions_size = os.path.getsize(interactions_path)

        self._tweets_mm = mmap.mmap(self._tweets_file.fileno(), tweets_size, access=mmap.ACCESS_READ)
        self._interactions_mm = mmap.mmap(self._interactions_file.fileno(), interactions_size, access=mmap.ACCESS_READ)

        self.num_tweets = tweets_size // TWEET_RECORD_SIZE

    def get_interactions(self, tweet_id: int) -> list[Interaction]:
        """Get all interactions (retweets, replies, quotes) for a tweet."""
        result = self._find_tweet(tweet_id)
        if result is None:
            return []
        entry_offset, count = result
        interactions = []
        base = entry_offset * INTERACTION_RECORD_SIZE
        for i in range(count):
            off = base + i * INTERACTION_RECORD_SIZE
            typ = struct.unpack_from(">b", self._interactions_mm, off)[0]
            sid, uid, ts, so = struct.unpack_from(">qqqq", self._interactions_mm, off + 1)
            interactions.append(Interaction(type=typ, status_id=sid, user_id=uid, timestamp=ts, status_offset=so))
        return interactions

    def get_retweets(self, tweet_id: int) -> list[Interaction]:
        return [i for i in self.get_interactions(tweet_id) if i.is_retweet]

    def get_replies(self, tweet_id: int) -> list[Interaction]:
        return [i for i in self.get_interactions(tweet_id) if i.is_reply]

    def get_quotes(self, tweet_id: int) -> list[Interaction]:
        return [i for i in self.get_interactions(tweet_id) if i.is_quote]

    def get_count(self, tweet_id: int) -> int:
        result = self._find_tweet(tweet_id)
        return result[1] if result else 0

    def _find_tweet(self, tweet_id: int) -> Optional[tuple[int, int]]:
        """Binary search for tweet_id. Returns (entry_offset, count) or None."""
        low, high = 0, self.num_tweets - 1
        while low <= high:
            mid = (low + high) >> 1
            mid_tid = struct.unpack_from(">q", self._tweets_mm, mid * TWEET_RECORD_SIZE)[0]
            if mid_tid < tweet_id:
                low = mid + 1
            elif mid_tid > tweet_id:
                high = mid - 1
            else:
                off = mid * TWEET_RECORD_SIZE + 8
                entry_offset, count = struct.unpack_from(">qi", self._tweets_mm, off)
                return entry_offset, count
        return None

    def close(self):
        self._tweets_mm.close()
        self._interactions_mm.close()
        self._tweets_file.close()
        self._interactions_file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
