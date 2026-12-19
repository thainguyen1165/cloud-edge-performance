import argparse
import copy
import json
import time
from pathlib import Path
from run import ROOT, run
from analyze_results import analyze


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats >= 1")
    base = json.loads((ROOT / "configs/cloud.json").read_text())
    folder = Path(args.output or ROOT / "results" / f"bottleneck_{time.time_ns()}")
    failures = 0
    for repeat in range(1, args.repeats + 1):
        for variant in (
            "baseline",
            "upgrade_access",
            "upgrade_wan",
            "move_bottleneck_access",
        ):
            config = copy.deepcopy(base)
            config.update(variant=variant, repeat=repeat)
            if variant == "upgrade_access":
                config["links"][0]["bandwidth_mbps"] *= 4
            elif variant == "upgrade_wan":
                config["links"][1]["bandwidth_mbps"] *= 4
            elif variant == "move_bottleneck_access":
                config["links"][0]["bandwidth_mbps"] = 3
                config["links"][1]["bandwidth_mbps"] = 20
            summary = run(config, "bulk", folder / "raw" / f"{variant}_{repeat}")
            failures += summary["failed"]
            print(
                f"{variant} repeat={repeat}: goodput={summary['receiver_goodput_mbps']}, "
                f"candidate={summary['bottleneck_candidate']}, failures={summary['failed']}",
                flush=True,
            )
    analyze(folder)
    print(f"Saved: {folder.resolve()}")
    if failures:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
