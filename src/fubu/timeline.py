"""Read user_timeline_index/ binary files.

Binary format:
  users.bin — fixed 20-byte records, sorted by userId, no header:
    int64  userId
    int64  entryOffset   (index into entries.bin, in record units)
    int32  count

  entries.bin — fixed 16-byte records:
    int64  timestamp     (Unix seconds)
    int64  statusOffset  (sequential status index in compact_statuses_sorted/)

All values big-endian.
"""

from __future__ import annotations

import mmap
import os
import struct
from dataclasses import dataclass
from typing import Optional

USER_RECORD_SIZE = 20  # 8 + 8 + 4
ENTRY_RECORD_SIZE = 16  # 8 + 8


@dataclass(slots=True, frozen=True)
class TimelineEntry:
    timestamp: int  # Unix seconds
    status_offset: int  # Sequential index into compact_statuses_sorted


class UserTimelineIndex:
    """O(1) lookup of any user's complete timeline."""

    def __init__(self, folder: str):
        users_path = os.path.join(folder, "users.bin")
        entries_path = os.path.join(folder, "entries.bin")

        self._users_file = open(users_path, "rb")
        self._entries_file = open(entries_path, "rb")

        users_size = os.path.getsize(users_path)
        entries_size = os.path.getsize(entries_path)

        self._users_mm = mmap.mmap(self._users_file.fileno(), users_size, access=mmap.ACCESS_READ)
        self._entries_mm = mmap.mmap(self._entries_file.fileno(), entries_size, access=mmap.ACCESS_READ)

        self.user_count = users_size // USER_RECORD_SIZE
        self.entry_count = entries_size // ENTRY_RECORD_SIZE

    def find_user(self, user_id: int) -> Optional[tuple[int, int]]:
        """Binary search for a user. Returns (entry_offset, count) or None."""
        low, high = 0, self.user_count - 1
        while low <= high:
            mid = (low + high) >> 1
            mid_uid = struct.unpack_from(">q", self._users_mm, mid * USER_RECORD_SIZE)[0]
            if mid_uid < user_id:
                low = mid + 1
            elif mid_uid > user_id:
                high = mid - 1
            else:
                off = mid * USER_RECORD_SIZE + 8
                entry_offset, count = struct.unpack_from(">qi", self._users_mm, off)
                return entry_offset, count
        return None

    def get_timeline(self, user_id: int) -> list[TimelineEntry]:
        """Get all timeline entries for a user, sorted by timestamp."""
        result = self.find_user(user_id)
        if result is None:
            return []
        entry_offset, count = result
        entries = []
        base = entry_offset * ENTRY_RECORD_SIZE
        for i in range(count):
            off = base + i * ENTRY_RECORD_SIZE
            ts, so = struct.unpack_from(">qq", self._entries_mm, off)
            entries.append(TimelineEntry(timestamp=ts, status_offset=so))
        return entries

    def get_timeline_range(self, user_id: int, start_time: int, end_time: int) -> list[TimelineEntry]:
        """Get timeline entries within a time range (Unix seconds, inclusive)."""
        all_entries = self.get_timeline(user_id)
        return [e for e in all_entries if start_time <= e.timestamp <= end_time]

    def close(self):
        self._users_mm.close()
        self._entries_mm.close()
        self._users_file.close()
        self._entries_file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
