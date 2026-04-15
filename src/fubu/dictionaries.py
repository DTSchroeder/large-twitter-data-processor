"""Read field_to_field_id/ string-to-integer dictionaries.

Binary format per chunk file (000, 001, ...):
  String fields (texts, urls, tags, symbols, lang, locations):
    int32  numEntries
    repeated: int32 keyLength, byte[keyLength] UTF-8 string

  Mentions field (user IDs, not strings):
    int32  numEntries
    repeated: int64 userId

IDs are sequential: position 0 in chunk 000 = ID 0, etc.
The Java implementation resets IDs per chunk, so each chunk has its own
ID space starting at 0 — but in practice, each dictionary typically fits
in one chunk (except very large text dictionaries).
"""

from __future__ import annotations

import os
import struct
from glob import glob
from typing import Optional


class StringDictionary:
    """Lazy-loaded string dictionary from field_to_field_id/ binary chunks."""

    def __init__(self, folder: str):
        self._folder = folder
        self._chunks: Optional[list[list[str]]] = None
        self._flat: Optional[list[str]] = None

    def _load(self):
        if self._chunks is not None:
            return
        self._chunks = []
        chunk_paths = sorted(glob(os.path.join(self._folder, "[0-9][0-9][0-9]")))
        for path in chunk_paths:
            self._chunks.append(_read_string_chunk(path))
        # Build flat index for global ID lookup
        self._flat = []
        for chunk in self._chunks:
            self._flat.extend(chunk)

    def __len__(self) -> int:
        self._load()
        return len(self._flat)

    def __getitem__(self, field_id: int) -> str:
        """Look up a string by its field ID."""
        self._load()
        return self._flat[field_id]

    def get(self, field_id: int, default: str = None) -> Optional[str]:
        if field_id < 0:
            return default
        self._load()
        if field_id >= len(self._flat):
            return default
        return self._flat[field_id]

    def items(self):
        """Iterate over (id, string) pairs."""
        self._load()
        return enumerate(self._flat)

    @property
    def loaded(self) -> bool:
        return self._chunks is not None


class MentionDictionary:
    """Lazy-loaded mention (user ID) dictionary from field_to_field_id/mentions/."""

    def __init__(self, folder: str):
        self._folder = folder
        self._ids: Optional[list[int]] = None

    def _load(self):
        if self._ids is not None:
            return
        self._ids = []
        chunk_paths = sorted(glob(os.path.join(self._folder, "[0-9][0-9][0-9]")))
        for path in chunk_paths:
            self._ids.extend(_read_mention_chunk(path))

    def __len__(self) -> int:
        self._load()
        return len(self._ids)

    def __getitem__(self, field_id: int) -> int:
        self._load()
        return self._ids[field_id]

    def get(self, field_id: int, default: int = None) -> Optional[int]:
        if field_id < 0:
            return default
        self._load()
        if field_id >= len(self._ids):
            return default
        return self._ids[field_id]


def _read_string_chunk(path: str) -> list[str]:
    """Read a single string dictionary chunk file."""
    with open(path, "rb") as f:
        data = f.read()

    off = 0
    (num_entries,) = struct.unpack_from(">i", data, off)
    off += 4

    strings = []
    for _ in range(num_entries):
        (key_len,) = struct.unpack_from(">i", data, off)
        off += 4
        s = data[off : off + key_len].decode("utf-8")
        off += key_len
        strings.append(s)

    return strings


def _read_mention_chunk(path: str) -> list[int]:
    """Read a single mention dictionary chunk file (int64 user IDs)."""
    with open(path, "rb") as f:
        data = f.read()

    off = 0
    (num_entries,) = struct.unpack_from(">i", data, off)
    off += 4

    ids = []
    for _ in range(num_entries):
        (uid,) = struct.unpack_from(">q", data, off)
        off += 8
        ids.append(uid)

    return ids
