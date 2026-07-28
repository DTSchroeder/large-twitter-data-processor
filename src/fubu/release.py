"""Reader for textless, anonymized FUBU Parquet releases."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterator


TABLE_NAMES = ("statuses", "annotations", "relations")


class AnonymizedRelease:
    """Access an anonymized FUBU release without loading it into memory."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        manifest_path = self.path / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Release manifest not found: {manifest_path}")

        with manifest_path.open(encoding="utf-8") as handle:
            self.manifest: dict[str, Any] = json.load(handle)

        missing = [
            str(self.table_path(name))
            for name in TABLE_NAMES
            if not self.table_path(name).is_file()
        ]
        if missing:
            raise FileNotFoundError(
                "Release is missing required Parquet files: " + ", ".join(missing)
            )

    def table_path(self, name: str) -> Path:
        """Return the Parquet path for a named release table."""
        if name not in TABLE_NAMES:
            expected = ", ".join(TABLE_NAMES)
            raise ValueError(f"Unknown table {name!r}; expected one of: {expected}")
        return self.path / "data" / f"{name}.parquet"

    def table(self, name: str):
        """Return a lazy ``pyarrow.dataset.Dataset`` for a release table."""
        try:
            import pyarrow.dataset as ds
        except ImportError as exc:
            raise ImportError(
                'Reading Parquet tables requires pyarrow; install with "pip install '
                'fubu[release]" or "pip install -e .[release]".'
            ) from exc
        return ds.dataset(self.table_path(name), format="parquet")

    def batches(
        self,
        name: str,
        *,
        columns: list[str] | None = None,
        filter: Any = None,
        batch_size: int = 65_536,
    ) -> Iterator[Any]:
        """Stream record batches from a table with optional projection/filtering."""
        scanner = self.table(name).scanner(
            columns=columns,
            filter=filter,
            batch_size=batch_size,
        )
        yield from scanner.to_batches()

    def aggregate_rows(self, name: str) -> list[dict[str, str]]:
        """Read a small aggregate CSV as dictionaries."""
        relative = Path(name)
        if relative.name != name or relative.suffix.lower() != ".csv":
            raise ValueError("Aggregate name must be a CSV filename without directories")

        path = self.path / "aggregates" / relative
        if not path.is_file():
            raise FileNotFoundError(f"Aggregate not found: {path}")
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def info(self) -> dict[str, Any]:
        """Return concise release metadata from the manifest."""
        tables = self.manifest.get("tables", {})
        return {
            "path": str(self.path),
            "dataset": self.manifest.get("dataset"),
            "version": self.manifest.get("version"),
            "created_at": self.manifest.get("created_at"),
            "tables": {
                name: {
                    "row_count": tables.get(name, {}).get("row_count"),
                    "path": str(self.table_path(name)),
                }
                for name in TABLE_NAMES
            },
            "aggregate_files": self.manifest.get("aggregate_files", []),
            "excluded_fields": self.manifest.get("excluded_fields", []),
        }


def load_release(path: str | Path) -> AnonymizedRelease:
    """Load an anonymized FUBU release directory."""
    return AnonymizedRelease(path)
