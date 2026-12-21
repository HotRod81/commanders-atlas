#!/usr/bin/env python3
"""Commander's Atlas bulk importer. Python 3.10+, standard library only."""
import argparse
import gzip
import json
import os
import shutil
import tempfile
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal, InvalidOperation

API = 'https://api.scryfall.com/bulk-data'
HEADERS = {'User-Agent': 'CommandersAtlasImporter/0.1 (community reference project)', 'Accept': 'application/json'}


def request(url):
    return urllib.request.Request(url, headers=HEADERS)


def download_latest(path, bulk_type):
    with urllib.request.urlopen(request(API), timeout=60) as response:
        catalog = json.load(response)
    item = next((x for x in catalog['data'] if x['type'] == bulk_type), None)
    if not item:
        raise ValueError(f'Bulk type {bulk_type!r} unavailable')
    url = item.get('jsonl_download_uri')
    if not url:
        raise ValueError('Expected jsonl_download_uri in bulk metadata; inspect current Scryfall API format')
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request(url), timeout=120) as response, open(path, 'wb') as output:
        shutil.copyfileobj(response, output)
    return {'type': bulk_type, 'updated_at': item.get('updated_at'), 'source_url': url}


def records(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rt', encoding='utf-8') as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(f'Invalid JSONL line {line_number}: {error}') from error


def is_land(card):
    return 'Land' in card.get('type_line', '').split(' // ')[0].split(' — ')[0].split() or any(
        'Land' in face.get('type_line', '').split(' — ')[0].split() for face in card.get('card_faces', [])
    )


def identities(card):
    # Reversible cards may have face-level Oracle IDs, not a parent oracle_id.
    ids = [card['oracle_id']] if card.get('oracle_id') else []
    if not ids:
        ids = [face['oracle_id'] for face in card.get('card_faces', []) if face.get('oracle_id')]
    return sorted(set(ids)) or [f"printing:{card['id']}"]


def cents(value):
    if value is None or value == '':
        return None
    try:
        return int((Decimal(str(value)) * 100).quantize(Decimal('1')))
    except (InvalidOperation, ValueError):
        return None


def faces(card):
    return [{k: face.get(k) for k in ('name', 'type_line', 'oracle_text', 'mana_cost', 'colors', 'image_uris', 'oracle_id')}
            for face in card.get('card_faces', [])]


def printing(card, land_ids):
    return {
        'id': card['id'], 'land_ids': land_ids, 'name': card.get('name'),
        'set': card.get('set'), 'set_name': card.get('set_name'),
        'collector_number': card.get('collector_number'), 'lang': card.get('lang'),
        'released_at': card.get('released_at'), 'rarity': card.get('rarity'),
        'artist': card.get('artist'), 'layout': card.get('layout'),
        'finishes': card.get('finishes', []), 'digital': card.get('digital', False),
        'image_uris': card.get('image_uris'), 'card_faces': faces(card),
        'scryfall_uri': card.get('scryfall_uri'),
        'prices': {k: cents(v) if k in ('usd', 'usd_foil', 'usd_etched') else v
                   for k, v in card.get('prices', {}).items() if k in ('usd', 'usd_foil', 'usd_etched')},
    }


def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def build(source, output, bulk_type='all_cards', source_meta=None):
    lands = {}
    printings = {}
    stats = defaultdict(int)
      for card in records(source):
        stats['scanned'] += 1

        if card.get('lang') != 'en':
            continue

        if not is_land(card) or not card.get('id'):
            continue

        stats['land_printing_records'] += 1
        ids = identities(card)
        for identity in ids:
            if identity not in lands:
                lands[identity] = {
                    'id': identity, 'name': card.get('name'), 'type_line': card.get('type_line'),
                    'oracle_text': card.get('oracle_text'), 'color_identity': card.get('color_identity', []),
                    'produced_mana': card.get('produced_mana', []),
                    'legalities': card.get('legalities', {}), 'card_faces': faces(card),
                    'printing_ids': [], 'cycle_ids': [],
                }
            if card['id'] not in lands[identity]['printing_ids']:
                lands[identity]['printing_ids'].append(card['id'])
        printings[card['id']] = printing(card, ids)
    for land in lands.values():
        land['printing_ids'].sort()
    output.mkdir(parents=True, exist_ok=True)
    save_json(output / 'lands.json', sorted(lands.values(), key=lambda x: (x['name'] or '', x['id'])))
    save_json(output / 'printings.json', sorted(printings.values(), key=lambda x: x['id']))
    manifest = {
        'schema_version': '0.1.0', 'generated_at': datetime.now(timezone.utc).isoformat(),
        'source_type': bulk_type, 'source_metadata': source_meta or {},
        'counts': {'unique_land_identities': len(lands), 'printing_records': len(printings), **dict(stats)},
        'file_sizes_bytes': {name: (output / name).stat().st_size for name in ('lands.json', 'printings.json')},
        'notes': ['Cycle classifications are intentionally unassigned.',
                  'Prices are snapshot estimates, not live market quotes.',
                  'Identity grouping for reversible cards requires further manual review.',
                  'Land detection includes cards with any land face.'],
    }
    save_json(output / 'manifest.json', manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description='Import Scryfall land printings from compressed JSONL')
    parser.add_argument('--input', type=Path, help='Existing .jsonl.gz or .jsonl bulk file')
    parser.add_argument('--output', type=Path, default=Path('data'))
    parser.add_argument('--bulk-type', choices=('all_cards', 'default_cards'), default='all_cards')
    args = parser.parse_args()
    if args.input:
        if not args.input.is_file():
            parser.error(f'Input file not found: {args.input}')
        manifest = build(args.input, args.output, args.bulk_type)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'scryfall.jsonl.gz'
            print('Downloading current Scryfall bulk data...', flush=True)
            metadata = download_latest(source, args.bulk_type)
            manifest = build(source, args.output, args.bulk_type, metadata)
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
