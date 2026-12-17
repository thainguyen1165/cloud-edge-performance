"""Tong hop CSV, CI bootstrap giua cac lan chay va bieu do SVG, khong can thu vien."""
import argparse
import html
import json
import statistics
from collections import defaultdict
from pathlib import Path
from src.metrics import bootstrap_mean_ci, describe, save_csv


def bars(path, title, unit, values):
    if not values:
        return
    width, row_height = 900, 44
    height = 90 + len(values)*row_height
    maximum = max(value for _, value in values) or 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#f8fafc"/>',
             '<g font-family="Segoe UI,Arial,sans-serif" fill="#0f172a">',
             f'<text x="24" y="32" font-size="20">{html.escape(title)}</text>',
             f'<text x="24" y="55" font-size="12">{html.escape(unit)}; mean across runs; see summary.csv for uncertainty</text>']
    for i, (label, value) in enumerate(values):
        y = 76 + i*row_height
        color = "#2563eb" if label.startswith("cloud") else "#0d9488"
        parts += [f'<text x="24" y="{y+18}" font-size="12">{html.escape(label)}</text>',
                  f'<rect x="325" y="{y}" width="{440*value/maximum:.2f}" height="26" rx="4" fill="{color}"/>',
                  f'<text x="{335+440*value/maximum:.2f}" y="{y+18}" font-size="12">{value:.3f}</text>']
    parts.append('</g></svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def analyze(folder):
    folder = Path(folder)
    groups, run_rows = defaultdict(list), []
    for path in sorted(folder.rglob("summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        config = json.loads(path.with_name("config.json").read_text(encoding="utf-8"))
        architecture, variant, kind = summary["scenario"], config.get("variant", "baseline"), summary["kind"]
        metrics = {"latency_ms_mean": summary["latency_ms"]["mean"],
                   "latency_ms_p95": summary["latency_ms"]["p95"],
                   "goodput_mbps": summary["receiver_goodput_mbps"],
                   "deadline_percent": summary["deadline_success_percent"],
                   "accuracy_percent": summary.get("classification_accuracy_percent"),
                   "processing_ms_mean": summary.get("processing_ms", {}).get("mean")}
        run_rows.append({"architecture": architecture, "variant": variant, "kind": kind,
                         "repeat": config.get("repeat", 1), "ai_mode": summary["ai_mode"], "failed": summary["failed"],
                         "candidate": summary["bottleneck_candidate"], **metrics})
        for metric, value in metrics.items():
            if value is not None:
                groups[(architecture, variant, kind, metric)].append(value)
    out = folder/"summary"
    figures = folder/"figures"
    out.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    aggregate = []
    for (architecture, variant, kind, metric), values in sorted(groups.items()):
        ci = bootstrap_mean_ci(values)
        aggregate.append({"architecture": architecture, "variant": variant,
                          "kind": kind, "metric": metric, "runs": len(values),
                          "mean": statistics.mean(values), "stdev": describe(values)["stdev"],
                          "ci95_low": ci[0] if ci else None, "ci95_high": ci[1] if ci else None})
    save_csv(out/"runs.csv", run_rows)
    save_csv(out/"summary.csv", aggregate)
    lookup = {(r["architecture"], r["variant"], r["kind"], r["metric"]): r["mean"] for r in aggregate}
    comparisons = []
    for (architecture, variant, kind, metric), cloud in lookup.items():
        edge = lookup.get(("edge", variant, kind, metric))
        if architecture == "cloud" and edge is not None:
            comparisons.append({"variant": variant, "kind": kind, "metric": metric,
                                "cloud": cloud, "edge": edge, "edge_minus_cloud": edge-cloud,
                                "edge_relative_change_percent": (edge-cloud)/cloud*100 if cloud else None})
    save_csv(out/"cloud_edge_comparison.csv", comparisons)
    interventions = []
    for row in aggregate:
        if row["kind"] != "bulk" or row["metric"] != "goodput_mbps" or not row["variant"].startswith("upgrade_"):
            continue
        baseline = lookup.get((row["architecture"], "baseline", "bulk", "goodput_mbps"))
        if baseline:
            interventions.append({"architecture": row["architecture"],
                                  "upgraded_link": row["variant"][8:],
                                  "baseline_goodput_mbps": baseline,
                                  "upgraded_goodput_mbps": row["mean"],
                                  "change_percent": (row["mean"]-baseline)/baseline*100})
    save_csv(out/"bottleneck_interventions.csv", interventions)
    for kind, metric, title, unit in [("probe", "latency_ms_mean", "Application RTT", "ms"),
                                     ("bulk", "goodput_mbps", "Receiver payload goodput", "Mbps"),
                                     ("ai", "latency_ms_mean", "AI response latency", "ms"),
                                     ("ai", "deadline_percent", "Requests meeting deadline", "%")]:
        values = [(r["architecture"]+" / "+r["variant"], r["mean"]) for r in aggregate
                  if r["kind"] == kind and r["metric"] == metric]
        bars(figures/f"{kind}_{metric}.svg", title, unit, values)
    report = ["# Experimental results", "", "These are local application-level simulation measurements.",
              "AI mode is recorded in runs.csv. ONNX uses the supplied CNN and real MNIST images; simulated uses a processing delay.",
              "", "| Architecture | Variant | Mode | Runs | Mean latency (ms) |",
              "|---|---|---|---:|---:|"]
    for row in aggregate:
        if row["metric"] == "latency_ms_mean":
            report.append(f"| {row['architecture']} | {row['variant']} | {row['kind']} | {row['runs']} | {row['mean']:.3f} |")
    report += ["", "CSV includes sample standard deviation and percentile-bootstrap 95% CI of run means (minimum 3 runs).",
               "Three runs give only exploratory uncertainty; use more independent repeats for the report.",
               "P95 aggregation is a mean of per-run P95 values, not a pooled P95.",
               "Failed requests remain in runs.csv and in the deadline denominator.",
               "RTT and latency statistics describe successful requests only; interpret alongside failures.",
               "Relative change = (Edge - Cloud) / Cloud. Negative latency change is an improvement.",
               "No conclusion about real deployed Cloud/Edge can be inferred from topology names alone."]
    (folder/"REPORT.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    return aggregate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    analyze(parser.parse_args().folder)
