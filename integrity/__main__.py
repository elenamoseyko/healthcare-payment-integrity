"""Command line entry point. Run python -m integrity --help."""

import argparse
import json
from pathlib import Path

from .cms import load_claims
from .evaluation import run_claims
from .providers import run_provider
from .sources import prepare


def write(folder, name, data):
    path = folder / name
    tmp = path.with_suffix(".tmp")
    text = json.dumps(data, indent=2, allow_nan=False)
    if name == "examples.json":
        text = json.dumps(data, separators=(",", ":"), allow_nan=False)
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(path)
    print("Wrote", path, flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Run the CMS simulation and/or the independent Kaggle provider benchmark."
    )
    parser.add_argument("--track", choices=["cms", "provider", "both"], default="both")
    parser.add_argument("--cache", type=Path, default=Path(".cache/raw"))
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument(
        "--download",
        action="store_true",
        help="Fetch missing files from the pinned public URLs",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Write local test ranks and answer key (excluded from Git)",
    )
    parser.add_argument("--seed", type=int, default=842)
    parser.add_argument(
        "--rate",
        type=float,
        default=0.021,
        help="Target fraction of synthetic issues after injection",
    )
    args = parser.parse_args()
    if not 0 <= args.seed < 2**31 or not 0.001 <= args.rate <= 0.15:
        parser.error(
            "Choose a nonnegative 31-bit seed and an issue rate between 0.001 and 0.15"
        )
    hashes = prepare(args.cache, args.track, args.download)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.track != "cms":
        print("Kaggle • training providers only", flush=True)
        provider = run_provider(args.cache, args.seed)
        write(
            args.out,
            "provider.json",
            {"seed": args.seed, "sha256": hashes["kaggle.zip"], **provider},
        )
    if args.track != "provider":
        print("CMS • linking four claims files to enrollment", flush=True)
        base, audit = load_claims(args.cache)
        print("CMS • simulating issues and ranking weekly batches", flush=True)
        detail = args.out / "test_ranks.csv.gz" if args.details else None
        results, cases = run_claims(base, audit, args.seed, args.rate, detail)
        inputs = {n: h for n, h in hashes.items() if n != "kaggle.zip"}
        write(
            args.out,
            "cms.json",
            {"seed": args.seed, "rate": args.rate, "sha256": inputs, **results},
        )
        write(
            args.out, "examples.json", {"seed": args.seed, "rate": args.rate, **cases}
        )


if __name__ == "__main__":
    main()
