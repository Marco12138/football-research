#!/usr/bin/env python3
"""Download one explicitly allow-listed public football dataset."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANALYTICS_ROOT = PROJECT_ROOT / "analytics"
if str(ANALYTICS_ROOT) not in sys.path:
    sys.path.insert(0, str(ANALYTICS_ROOT))

from football_analytics.providers.download import download_open_dataset


ALIASES = {
    ("statsbomb", "2022"): "statsbomb-world-cup-2022",
    ("metrica", "1"): "metrica-sample-game-1",
    ("metrica", "2"): "metrica-sample-game-2",
    ("skillcorner", "1886347"): "skillcorner-match-1886347",
    ("skillcorner", "1899585"): "skillcorner-match-1899585",
    ("skillcorner", "1925299"): "skillcorner-match-1925299",
    ("skillcorner", "1953632"): "skillcorner-match-1953632",
    ("skillcorner", "1996435"): "skillcorner-match-1996435",
    ("skillcorner", "2006229"): "skillcorner-match-2006229",
    ("skillcorner", "2011166"): "skillcorner-match-2011166",
    ("skillcorner", "2017461"): "skillcorner-match-2017461",
    ("skillcorner", "2015213"): "skillcorner-match-2015213",
    ("skillcorner", "2013725"): "skillcorner-match-2013725",
    ("statsbomb", "3930166"): "statsbomb-euro-2024-3930166",
    ("statsbomb", "3930159"): "statsbomb-euro-2024-3930159",
    ("openfootball", "2026"): "openfootball-world-cup-2026",
}


def main() -> None:
    """Parse a conservative CLI and download only public allow-listed files."""
    parser = argparse.ArgumentParser(
        description=(
            "User-triggered downloader for public football samples. "
            "Large files are stored under data/downloads and ignored by Git."
        )
    )
    parser.add_argument("--dataset")
    parser.add_argument("--provider")
    parser.add_argument("--competition")
    parser.add_argument("--season")
    parser.add_argument("--sample-game")
    parser.add_argument("--match-id")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    dataset_id = args.dataset
    if not dataset_id:
        key_value = args.season or args.sample_game or args.match_id
        dataset_id = ALIASES.get((str(args.provider), str(key_value)))
    if not dataset_id:
        parser.error(
            "Use --dataset, or a supported provider with --season, "
            "--sample-game, or --match-id."
        )

    print(f"Dataset: {dataset_id}")
    print(
        "This command downloads only files explicitly published by the source "
        "repository. It does not access paid, login-gated, or restricted APIs."
    )
    result = download_open_dataset(dataset_id, PROJECT_ROOT, force=args.force)
    print(result["attribution"])
    print(result["size_note"])
    print(f"Downloaded: {len(result['downloaded'])}")
    print(f"Reused valid cache: {len(result['reused'])}")
    for path in [*result["downloaded"], *result["reused"]]:
        print(path)


if __name__ == "__main__":
    main()
