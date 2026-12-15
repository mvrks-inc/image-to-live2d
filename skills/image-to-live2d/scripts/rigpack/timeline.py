"""Read the preview timelines that audition.py writes."""
import csv

FIELDS = ["start_s", "end_s_exclusive", "start_frame", "frames", "group", "Type", "file", "clip"]


def timeline_rows(stream):
    return csv.DictReader(stream, delimiter="\t")
