# FUBU - For Us By Us Dataset Reader

Python library for reading and analyzing FUBU V3 binary datasets and textless,
anonymized Parquet releases.

The V3 reader supports local research datasets with compact statuses, labels,
social contact networks, and binary indices. The release reader supports
de-identified public packages without requiring the full dataset in memory.

## Installation

```bash
pip install .                  # Core (numpy only)
pip install ".[edges]"         # + pandas for edge list DataFrames
pip install ".[release]"       # + pyarrow for anonymized releases
pip install ".[all]"           # + pandas, pyarrow, networkx, matplotlib
pip install -e ".[all]"        # Editable install for development
```

## Anonymized Release Quick Start

```python
import fubu

release = fubu.load_release("/path/to/epstein_v4_anon_zenodo_linked")
print(release.info())

# Tables are lazy PyArrow datasets. Project only the required columns.
statuses = release.table("statuses")
counts = statuses.count_rows()

# Stream batches rather than loading tens of millions of rows at once.
for batch in release.batches(
    "statuses",
    columns=["record_id", "created_month", "status_type", "annotation_id"],
):
    print(batch.num_rows)

# Selected aggregate CSV files are small and use the standard library reader.
monthly = release.aggregate_rows("monthly.csv")
```

The release tables are joined with release-only identifiers:

- `statuses.annotation_id` to `annotations.annotation_id`
- `relations.source_record_id` to `statuses.record_id`
- `relations.target_record_id` to `statuses.record_id`

Original platform IDs and source text are absent from the anonymized package,
and the library has no reverse mapping.

## V3 Quick Start

```python
import fubu

ds = fubu.load("/path/to/corona_v3")

# Stream through statuses (memory-efficient)
for status in ds.statuses():
    if status.has_labels and status.labels.is_conspiracy:
        print(ds.text(status.text_id))

# Resolve dictionary IDs to strings
text = ds.text(status.text_id)
tags = ds.resolve_hashtags(status)
lang = ds.language(status.language_id)

# Edge list as pandas DataFrame
edges = ds.edges_dataframe()

# Index queries (O(1) / O(log n))
timeline = ds.user_timeline(user_id=123456789)
day = ds.statuses_on_date(date(2020, 3, 15))
interactions = ds.tweet_interactions(tweet_id=987654321)
```

## CLI

```bash
fubu info /path/to/corona_v3          # Dataset overview
fubu head /path/to/corona_v3 -n 20    # First 20 statuses
fubu stats /path/to/corona_v3         # Label distribution
fubu daily /path/to/corona_v3         # Daily activity
fubu timeline /path/to/corona_v3 123  # User timeline
fubu interactions /path/to/corona_v3 456  # Tweet interactions
fubu release-info /path/to/anonymized_release  # Release manifest summary
```

## V3 Dataset Structure

A v3 dataset directory contains:

```
<dataset>_v3/
├── compact_statuses/          # Binary status records (chunk files: 000, 001, ...)
├── compact_statuses_sorted/   # Same, sorted chronologically
├── field_to_field_id/         # String → integer ID dictionaries
│   ├── texts/
│   ├── urls/
│   ├── tags/
│   ├── symbols/
│   ├── lang/
│   ├── locations/
│   └── mentions/
├── edge_list_labeled.csv      # Social contact network
├── user_timeline_index/       # O(1) user timeline lookup
├── temporal_index/            # O(1) date/hour status lookup
└── interaction_index/         # O(log n) tweet interaction lookup
```

## Binary Format

All binary files use **big-endian** byte order (Java default).

### Status Records

Variable-length records with a 40-byte common prefix:

| Field | Type | Description |
|-------|------|-------------|
| mainId | int64 | Tweet ID |
| userId | int64 | Author user ID |
| date | int64 | Unix timestamp (seconds) |
| location | int32 | Location dictionary ID (-1 = none) |
| text | int32 | Text dictionary ID (-1 = none) |
| language | int32 | Language dictionary ID (-1 = none) |
| labels | int32 | Packed 32-bit LabelFlags (0 = unlabeled) |

Followed by variable-length arrays (hashtags, urls, symbols), a type tag (int16), and type-specific fields.

**Status types**: Tweet (1), Retweet (2), Reply (3), Quote (4), QuoteInReply (5)

### LabelFlags (32-bit packed)

| Bits | Field | Values |
|------|-------|--------|
| 0-1 | sentiment | negative(0), neutral(1), positive(2) |
| 2-3 | toxicity_severity | none(0), mild(1), moderate(2), severe(3) |
| 4-6 | bot_likelihood | definitely_not(0) .. definitely_bot(4) |
| 7 | is_conspiracy | boolean |
| 8 | is_misinfo | boolean |
| 9 | has_labels | boolean |
| 10-13 | conspiracy_type | none(0), reports(1), implies(2), debunks(3), questions(4) |
| 14-17 | misinfo_type | none(0), false_claim(1), misleading(2), out_of_context(3), satire(4), unverified(5) |
| 18-21 | frame_type | none(0), corruption(1), rights(2), safety(3), economy(4), morality(5), fairness(6), health(7), other(15) |
| 22 | mobilization | boolean |
| 23-25 | persuasive_strength | none(0), weak(1), moderate(2), strong(3) |
| 26-29 | moral_emotion | none(0), self_condemning(1), self_praising(2), other_condemning(3), other_praising(4) |

### Edge List CSV

```
i,j,contacts,mentions,types
123456789,987654321,5,2,[12322724, 8456192]
```

The `types` column contains packed LabelFlags integers — one per contact event.

## License

MIT
