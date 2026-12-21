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

    if value is None or value
