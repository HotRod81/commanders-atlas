# Commander's Atlas: Scryfall Importer v0.1

A **prototype** importer for the Commander's Atlas public MTG land reference site. Python 3.10+; no external packages required.

## Quick start

From this folder:

```bash
python import_scryfall.py --output data
```

This fetches the latest `all_cards` bulk archive (every language) from Scryfall and generates `data/lands.json`, `data/printings.json`, and `data/manifest.json`. The archive is downloaded to a temporary folder and removed after processing. This may require several hundred MB of bandwidth and considerable disk/memory/time. Use `--bulk-type default_cards` for a smaller English-first initial run (does **not** include every language printing).

For an existing Scryfall `.jsonl.gz` file:

```bash
python import_scryfall.py --input path/to/all-cards.jsonl.gz --output data
```

Run tests:

```bash
python -m unittest discover -s tests -v
```

## Scope and limitations

- A card qualifies if its main type line or any face contains the `Land` type. This intentionally includes modal double-faced cards with a land face.
- The importer groups normal reprints by `oracle_id`. Reversible cards with face-level Oracle IDs can map to multiple land identities and need manual validation.
- Printing records are keyed by Scryfall `id`. All-language bulk is required for every available language; language variants may have distinct IDs.
- USD paper prices are integer cents, `null` when unavailable. No daily history is recorded yet.
- `cycle_ids` are empty until the separate curated land-cycle classification is integrated.
- `produced_mana` and `color_identity` are copied independently; neither is sufficient by itself for a fully rules-accurate Commander land finder.
- The generated JSON is **not** a finalized schema or a guarantee of every possible special layout being modeled correctly.
- No inventory fields or user accounts.

## Data policy

Scryfall bulk data is periodically refreshed, and prices are approximate snapshots rather than live quotes. Review [Scryfall API policies](https://scryfall.com/docs/api) and [bulk documentation](https://scryfall.com/docs/api/bulk-data) before publishing. Do not commit raw bulk archives or publish this as a plain Scryfall mirror; the site must add value via land classification and Commander tools.

## GitHub upload

Upload `import_scryfall.py`, `README.md`, `.gitignore`, and `tests/test_importer.py` to `HotRod81/commanders-atlas`. The `data/` output is intentionally ignored until we choose a static hosting and data deployment strategy.
