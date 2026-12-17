import random
from analyze_results import analyze
import hashlib
import importlib.metadata
from src.dataset import asset_path, samples
import argparse
import copy
import json
import math
import platform
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from src.client import run_clients
from src.metrics import Recorder, describe, save_csv, save_json
from src.relay import Relay
from src.server import Server

ROOT = Path(__file__).resolve().parent


def validate(config):
    def positive(value, label, zero=False):
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or (value < 0 if zero else value <= 0)
        ):
            raise ValueError(f"{label}: gia tri khong hop le")

    if not config.get("links"):
        raise ValueError("Can it nhat mot lien ket")
    names = [link["name"] for link in config["links"]]
    if len(set(names)) != len(names):
        raise ValueError("Ten lien ket phai khac nhau")
    for link in config["links"]:
        positive(link["bandwidth_mbps"], "bandwidth_mbps")
        positive(link["latency_ms"], "latency_ms", zero=True)
        if (
            type(link.get("queue_frames", 64)) is not int
            or link.get("queue_frames", 64) < 1
        ):
            raise ValueError("queue_frames phai la so nguyen duong")
    work = config["workload"]
    for field in ("clients", "requests", "payload_bytes", "window"):
        if type(work[field]) is not int or work[field] < 1:
            raise ValueError(f"{field} phai la so nguyen duong")
    if type(work["warmup_requests"]) is not int or work["warmup_requests"] < 0:
        raise ValueError("warmup_requests phai la so nguyen khong am")
    if work["payload_bytes"] > 16 * 1024 * 1024:
        raise ValueError("payload_bytes toi da 16 MiB")
    positive(work["timeout_s"], "timeout_s")
    positive(work["deadline_ms"], "deadline_ms")
    positive(work.get("rate_rps", 0), "rate_rps", zero=True)
    positive(config["ai"].get("processing_ms", 0), "processing_ms", zero=True)
    workers = config["ai"].get("workers", 1)
    if type(workers) is not int or workers < 1:
        raise ValueError("ai.workers phai la so nguyen duong")


def summarize(config, kind, requests, links, server):
    rows = [r for r in requests if r["phase"] == "measure"]
    ok = [r for r in rows if r["status"] == "ok"]
    stats = describe([r["latency_ms"] for r in ok])
    labelled = [r for r in ok if r.get("true_label") is not None and r.get("prediction") is not None]
    received = [r for r in server if r.get("phase") == "measure" and r.get("kind") == kind]
    duration, goodput = None, None
    sent_rows = [r for r in rows if r.get("sent_ns") is not None]
    if sent_rows and received:
        # Tat ca thanh phan chay cung host, cung mien dong ho monotonic.
        duration = (max(r["receiver_ns"] for r in received)-min(r["sent_ns"] for r in sent_rows))/1e9
        if duration > 0:
            goodput = sum(r["payload_bytes"] for r in received)*8/duration/1e6
    link_stats = []
    for link in config["links"]:
        selected = [r for r in links if r["link"] == link["name"] and
                    r["direction"] == "up" and r["phase"] == "measure" and r["status"] == "ok"]
        if not selected:
            continue
        interval = (max(r["tx_end_ns"] for r in selected)-min(r["tx_start_ns"] for r in selected))/1e9
        nominal_busy = sum(r["target_serialization_ms"] for r in selected)/1000
        utilization = min(1, nominal_busy/interval) if interval else 0
        queues = describe([r["queue_ms"] for r in selected])
        link_stats.append({"link": link["name"], "configured_mbps": link["bandwidth_mbps"],
                           "nominal_busy_fraction": utilization,
                           "queue_ms_mean": queues["mean"], "queue_ms_p95": queues["p95"],
                           "framed_mbps": sum(r["frame_bytes"] for r in selected)*8/interval/1e6
                           if interval else None})
    # Chi de xuat ung vien khi bulk co tai du lon; can sweep de kiem chung.
    evidence = [r for r in link_stats if r["nominal_busy_fraction"] >= .5 and r["queue_ms_p95"] >= 1]
    candidate = max(evidence, key=lambda r: r["queue_ms_p95"])["link"] if kind == "bulk" and evidence else None
    return {"scenario": config["name"], "kind": kind, "ai_mode": config["ai"]["mode"],
            "attempted": len(rows), "successful": len(ok), "failed": len(rows)-len(ok),
            "latency_ms": stats,
            "labelled_successful": len(labelled),
            "classification_accuracy_percent": 100*sum(r["correct"] for r in labelled)/len(labelled) if labelled else None,
            "processing_ms": describe([r["processing_ms"] for r in ok]),
            "server_queue_ms": describe([r["server_queue_ms"] for r in ok]),
            "scheduled_latency_ms": describe([r["scheduled_latency_ms"] for r in ok]),
            "deadline_success_percent": 100*sum(r["deadline_met"] for r in rows)/len(rows)
            if rows and kind == "ai" else None,
            "receiver_payload_bytes": sum(r["payload_bytes"] for r in received),
            "receiver_transfer_window_s": duration,
            "receiver_goodput_mbps": goodput if kind == "bulk" else None,
            "link_statistics": link_stats,
            "bottleneck_candidate": candidate,
            "bottleneck_status": "candidate_requires_intervention" if candidate else "insufficient_evidence",
            "goodput_definition": "Received payload bits / (last receive - first request send); includes pipeline fill, excludes warmup; local shared clock only",
            "latency_definition": "Application echo RTT for probe; send-to-response for AI; bulk ACK latency otherwise"}


def run(config, kind, destination):
    config = copy.deepcopy(config)
    validate(config)
    if kind == "ai":
        # Doc/kiem tra du lieu truoc khi tao socket va bat dau do thoi gian.
        for client in range(config["workload"]["clients"]):
            samples(config, client, "warmup", kind)
            samples(config, client, "measure", kind)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    save_json(destination/"config.json", config)
    if config["ai"]["mode"] == "onnx":
        paths = {"model": config["ai"]["model_path"]}
        paths.update({k: config["dataset"][k] for k in ("images_path", "labels_path")})
        save_json(destination/"artifacts.json", {
            "sha256": {k: hashlib.sha256(asset_path(v).read_bytes()).hexdigest() for k, v in paths.items()},
            "packages": {k: importlib.metadata.version(k) for k in ("numpy", "onnxruntime")}})
    save_json(destination/"environment.json", {"python": sys.version, "platform": platform.platform(),
              "processor": platform.processor(), "utc": datetime.now(timezone.utc).isoformat(),
              "clock": vars(time.get_clock_info("perf_counter")),
              "deployment": "localhost TCP; all services in threads in one process"})
    stop = threading.Event()
    request_log, link_log, server_log = Recorder(), Recorder(), Recorder()
    services = []
    try:
        server = Server(stop, config["ai"], server_log).start()
        services.append(server)
        address = server.address
        for link in reversed(config["links"]):
            relay = Relay(stop, address, link, link_log).start()
            services.append(relay)
            address = relay.address
        if config["workload"]["warmup_requests"]:
            run_clients(address, config, "warmup", kind, request_log)
        run_clients(address, config, "measure", kind, request_log)
    finally:
        stop.set()
        for service in reversed(services):
            service.close()
        save_csv(destination/"requests.csv", request_log.rows)
        save_csv(destination/"links.csv", link_log.rows)
        save_csv(destination/"server.csv", server_log.rows)
    summary = summarize(config, kind, request_log.rows, link_log.rows, server_log.rows)
    save_json(destination/"summary.json", summary)
    return summary



def variants(base, sweep):
    yield "baseline", base, ["probe", "bulk", "ai"]
    if not sweep:
        return
    for size in (4096, 131072):
        cfg = copy.deepcopy(base)
        cfg["workload"]["payload_bytes"] = size
        yield f"payload_{size}", cfg, ["bulk"] if base["ai"]["mode"] == "onnx" else ["bulk", "ai"]
    for clients in (2, 4):
        cfg = copy.deepcopy(base)
        cfg["workload"]["clients"] = clients
        yield f"clients_{clients}", cfg, ["bulk", "ai"]
    for latency in (5, 30):
        cfg = copy.deepcopy(base)
        cfg["links"][-1]["latency_ms"] = latency
        yield f"last_latency_{latency}", cfg, ["probe", "bulk", "ai"]
    for rate in (5, 50):
        cfg = copy.deepcopy(base)
        cfg["workload"]["rate_rps"] = rate
        yield f"rate_{rate}", cfg, ["ai"]
    for processing in (1, 40):
        if base["ai"]["mode"] == "onnx":
            continue
        cfg = copy.deepcopy(base)
        cfg["ai"]["processing_ms"] = processing
        yield f"processing_{processing}", cfg, ["ai"]
    # Moi lan tang DUNG MOT link, dung so lieu goodput de kiem chung ung vien.
    for index, link in enumerate(base["links"]):
        cfg = copy.deepcopy(base)
        cfg["links"][index]["bandwidth_mbps"] *= 4
        yield f"upgrade_{link['name']}", cfg, ["bulk"]
    if len(base["links"]) > 1:
        cfg = copy.deepcopy(base)
        cfg["links"][0]["bandwidth_mbps"] = 3
        cfg["links"][-1]["bandwidth_mbps"] = 20
        yield "move_bottleneck_access", cfg, ["bulk"]



def main():
    parser = argparse.ArgumentParser(description="Chay thi nghiem Cloud/Edge; mac dinh AI MNIST that.")
    parser.add_argument("--config", help="Chay mot thi nghiem theo file JSON")
    parser.add_argument("--mode", choices=["mnist", "simulated"], default="mnist",
                        help="Che do bo so sanh; --config su dung mode trong JSON")
    parser.add_argument("--kind", choices=["all", "probe", "bulk", "ai"],
                        help="Mac dinh ai; neu --sweep thi mac dinh all")
    parser.add_argument("--repeats", type=int, default=3, help="So lan lap moi kich ban trong bo so sanh")
    parser.add_argument("--sweep", action="store_true", help="Khao sat nhieu kich ban")
    parser.add_argument("--quick", action="store_true", help="12 request do, 2 request warmup")
    parser.add_argument("--output", help="Thu muc ket qua moi")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats >= 1")
    if args.config and args.sweep:
        parser.error("--config chay mot thi nghiem; khong ket hop --sweep")
    kind = args.kind or ("all" if args.sweep else "ai")
    if args.config:
        if kind == "all":
            parser.error("--config can mot --kind: probe, bulk hoac ai")
        path = Path(args.config)
        if not path.is_absolute() and not path.exists():
            path = ROOT / path
        config = json.loads(path.read_text(encoding="utf-8"))
        if args.quick:
            config["workload"].update(requests=12, warmup_requests=2)
        output = args.output or ROOT/"results/raw"/f"{config['name']}_{kind}_{time.time_ns()}"
        summary = run(config, kind, output)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"Saved: {Path(output).resolve()}")
        if summary["failed"]:
            raise SystemExit(2)
        return
    destination = Path(args.output or ROOT/"results"/f"{args.mode}_{time.time_ns()}")
    jobs = []
    for architecture in ("cloud", "edge"):
        suffix = "_mnist" if args.mode == "mnist" else ""
        base = json.loads((ROOT/f"configs/{architecture}{suffix}.json").read_text(encoding="utf-8"))
        if args.quick:
            base["workload"].update(requests=12, warmup_requests=2)
        for variant, config, kinds in variants(base, args.sweep):
            for repeat in range(1, args.repeats+1):
                for selected_kind in kinds:
                    if kind != "all" and selected_kind != kind:
                        continue
                    cfg = copy.deepcopy(config)
                    cfg.update(variant=variant, repeat=repeat)
                    jobs.append((architecture, variant, repeat, selected_kind, cfg))
    random.Random(42).shuffle(jobs)
    failures = 0
    for i, (architecture, variant, repeat, selected_kind, config) in enumerate(jobs, 1):
        name = f"{architecture}__{variant}__{selected_kind}__{repeat}"
        print(f"[{i}/{len(jobs)}] {name}", flush=True)
        summary = run(config, selected_kind, destination/"raw"/name)
        failures += summary["failed"]
    analyze(destination)
    print(f"Saved: {destination.resolve()}; failed requests: {failures}")
    if failures:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
