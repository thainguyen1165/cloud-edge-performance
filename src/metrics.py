import csv
import json
import math
import random
import statistics
import threading
from pathlib import Path


class Recorder:
    def __init__(self):
        self.rows = []
        self.lock = threading.Lock()

    def add(self, **row):
        with self.lock:
            self.rows.append(row)


def save_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        if fields:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                   allow_nan=False), encoding="utf-8")


def percentile(values, p):
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lo, hi = math.floor(position), math.ceil(position)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def describe(values):
    if not values:
        return {"n": 0, "mean": None, "stdev": None, "p50": None,
                "p95": None, "p99": None}
    return {"n": len(values), "mean": statistics.mean(values),
            "stdev": statistics.stdev(values) if len(values) > 1 else 0,
            **{f"p{p}": percentile(values, p / 100) for p in (50, 95, 99)}}


def bootstrap_mean_ci(values, seed=42):
    # Don vi lay mau la MOT LAN CHAY, khong phai tung request tuong quan.
    if len(values) < 3:
        return None
    rng = random.Random(seed)
    means = [statistics.mean(rng.choices(values, k=len(values))) for _ in range(2000)]
    return [percentile(means, .025), percentile(means, .975)]
