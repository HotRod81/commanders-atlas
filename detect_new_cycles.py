#!/usr/bin/env python3
"""Commander's Atlas Stage B: conservative land-cycle candidate detection.

Compares classified lands against a persistent baseline of known Oracle IDs.
First run initializes a baseline without creating alerts. Later runs group NEW,
UNCLASSIFIED land identities by their earliest available English printing set.
A group of 3+ is flagged for human investigation, NOT called a confirmed cycle.
No email, GitHub API, network, or input-file modifications.
Python 3.10+, standard library only.
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

STATE_VERSION = 1


def detect(lands, printings, previous=None, minimum=3):
    if not isinstance(lands, list) or not isinstance(printings, list):
        raise ValueError('Lands and printings must be JSON arrays')
    if not isinstance(minimum, int) or minimum < 2:
        raise ValueError('Minimum group size must be at least 2')

    by_id = {}
    for land in lands:
        identity = land.get('id')
        if not isinstance(identity, str) or not identity:
            raise ValueError('Land missing identity ID')
        if identity in by_id:
            raise ValueError(f'Duplicate land identity: {identity}')
        by_id[identity] = land

    # Prefer the earliest released printing with a valid set code.
    first_set = {}
    for printing in printings:
        if printing.get('lang') != 'en':
            continue
        set_code = printing.get('set')
        if not set_code:
            continue
        date = printing.get('released_at') or '9999-99-99'
        for identity in printing.get('land_ids') or []:
            key = (date, str(set_code))
            if identity in by_id and (identity not in first_set or key < first_set[identity]):
                first_set[identity] = key

    current_ids = set(by_id)
    now = datetime.now(timezone.utc).isoformat()
    if previous is None:
        state = {'version': STATE_VERSION, 'language': 'en', 'updated_at': now,
                 'known_oracle_ids': sorted(current_ids)}
        return state, {'mode': 'baseline_initialized', 'new_land_count': 0,
                       'new_unclassified_count': 0, 'candidates': [],
                       'new_unclassified_lands': [],
                       'note': 'Initial run creates a baseline. No cycle candidates or alerts.'}

    if previous.get('version') != STATE_VERSION or previous.get('language') != 'en':
        raise ValueError('Invalid or incompatible baseline state')
    known = previous.get('known_oracle_ids')
    if not isinstance(known, list) or not all(isinstance(x, str) for x in known):
        raise ValueError('Baseline known_oracle_ids must be a list of strings')
    new_ids = current_ids - set(known)
    new_unclassified = [by_id[i] for i in sorted(new_ids)
                        if not by_id[i].get('cycle_ids')]
    groups = defaultdict(list)
    ungrouped = []
    for land in new_unclassified:
        identity = land['id']
        if identity in first_set:
            groups[first_set[identity][1]].append({'id': identity, 'name': land.get('name')})
        else:
            ungrouped.append({'id': identity, 'name': land.get('name')})

    candidates = []
    for set_code, members in sorted(groups.items()):
        if len(members) >= minimum:
            candidates.append({'candidate_id': f'set-{set_code}', 'set': set_code,
                               'status': 'needs_investigation', 'members': members,
                               'reason': (f'{len(members)} new unclassified lands share an earliest '
                                          'printing set. Shared set alone does not prove a cycle.')})

    # Accumulate observed IDs even if a subsequent import is temporarily incomplete.
    state = {'version': STATE_VERSION, 'language': 'en', 'updated_at': now,
             'known_oracle_ids': sorted(set(known) | current_ids)}
    report = {'mode': 'incremental', 'new_land_count': len(new_ids),
              'new_unclassified_count': len(new_unclassified),
              'candidates': candidates,
              'new_unclassified_lands': [
                  {'id': x['id'], 'name': x.get('name'),
                   'earliest_printing_set': first_set.get(x['id'], (None, None))[1]}
                  for x in new_unclassified],
              'ungrouped': ungrouped,
              'note': ('Candidates are unverified review groups, not identified cycles. '
                       'Do not email or publish cycle names automatically.')}
    return state, report


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Find potential new land-cycle review groups')
    parser.add_argument('--lands', type=Path, default=Path('data/lands.classified.json'))
    parser.add_argument('--printings', type=Path, default=Path('data/printings.json'))
    parser.add_argument('--baseline', type=Path, default=Path('cycle_detection_baseline.json'))
    parser.add_argument('--output-baseline', type=Path, default=Path('data/cycle_detection_baseline.next.json'))
    parser.add_argument('--report', type=Path, default=Path('data/new_cycle_candidates.json'))
    parser.add_argument('--min-group-size', type=int, default=3)
    args = parser.parse_args()
    inputs = {args.lands.resolve(), args.printings.resolve(), args.baseline.resolve()}
    if args.output_baseline.resolve() in inputs or args.report.resolve() in inputs or args.output_baseline.resolve() == args.report.resolve():
        parser.error('Output paths must not overwrite inputs or each other')
    try:
        lands = json.loads(args.lands.read_text(encoding='utf-8'))
        printings = json.loads(args.printings.read_text(encoding='utf-8'))
        previous = json.loads(args.baseline.read_text(encoding='utf-8')) if args.baseline.exists() else None
        state, report = detect(lands, printings, previous, args.min_group_size)
        write_json(args.output_baseline, state)
        write_json(args.report, report)
        print(json.dumps({'mode': report['mode'], 'new_land_count': report['new_land_count'],
                          'new_unclassified_count': report['new_unclassified_count'],
                          'candidate_groups': len(report['candidates'])}, indent=2))
        print(f'Wrote {args.output_baseline} and {args.report}')
        return 0
    except (OSError, ValueError, TypeError) as error:
        print(f'Detection failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
