"""FUBU — Read and analyze FUBU Twitter datasets (v3 binary format)."""

from fubu.dataset import Dataset

__version__ = "0.1.0"


def load(path: str) -> Dataset:
    """Load a v3 dataset from a directory path.

    >>> import fubu
    >>> ds = fubu.load("/path/to/corona_v3")
    >>> for status in ds.statuses():
    ...     print(status.main_id)
    """
    return Dataset(path)
