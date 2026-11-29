"""Command-line interface for exploring FUBU datasets."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timezone


def cmd_info(args):
    """Show dataset overview."""
    from fubu import load

    ds = load(args.path)
    info = ds.info()
    print(f"Dataset: {info['name']}")
    print(f"Path:    {info['path']}")
    print()

    if "status_count" in info:
        print(f"Statuses:        {info['status_count']:,}")
        print(f"Status chunks:   {info['status_chunks']}")

    if info.get("has_edge_list"):
        print(f"Edge list:       {info['edge_list_size_mb']} MB")

    print()
    print("Dictionaries:")
    for name in ("texts", "urls", "tags", "symbols", "lang", "locations", "mentions"):
        key = f"dict_{name}"
        print(f"  {name:12s}  {'yes' if info.get(key) else 'no'}")

    print()
    print("Indices:")
    for name in ("user_timeline_index", "temporal_index", "interaction_index"):
        print(f"  {name:25s}  {'yes' if info.get(f'has_{name}') else 'no'}")


def cmd_head(args):
    """Show first N statuses."""
    from fubu import load

    ds = load(args.path)
    n = args.n

    for i, status in enumerate(ds.statuses()):
        if i >= n:
            break
        ts = datetime.fromtimestamp(status.date, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        text = ds.text(status.text_id) or ""
        text_preview = text[:80] + "..." if len(text) > 80 else text
        print(f"[{status.type_name:13s}] {ts}  user={status.user_id}  id={status.main_id}")
        if text_preview:
            print(f"  {text_preview}")
        if status.has_labels:
            labels = status.labels
            print(f"  labels: sentiment={labels.sentiment}, toxic={labels.is_toxic}, "
                  f"conspiracy={labels.is_conspiracy}, misinfo={labels.is_misinfo}")
        print()


def cmd_stats(args, *, sentiment_reader=None, status_stream=None):
    """Show label statistics from statuses."""
    from collections import Counter

    from fubu import load
    from fubu.labels import SENTIMENT, TOXICITY_SEVERITY, BOT_LIKELIHOOD, decode

    statuses = load(args.path).statuses() if status_stream is None else status_stream
    limit = args.limit

    total = 0
    labeled = 0
    sentiment_counts = Counter()
    toxicity_counts = Counter()
    type_counts = Counter()
    conspiracy = 0
    misinfo = 0

    exclusions = Counter()
    for i, status in enumerate(statuses):
        if limit and i >= limit:
            break
        total += 1
        type_counts[status.type_name] += 1
        if sentiment_reader is not None:
            outcome = sentiment_reader(status)
            if outcome in SENTIMENT:
                sentiment_counts[outcome] += 1
            elif outcome in ('failed', 'missing', 'unknown_or_invalid', 'ambiguous'):
                exclusions[outcome] += 1
            else:
                raise ValueError("Unexpected sentiment reader outcome")
            continue
        if status.has_labels:
            labeled += 1
            labels = status.labels
            sentiment_counts[labels.sentiment] += 1
            toxicity_counts[labels.toxicity_severity] += 1
            if labels.is_conspiracy:
                conspiracy += 1
            if labels.is_misinfo:
                misinfo += 1

    if sentiment_reader is not None:
        return dict(statuses=total, sentiment_counts=dict(sentiment_counts + exclusions),
                    valid_sentiment_denominator=sum(sentiment_counts.values()))
    print(f"Total statuses scanned: {total:,}")
    print(f"Labeled:                {labeled:,} ({100*labeled/max(total,1):.1f}%)")
    print()
    print("Status types:")
    for t, c in type_counts.most_common():
        print(f"  {t:15s}  {c:>12,}  ({100*c/max(total,1):.1f}%)")
    print()
    if labeled:
        print("Sentiment:")
        for s in SENTIMENT:
            c = sentiment_counts[s]
            print(f"  {s:12s}  {c:>12,}  ({100*c/max(labeled,1):.1f}%)")
        print()
        print("Toxicity:")
        for s in TOXICITY_SEVERITY:
            c = toxicity_counts[s]
            print(f"  {s:12s}  {c:>12,}  ({100*c/max(labeled,1):.1f}%)")
        print()
        print(f"Conspiracy:  {conspiracy:,} ({100*conspiracy/max(labeled,1):.1f}%)")
        print(f"Misinfo:     {misinfo:,} ({100*misinfo/max(labeled,1):.1f}%)")


def cmd_timeline(args):
    """Show a user's timeline."""
    from fubu import load

    ds = load(args.path)
    entries = ds.user_timeline(args.user_id)
    if not entries:
        print(f"User {args.user_id} not found in index.")
        return

    print(f"User {args.user_id}: {len(entries)} entries")
    n = args.n
    for i, entry in enumerate(entries):
        if n and i >= n:
            print(f"... ({len(entries) - n} more)")
            break
        ts = datetime.fromtimestamp(entry.timestamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        print(f"  {ts}  offset={entry.status_offset}")


def cmd_interactions(args):
    """Show interactions for a tweet."""
    from fubu import load

    ds = load(args.path)
    interactions = ds.tweet_interactions(args.tweet_id)
    if not interactions:
        print(f"Tweet {args.tweet_id} has no indexed interactions.")
        return

    print(f"Tweet {args.tweet_id}: {len(interactions)} interactions")
    for ix in interactions:
        ts = datetime.fromtimestamp(ix.timestamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        print(f"  [{ix.type_name:25s}] {ts}  user={ix.user_id}  status={ix.status_id}")


def cmd_daily(args):
    """Show daily activity (status counts per day)."""
    from fubu import load

    ds = load(args.path)
    buckets = ds.daily_buckets()
    if not buckets:
        print("No temporal index found.")
        return

    print(f"{'Date':>12s}  {'Count':>12s}")
    print("-" * 26)
    for b in buckets:
        d = date.fromordinal(b.key + date(1970, 1, 1).toordinal())
        print(f"{d.isoformat():>12s}  {b.count:>12,}")


def cmd_release_info(args):
    """Show anonymized release metadata without loading Parquet tables."""
    from fubu import load_release

    release = load_release(args.path)
    info = release.info()
    print(f"Dataset: {info['dataset']}")
    print(f"Version: {info['version']}")
    print(f"Path:    {info['path']}")
    print()
    print("Tables:")
    for name, table in info["tables"].items():
        count = table["row_count"]
        count_text = f"{count:,}" if isinstance(count, int) else "unknown"
        print(f"  {name:12s}  {count_text:>14s}")
    print(f"\nAggregates: {len(info['aggregate_files'])}")
    print(f"Excluded fields documented: {len(info['excluded_fields'])}")


def main():
    parser = argparse.ArgumentParser(prog="fubu", description="Explore FUBU Twitter datasets")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("info", help="Show dataset overview")
    p.add_argument("path", help="Path to dataset directory")

    p = sub.add_parser("head", help="Show first N statuses")
    p.add_argument("path", help="Path to dataset directory")
    p.add_argument("-n", type=int, default=10, help="Number of statuses (default: 10)")

    p = sub.add_parser("stats", help="Show label statistics")
    p.add_argument("path", help="Path to dataset directory")
    p.add_argument("--limit", type=int, default=0, help="Max statuses to scan (0=all)")

    p = sub.add_parser("timeline", help="Show user timeline")
    p.add_argument("path", help="Path to dataset directory")
    p.add_argument("user_id", type=int, help="User ID to look up")
    p.add_argument("-n", type=int, default=20, help="Max entries to show")

    p = sub.add_parser("interactions", help="Show tweet interactions")
    p.add_argument("path", help="Path to dataset directory")
    p.add_argument("tweet_id", type=int, help="Tweet ID to look up")

    p = sub.add_parser("daily", help="Show daily activity")
    p.add_argument("path", help="Path to dataset directory")

    p = sub.add_parser("release-info", help="Show anonymized release metadata")
    p.add_argument("path", help="Path to anonymized release directory")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    commands = {
        "info": cmd_info,
        "head": cmd_head,
        "stats": cmd_stats,
        "timeline": cmd_timeline,
        "interactions": cmd_interactions,
        "daily": cmd_daily,
        "release-info": cmd_release_info,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
