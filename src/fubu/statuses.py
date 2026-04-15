"""Read compact_statuses/ binary chunk files.

Binary format per chunk file:
  int32  numEntries
  repeated variable-length status records:
    Common prefix (all types):
      int64  mainId
      int64  userId
      int64  date          (Unix seconds since epoch)
      int32  location      (field ID, -1 = none)
      int32  text          (field ID, -1 = none)
      int32  language      (field ID, -1 = none)
      int32  labels        (packed 32-bit LabelFlags)
      int32  numHashtags
      int32[numHashtags]   hashtag field IDs
      int32  numUrls
      int32[numUrls]       url field IDs
      int32  numSymbols
      int32[numSymbols]    symbol field IDs
      int16  type          (1=Tweet, 2=Retweet, 3=Reply, 4=Quote, 5=QuoteInReply)

    Type-specific suffix — see _read_type_fields()

Chunk files are named 000, 001, ..., each ≤ ~1.8 GB.
All values are big-endian (Java default).
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from glob import glob
from typing import Iterator, Optional

from fubu.labels import Labels, decode as decode_labels

# Status type constants
TWEET = 1
RETWEET = 2
REPLY = 3
QUOTE = 4
QUOTE_IN_REPLY = 5

TYPE_NAMES = {
    TWEET: "tweet",
    RETWEET: "retweet",
    REPLY: "reply",
    QUOTE: "quote",
    QUOTE_IN_REPLY: "quote_in_reply",
}


@dataclass(slots=True)
class Status:
    """A single status (tweet) record."""

    main_id: int
    user_id: int
    date: int  # Unix seconds
    location_id: int
    text_id: int
    language_id: int
    label_flags: int
    hashtag_ids: list[int]
    url_ids: list[int]
    symbol_ids: list[int]
    type: int

    # Type-specific fields (present depending on type)
    retweet_count: int = 0
    like_count: int = 0
    sensitive: int = 0
    mention_ids: list[int] = field(default_factory=list)

    # Retweet
    retweeted_status_id: int = 0
    retweeted_user_id: int = 0

    # Reply
    replied_to_status_id: int = 0
    replied_to_user_id: int = 0

    # Quote
    quoted_to_status_id: int = 0
    quoted_to_user_id: int = 0

    @property
    def type_name(self) -> str:
        return TYPE_NAMES.get(self.type, f"unknown({self.type})")

    @property
    def labels(self) -> Optional[Labels]:
        return decode_labels(self.label_flags)

    @property
    def has_labels(self) -> bool:
        return self.label_flags != 0 and bool(self.label_flags & (1 << 9))


def iter_statuses(folder: str) -> Iterator[Status]:
    """Iterate over all statuses in a compact_statuses/ directory.

    Yields Status objects in file order (chronological if sorted).
    Memory-efficient: reads one chunk at a time.
    """
    chunk_paths = sorted(glob(os.path.join(folder, "[0-9][0-9][0-9]")))
    for path in chunk_paths:
        yield from _read_chunk(path)


def count_statuses(folder: str) -> int:
    """Count total statuses across all chunks without reading full records."""
    total = 0
    chunk_paths = sorted(glob(os.path.join(folder, "[0-9][0-9][0-9]")))
    for path in chunk_paths:
        with open(path, "rb") as f:
            data = f.read(4)
            if len(data) == 4:
                (n,) = struct.unpack(">i", data)
                total += n
    return total


def _read_chunk(path: str) -> Iterator[Status]:
    """Read all statuses from a single chunk file."""
    with open(path, "rb") as f:
        data = f.read()

    off = 0
    (num_entries,) = struct.unpack_from(">i", data, off)
    off += 4

    for _ in range(num_entries):
        status, off = _read_one(data, off)
        yield status


def _read_one(data: bytes, off: int) -> tuple[Status, int]:
    """Read one status record starting at offset, return (Status, new_offset)."""
    # Common prefix: 8+8+8+4+4+4+4 = 40 bytes
    main_id, user_id, date, location, text, language, labels = struct.unpack_from(
        ">qqqiiii", data, off
    )
    off += 40

    # Hashtags
    (n_tags,) = struct.unpack_from(">i", data, off)
    off += 4
    tags = list(struct.unpack_from(f">{n_tags}i", data, off)) if n_tags else []
    off += 4 * n_tags

    # URLs
    (n_urls,) = struct.unpack_from(">i", data, off)
    off += 4
    urls = list(struct.unpack_from(f">{n_urls}i", data, off)) if n_urls else []
    off += 4 * n_urls

    # Symbols
    (n_syms,) = struct.unpack_from(">i", data, off)
    off += 4
    syms = list(struct.unpack_from(f">{n_syms}i", data, off)) if n_syms else []
    off += 4 * n_syms

    # Type tag
    (stype,) = struct.unpack_from(">h", data, off)
    off += 2

    status = Status(
        main_id=main_id,
        user_id=user_id,
        date=date,
        location_id=location,
        text_id=text,
        language_id=language,
        label_flags=labels,
        hashtag_ids=tags,
        url_ids=urls,
        symbol_ids=syms,
        type=stype,
    )

    # Type-specific fields
    if stype == TWEET:
        rt_c, lk_c, sens = struct.unpack_from(">iih", data, off)
        off += 10
        (n_m,) = struct.unpack_from(">i", data, off)
        off += 4
        mentions = list(struct.unpack_from(f">{n_m}q", data, off)) if n_m else []
        off += 8 * n_m
        status.retweet_count = rt_c
        status.like_count = lk_c
        status.sensitive = sens
        status.mention_ids = mentions

    elif stype == RETWEET:
        rt_sid, rt_uid = struct.unpack_from(">qq", data, off)
        off += 16
        status.retweeted_status_id = rt_sid
        status.retweeted_user_id = rt_uid

    elif stype == REPLY:
        rt_c, lk_c = struct.unpack_from(">ii", data, off)
        off += 8
        rep_sid, rep_uid = struct.unpack_from(">qq", data, off)
        off += 16
        (n_m,) = struct.unpack_from(">i", data, off)
        off += 4
        mentions = list(struct.unpack_from(f">{n_m}q", data, off)) if n_m else []
        off += 8 * n_m
        status.retweet_count = rt_c
        status.like_count = lk_c
        status.replied_to_status_id = rep_sid
        status.replied_to_user_id = rep_uid
        status.mention_ids = mentions

    elif stype == QUOTE:
        rt_c, lk_c, sens = struct.unpack_from(">iih", data, off)
        off += 10
        q_sid, q_uid = struct.unpack_from(">qq", data, off)
        off += 16
        (n_m,) = struct.unpack_from(">i", data, off)
        off += 4
        mentions = list(struct.unpack_from(f">{n_m}q", data, off)) if n_m else []
        off += 8 * n_m
        status.retweet_count = rt_c
        status.like_count = lk_c
        status.sensitive = sens
        status.quoted_to_status_id = q_sid
        status.quoted_to_user_id = q_uid
        status.mention_ids = mentions

    elif stype == QUOTE_IN_REPLY:
        rt_c, lk_c, sens = struct.unpack_from(">iih", data, off)
        off += 10
        q_sid, rep_sid, rep_uid = struct.unpack_from(">qqq", data, off)
        off += 24
        (n_m,) = struct.unpack_from(">i", data, off)
        off += 4
        mentions = list(struct.unpack_from(f">{n_m}q", data, off)) if n_m else []
        off += 8 * n_m
        status.retweet_count = rt_c
        status.like_count = lk_c
        status.sensitive = sens
        status.quoted_to_status_id = q_sid
        status.replied_to_status_id = rep_sid
        status.replied_to_user_id = rep_uid
        status.mention_ids = mentions

    return status, off
