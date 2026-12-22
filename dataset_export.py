"""Regenerate flat analysis tables without modifying native journals."""

import csv
import json
from pathlib import Path


def rows(path):
    if path.exists():
        with path.open() as f:
            for line in f:
                yield json.loads(line)


def tsv(path, records):
    records = list(records)
    if not records:
        return
    columns = list(dict.fromkeys(k for row in records for k in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns, delimiter="\t")
        writer.writeheader()
        for row in records:
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False)
                    if isinstance(v, (dict, list))
                    else v
                    for k, v in row.items()
                }
            )


def export_journal(path):
    """Two streaming passes: keep large observation and audio data off RAM."""
    columns = list(dict.fromkeys(k for row in rows(path) for k in row))
    if not columns:
        return
    with path.with_suffix(".tsv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns, delimiter="\t")
        writer.writeheader()
        for row in rows(path):
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False)
                    if isinstance(v, (dict, list))
                    else v
                    for k, v in row.items()
                }
            )


def export_tables(folder):
    folder = Path(folder)
    tsv(
        folder / "beh/trials.tsv",
        (
            json.loads(p.read_text())
            for p in sorted(folder.glob("result_*.json"))
        ),
    )
    tsv(
        folder / "beh/ratings.tsv",
        (
            json.loads(p.read_text())
            for p in sorted(folder.glob("result_*.json"))
            if json.loads(p.read_text()).get("kind") in ("ratings", "usability")
        ),
    )
    for name in ("trajectory", "input", "spatial_observations", "events"):
        path = folder / "beh" / (name + ".jsonl")
        export_journal(path)
    for filename in ("audio_segments", "audio_clock", "audio_events"):
        path = folder / "audio" / (filename + ".jsonl")
        export_journal(path)
