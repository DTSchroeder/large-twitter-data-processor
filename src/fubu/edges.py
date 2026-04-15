"""Read edge_list_labeled.csv — the social contact network.

CSV format:
  i,j,contacts,mentions,types
  123456789,987654321,5,2,[12322724, 8456192]

The `types` column contains a JSON-like list of packed LabelFlags integers,
one per contact event (with zeros filtered out).
"""

from __future__ import annotations

import ast
import csv
import os
from dataclasses import dataclass
from typing import Iterator

from fubu.labels import Labels, decode as decode_labels


@dataclass(slots=True)
class Edge:
    source: int
    target: int
    contacts: int
    mentions: int
    label_flags: list[int]

    @property
    def labels(self) -> list[Labels]:
        """Decode all label flags on this edge."""
        return [l for f in self.label_flags if (l := decode_labels(f)) is not None]


def iter_edges(path: str) -> Iterator[Edge]:
    """Iterate over edges from edge_list_labeled.csv."""
    with open(path, "r", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)  # skip header
        for row in reader:
            source = int(row[0])
            target = int(row[1])
            contacts = int(row[2])
            mentions = int(row[3])
            types_str = row[4] if len(row) > 4 else "[]"
            label_flags = ast.literal_eval(types_str) if types_str.strip() else []
            yield Edge(
                source=source,
                target=target,
                contacts=contacts,
                mentions=mentions,
                label_flags=label_flags,
            )


def load_edges_pandas(path: str):
    """Load edge list as a pandas DataFrame.

    Requires: pip install fubu[edges]
    """
    import pandas as pd

    df = pd.read_csv(path)
    df["types"] = df["types"].apply(lambda x: ast.literal_eval(x) if isinstance(x, str) and x.strip() else [])
    return df
