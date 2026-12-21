#!/usr/bin/env python3
"""Match Commander's Atlas cycle members to Scryfall Oracle identities.

Python 3.10+, standard library only. Does not call an API or change input files.
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def normalize(name):
    """Normalize typography/spacing, but do not fuzzy-match different names."""
    name = unicodedata.normalize('NFKC', str(name or ''))
    name = name.replace('\u2019', "'").replace('\u2018', "'")
    return re.sub(r'\s+', ' ', name).strip().casefold()


def names_for_land(land):
    names = [land.get('name')]
    for face in land.get('card_faces') or []:
        if isinstance(face, dict):
            names.append(face.get('name'))
    return {normalize(n) for n in names if n}


def build_index(lands):
    index = defaultdict(set)
    for land in lands:
        oracle_id = land.get('id')
        if not oracle_id or str(oracle_id).startswith('printing:'):
            continue  # No reliable Oracle identity to attach.
        for name in names_for_land(land):
            index[name].add(oracle_id)
    return index


def match(registry, lands):
    if registry.get('language') != 'en':
        raise ValueError('Expected an English-only cycle registry (language=en).')
    if not isinstance(registry.get('cycles'), list):
        raise ValueError('Registry must contain a cycles array.')
    if not isinstance(lands, list):
        raise ValueError('Scryfall lands.json must be an array.')
    index = build_index(lands)
    results = {'matched': [], 'unmatched': [], 'ambiguous': [], 'conflicts': []}
    for cycle in registry['cycles']:
        for member in cycle.get('members', []):
            name = member.get('name')
            key = normalize(name)
            matches = sorted(index.get(key, []))
            record = {'cycle_id': cycle.get('id'), 'name': name}
            existing = member.get('oracle_id')
            if not matches:
                results['unmatched'].append(record)
            elif len(matches) > 1:
                results['ambiguous'].append({**record, 'candidate_oracle_ids': matches})
            elif existing and existing != matches[0]:
                results['conflicts'].append({**record, 'existing_oracle_id': existing,
                                             'matched_oracle_id': matches[0]})
            else:
                member['oracle_id'] = matches[0]
                results['matched'].append({**record, 'oracle_id': matches[0]})
    return registry, results


def main():
    parser = argparse.ArgumentParser(description='Resolve land-cycle members to Scryfall Oracle IDs')
    parser.add_argument('--registry', type=Path, default=Path('land_cycles.json'))
    parser.add_argument('--lands', type=Path, default=Path('data/lands.json'))
    parser.add_argument('--output', type=Path, default=Path('land_cycles.matched.json'))
    parser.add_argument('--report', type=Path, default=Path('land_cycle_match_report.json'))
    args = parser.parse_args()
    if args.output.resolve() in (args.registry.resolve(), args.lands.resolve()):
        parser.error('Output must not overwrite input files.')
    if args.report.resolve() in (args.registry.resolve(), args.lands.resolve(), args.output.resolve()):
        parser.error('Report must use a separate filename.')
    try:
        registry = json.loads(args.registry.read_text(encoding='utf-8'))
        lands = json.loads(args.lands.read_text(encoding='utf-8'))
        registry, results = match(registry, lands)
        registry['updated_at'] = datetime.now(timezone.utc).isoformat()
        summary = {key: len(value) for key, value in results.items()}
        report = {'summary': summary, 'details': results,
                  'note': 'Only unique exact-name matches are accepted. Review unmatched, ambiguous, and conflicting entries.'}
        for path, data in ((args.output, registry), (args.report, report)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(summary, indent=2))
        print(f'Wrote {args.output} and {args.report}')
        return 0 if not (results['ambiguous'] or results['conflicts']) else 2
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
