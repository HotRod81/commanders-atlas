#!/usr/bin/env python3
"""Commander's Atlas Scryfall importer.

Imports English-language MTG land printings from Scryfall bulk data.
Python 3.10+; standard library only.
"""

import argparse
import gzip
import json
import shutil
import tempfile
import urllib.request

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


API = "https://api.scryfall.com/bulk-data"

HEADERS = {
    "User-Agent": "CommandersAtlasImporter/0.2 (community reference project)",
    "Accept": "application/json",
}


def request(url):
    """Create a request with Scryfall-compatible headers."""
    return urllib.request.Request(url, headers=HEADERS)


def download_latest(path, bulk_type):
    """Download the latest Scryfall bulk dataset."""

    with urllib.request.urlopen(request(API), timeout=60) as response:
        catalog = json.load(response)

    item = next(
        (
            entry
            for entry in catalog["data"]
            if entry["type"] == bulk_type
        ),
        None,
    )

    if item is None:
        raise ValueError(
            f"Bulk dataset '{bulk_type}' is unavailable."
        )

    url = item.get("jsonl_download_uri")

    if not url:
        raise ValueError(
            "Scryfall bulk metadata did not provide jsonl_download_uri."
        )

    path.parent.mkdir(parents=True, exist_ok=True)

    with urllib.request.urlopen(request(url), timeout=120) as response:
        with open(path, "wb") as output:
            shutil.copyfileobj(response, output)

    return {
        "type": bulk_type,
        "updated_at": item.get("updated_at"),
        "source_url": url,
    }


def records(path):
    """Stream JSONL records without loading the entire file."""

    opener = gzip.open if str(path).endswith(".gz") else open

    with opener(path, "rt", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):

            if not line.strip():
                continue

            try:
                yield json.loads(line)

            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSONL line {line_number}: {error}"
                ) from error


def is_land(card):
    """Identify cards with a land type on any face."""

    type_line = card.get("type_line", "")

    main_type = type_line.split(" // ")[0]
    main_type = main_type.split(" — ")[0]

    if "Land" in main_type.split():
        return True

    for face in card.get("card_faces", []):
        face_type = face.get("type_line", "")
        face_type = face_type.split(" — ")[0]

        if "Land" in face_type.split():
            return True

    return False


def identities(card):
    """Return the Oracle identities associated with a printing."""

    if card.get("oracle_id"):
        return [card["oracle_id"]]

    face_ids = [
        face["oracle_id"]
        for face in card.get("card_faces", [])
        if face.get("oracle_id")
    ]

    if face_ids:
        return sorted(set(face_ids))

    return [f"printing:{card['id']}"]


def cents(value):
    """Convert USD prices to integer cents."""

    if value is None or value == "":
        return None

    try:
        return int(
            (Decimal(str(value)) * 100).quantize(Decimal("1"))
        )

    except (InvalidOperation, ValueError):
        return None


def faces(card):
    """Extract relevant information from card faces."""

    fields = (
        "name",
        "type_line",
        "oracle_text",
        "mana_cost",
        "colors",
        "image_uris",
        "oracle_id",
    )

    return [
        {
            field: face.get(field)
            for field in fields
        }
        for face in card.get("card_faces", [])
    ]


def printing(card, land_ids):
    """Create a printing record."""

    prices = card.get("prices") or {}

    return {
        "id": card["id"],
        "land_ids": land_ids,
        "name": card.get("name"),
        "set": card.get("set"),
        "set_name": card.get("set_name"),
        "collector_number": card.get("collector_number"),
        "lang": card.get("lang"),
        "released_at": card.get("released_at"),
        "rarity": card.get("rarity"),
        "artist": card.get("artist"),
        "layout": card.get("layout"),
        "finishes": card.get("finishes", []),
        "digital": card.get("digital", False),
        "image_uris": card.get("image_uris"),
        "card_faces": faces(card),
        "scryfall_uri": card.get("scryfall_uri"),
        "prices": {
            "usd": cents(prices.get("usd")),
            "usd_foil": cents(prices.get("usd_foil")),
            "usd_etched": cents(prices.get("usd_etched")),
        },
    }


def save_json(path, data):
    """Write compact JSON output."""

    with open(path, "w", encoding="utf-8") as output:
        json.dump(
            data,
            output,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )


def build(source, output, bulk_type="default_cards", source_meta=None):
    """Build the English-only Commander's Atlas database."""

    lands = {}
    printings = {}
    stats = defaultdict(int)

    for card in records(source):

        stats["scanned"] += 1

        # ENGLISH-ONLY FILTER
        if card.get("lang") != "en":
            stats["non_english_skipped"] += 1
            continue

        # LAND FILTER
        if not is_land(card) or not card.get("id"):
            continue

        stats["land_printing_records"] += 1

        ids = identities(card)

        for identity in ids:

            if identity not in lands:
                lands[identity] = {
                    "id": identity,
                    "name": card.get("name"),
                    "type_line": card.get("type_line"),
                    "oracle_text": card.get("oracle_text"),
                    "color_identity": card.get("color_identity", []),
                    "produced_mana": card.get("produced_mana", []),
                    "legalities": card.get("legalities", {}),
                    "card_faces": faces(card),
                    "printing_ids": [],
                    "cycle_ids": [],
                }

            if card["id"] not in lands[identity]["printing_ids"]:
                lands[identity]["printing_ids"].append(card["id"])

        printings[card["id"]] = printing(card, ids)

    for land in lands.values():
        land["printing_ids"].sort()

    output.mkdir(parents=True, exist_ok=True)

    lands_file = output / "lands.json"
    printings_file = output / "printings.json"
    manifest_file = output / "manifest.json"

    save_json(
        lands_file,
        sorted(
            lands.values(),
            key=lambda land: (
                land["name"] or "",
                land["id"],
            ),
        ),
    )

    save_json(
        printings_file,
        sorted(
            printings.values(),
            key=lambda item: item["id"],
        ),
    )

    manifest = {
        "schema_version": "0.2.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_type": bulk_type,
        "source_metadata": source_meta or {},
        "language_filter": "en",
        "counts": {
            "unique_land_identities": len(lands),
            "printing_records": len(printings),
            **dict(stats),
        },
        "file_sizes_bytes": {
            "lands.json": lands_file.stat().st_size,
            "printings.json": printings_file.stat().st_size,
        },
        "notes": [
            "Only English-language printings are included.",
            "Land-cycle classifications are not yet assigned.",
            "Prices are estimates rather than live market quotes.",
            "Reversible cards require additional identity validation.",
            "Cards with a land face are included.",
        ],
    }

    save_json(manifest_file, manifest)

    return manifest


def main():
    """Command-line entry point."""

    parser = argparse.ArgumentParser(
        description="Import English MTG lands from Scryfall bulk data."
    )

    parser.add_argument(
        "--input",
        type=Path,
        help="Existing .jsonl.gz or .jsonl bulk file",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data"),
    )

    parser.add_argument(
        "--bulk-type",
        choices=("all_cards", "default_cards"),
        default="default_cards",
    )

    args = parser.parse_args()

    if args.input:

        if not args.input.is_file():
            parser.error(
                f"Input file not found: {args.input}"
            )

        manifest = build(
            args.input,
            args.output,
            args.bulk_type,
        )

    else:

        with tempfile.TemporaryDirectory() as temporary:

            source = Path(temporary) / "scryfall.jsonl.gz"

            print(
                "Downloading current Scryfall bulk data...",
                flush=True,
            )

            metadata = download_latest(
                source,
                args.bulk_type,
            )

            manifest = build(
                source,
                args.output,
                args.bulk_type,
                metadata,
            )

    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
