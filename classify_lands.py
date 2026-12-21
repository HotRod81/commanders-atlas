#!/usr/bin/env python3
"""Commander's Atlas Stage A: classify English MTG lands by approved cycles.

Reads data/lands.json and land_cycles.json, writes a classified dataset and
coverage report. No API requests, no mutation of source files, no alerts.
Python 3.10+, standard library only.
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def classify(lands, registry):
    """Return (classified_lands, report) without changing input objects."""
    if not isinstance(lands, list):
        raise ValueError('lands.json must be a JSON array')
    if not isinstance(registry, dict) or registry.get('language') != 'en':
        raise ValueError('land_cycles.json must be an English-only registry')
    cycles = registry.get('cycles')
    if not isinstance(cycles, list):
        raise ValueError('land_cycles.json must contain a cycles array')

    cycle_by_id = {}
    memberships = defaultdict(set)
    for cycle in cycles:
        if cycle.get('status') != 'approved':
            continue
        cycle_id = cycle.get('id')
        if not isinstance(cycle_id, str) or not cycle_id:
            raise ValueError('Approved cycle missing id')
        if cycle_id in cycle_by_id:
            raise ValueError(f'Duplicate cycle id: {cycle_id}')
        cycle_by_id[cycle_id] = cycle.get('name', cycle_id)
        for member in cycle.get('members', []):
            oracle_id = member.get('oracle_id')
            if oracle_id:
                memberships[oracle_id].add(cycle_id)

    seen = set()
    classified = []
    unclassified = []
    classified_count = 0
    for land in lands:
        oracle_id = land.get('id')
        if not oracle_id:
            raise ValueError('Land record missing id')
        if oracle_id in seen:
            raise ValueError(f'Duplicate land id: {oracle_id}')
        seen.add(oracle_id)
        cycle_ids = sorted(memberships.get(oracle_id, set()))
        item = dict(land)
        item['cycle_ids'] = cycle_ids
        classified.append(item)
        if cycle_ids:
            classified_count += 1
        else:
            unclassified.append({'id': oracle_id, 'name': land.get('name')})

    missing_registry_ids = sorted(set(memberships) - seen)
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'language': 'en',
        'counts': {
            'total_land_identities': len(lands),
            'classified_land_identities': classified_count,
            'unclassified_land_identities': len(unclassified),
            'approved_cycles': len(cycle_by_id),
            'registry_oracle_ids_not_in_import': len(missing_registry_ids),
        },
        'cycle_counts': {
            cycle_id: sum(cycle_id in item['cycle_ids'] for item in classified)
            for cycle_id in sorted(cycle_by_id)
        },
        'unclassified_lands': unclassified,
        'registry_oracle_ids_not_in_import': missing_registry_ids,
        'note': ('Unclassified means not in the approved registry, NOT that a new '
                 'cycle was discovered. Do not send notifications from this report.'),
    }
    return classified, report


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Classify Scryfall lands using approved cycles')
    parser.add_argument('--lands', type=Path, default=Path('data/lands.json'))
    parser.add_argument('--registry', type=Path, default=Path('land_cycles.json'))
    parser.add_argument('--output', type=Path, default=Path('data/lands.classified.json'))
    parser.add_argument('--report', type=Path, default=Path('data/land_classification_report.json'))
    args = parser.parse_args()
    inputs = {args.lands.resolve(), args.registry.resolve()}
    if args.output.resolve() in inputs or args.report.resolve() in inputs or args.output.resolve() == args.report.resolve():
        parser.error('Output and report must be distinct from each other and from input files')
    try:
        lands = json.loads(args.lands.read_text(encoding='utf-8'))
        registry = json.loads(args.registry.read_text(encoding='utf-8'))
        classified, report = classify(lands, registry)
        write_json(args.output, classified)
        write_json(args.report, report)
        print(json.dumps(report['counts'], indent=2))
        print(f'Wrote {args.output} and {args.report}')
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print(f'Classification failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
