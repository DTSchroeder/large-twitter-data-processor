"""Read temporal_index/ binary files.

Binary format (both daily.bin and hourly.bin):
  Fixed 16-byte records, no header:
    int32  bucketKey     (days or hours since Unix epoch)
    int64  startOffset   (sequential status index in compact_statuses_sorted/)
    int32  count

All values big-endian. Bucket keys are derived from Unix seconds:
  dayKey  = timestamp_seconds // 86400
  hourKey = timestamp_seconds // 3600
"""

from __future__ import annotations

import mmap
import os
import struct
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Optional

BUCKET_RECORD_SIZE = 16  # 4 + 8 + 4

SECONDS_PER_DAY = 86400
SECONDS_PER_HOUR = 3600


@dataclass(slots=True, frozen=True)
class Bucket:
    key: int
    start_offset: int
    count: int


class TemporalIndex:
    """O(1) access to statuses by day or hour bucket."""

    def __init__(self, folder: str):
        daily_path = os.path.join(folder, "daily.bin")
        hourly_path = os.path.join(folder, "hourly.bin")

        self._daily_file = open(daily_path, "rb")
        self._hourly_file = open(hourly_path, "rb")

        daily_size = os.path.getsize(daily_path)
        hourly_size = os.path.getsize(hourly_path)

        self._daily_mm = mmap.mmap(self._daily_file.fileno(), daily_size, access=mmap.ACCESS_READ)
        self._hourly_mm = mmap.mmap(self._hourly_file.fileno(), hourly_size, access=mmap.ACCESS_READ)

        self.daily_count = daily_size // BUCKET_RECORD_SIZE
        self.hourly_count = hourly_size // BUCKET_RECORD_SIZE

    def find_day(self, d: date) -> Optional[Bucket]:
        """Find the bucket for a specific date."""
        key = _date_to_day_key(d)
        return self._binary_search(self._daily_mm, self.daily_count, key)

    def find_hour(self, dt: datetime) -> Optional[Bucket]:
        """Find the bucket for a specific hour."""
        key = _datetime_to_hour_key(dt)
        return self._binary_search(self._hourly_mm, self.hourly_count, key)

    def all_days(self) -> list[Bucket]:
        """Return all daily buckets."""
        return self._read_all(self._daily_mm, self.daily_count)

    def all_hours(self) -> list[Bucket]:
        """Return all hourly buckets."""
        return self._read_all(self._hourly_mm, self.hourly_count)

    def days_in_range(self, start: date, end: date) -> list[Bucket]:
        """Return daily buckets within a date range (inclusive)."""
        start_key = _date_to_day_key(start)
        end_key = _date_to_day_key(end)
        return self._range_search(self._daily_mm, self.daily_count, start_key, end_key)

    @staticmethod
    def _binary_search(mm: mmap.mmap, count: int, target_key: int) -> Optional[Bucket]:
        low, high = 0, count - 1
        while low <= high:
            mid = (low + high) >> 1
            off = mid * BUCKET_RECORD_SIZE
            (key,) = struct.unpack_from(">i", mm, off)
            if key < target_key:
                low = mid + 1
            elif key > target_key:
                high = mid - 1
            else:
                start_offset, cnt = struct.unpack_from(">qi", mm, off + 4)
                return Bucket(key=key, start_offset=start_offset, count=cnt)
        return None

    @staticmethod
    def _read_all(mm: mmap.mmap, count: int) -> list[Bucket]:
        buckets = []
        for i in range(count):
            off = i * BUCKET_RECORD_SIZE
            key, start_offset, cnt = struct.unpack_from(">iqi", mm, off)
            buckets.append(Bucket(key=key, start_offset=start_offset, count=cnt))
        return buckets

    @staticmethod
    def _range_search(mm: mmap.mmap, count: int, start_key: int, end_key: int) -> list[Bucket]:
        buckets = []
        for i in range(count):
            off = i * BUCKET_RECORD_SIZE
            key, start_offset, cnt = struct.unpack_from(">iqi", mm, off)
            if key < start_key:
                continue
            if key > end_key:
                break
            buckets.append(Bucket(key=key, start_offset=start_offset, count=cnt))
        return buckets

    def close(self):
        self._daily_mm.close()
        self._hourly_mm.close()
        self._daily_file.close()
        self._hourly_file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _date_to_day_key(d: date) -> int:
    return d.toordinal() - date(1970, 1, 1).toordinal()


def _datetime_to_hour_key(dt: datetime) -> int:
    ts = int(dt.replace(tzinfo=timezone.utc).timestamp()) if dt.tzinfo is None else int(dt.timestamp())
    return ts // SECONDS_PER_HOUR
