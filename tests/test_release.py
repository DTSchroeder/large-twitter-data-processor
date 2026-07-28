import json
import tempfile
import unittest
from pathlib import Path

from fubu.release import AnonymizedRelease


def make_release(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    aggregates = tmp_path / "aggregates"
    data.mkdir()
    aggregates.mkdir()
    for name in ("statuses", "annotations", "relations"):
        (data / f"{name}.parquet").touch()

    manifest = {
        "dataset": "example",
        "version": "v4-anon-test",
        "created_at": "2026-07-28T00:00:00+00:00",
        "tables": {
            "statuses": {"row_count": 3},
            "annotations": {"row_count": 2},
            "relations": {"row_count": 1},
        },
        "aggregate_files": ["monthly.csv"],
        "excluded_fields": ["tweet text", "original IDs"],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (aggregates / "monthly.csv").write_text(
        "month,total\n2026-01,3\n",
        encoding="utf-8",
    )
    return tmp_path


class AnonymizedReleaseTest(unittest.TestCase):
    def test_info_and_aggregate_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            release = AnonymizedRelease(make_release(Path(directory)))

            info = release.info()
            self.assertEqual(info["dataset"], "example")
            self.assertEqual(info["tables"]["statuses"]["row_count"], 3)
            self.assertEqual(
                release.aggregate_rows("monthly.csv"),
                [{"month": "2026-01", "total": "3"}],
            )

    def test_rejects_unknown_table_and_aggregate_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            release = AnonymizedRelease(make_release(Path(directory)))

            with self.assertRaisesRegex(ValueError, "Unknown table"):
                release.table_path("users")
            with self.assertRaisesRegex(ValueError, "without directories"):
                release.aggregate_rows("../monthly.csv")

    def test_requires_all_parquet_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = make_release(Path(directory))
            (path / "data" / "relations.parquet").unlink()

            with self.assertRaisesRegex(FileNotFoundError, "relations.parquet"):
                AnonymizedRelease(path)


if __name__ == "__main__":
    unittest.main()
