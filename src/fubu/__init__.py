"""Read and analyze FUBU V3 and anonymized release datasets."""

from fubu.dataset import Dataset
from fubu.release import AnonymizedRelease, load_release

__version__ = "0.2.0"

__all__ = ["AnonymizedRelease", "Dataset", "load", "load_release"]


def load(path: str) -> Dataset:
    """Load a v3 dataset from a directory path.

    >>> import fubu
    >>> ds = fubu.load("/path/to/corona_v3")
    >>> for status in ds.statuses():
    ...     print(status.main_id)
    """
    return Dataset(path)
