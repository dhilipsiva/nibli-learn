#!/usr/bin/env python3
"""Bind a declared human review to its lesson, references, labs and engine inputs.

This validates a review record's scope, not the reviewer's identity/qualifications.
Those are checked in the independent human review process. Never manufacture a
review record to make this gate pass. Pending candidates remain private drafts.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import tomllib


def fingerprint(lesson, references, labs, engine_revision):
    content = copy.deepcopy(lesson)
    content['studio'].pop('review', None)
    reference_ids = {r for a in lesson['activities'] for r in a['references']}
    lab_ids = {a['local_lab'] for a in lesson['activities'] if a.get('local_lab')}
    entries = {r['id']: r for r in references['entries']}
    experiments = {lab['id']: lab for lab in labs['entries']}
    assert reference_ids <= entries.keys(), 'Studio has unresolved references'
    assert lab_ids <= experiments.keys(), 'Studio has unresolved labs'
    value = {'kind': 'nibli-studio-review-v1', 'lesson': content,
             'references': [entries[id] for id in sorted(reference_ids)],
             'labs': [experiments[id] for id in sorted(lab_ids)],
             'engine_revision': engine_revision}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()


def validate_studios(course, references, labs, engine_revision, require_reviewed=False):
    studio_references = {ref for lesson in course['lessons'] if lesson.get('studio')
                         for activity in lesson['activities'] for ref in activity['references']}
    assert all(not entry['id'].startswith('studio-') or entry['id'] in studio_references
               for entry in references['entries']), 'Studio reference lacks its reviewed lesson context'
    result = []
    for lesson in course['lessons']:
        studio = lesson.get('studio')
        assert (lesson['track'] == 'studio') == (studio is not None), 'Studio review context missing or on another track'
        if studio is None:
            continue
        assert course['schema'] >= 5, 'Studio review context needs schema 5'
        assert set(studio) == {'domain', 'scenario', 'limits', 'review'}, 'Invalid studio context fields'
        assert all(isinstance(studio[k], str) and 0 < len(studio[k].strip()) <= 8192
                   for k in ['domain', 'scenario', 'limits']), 'Missing studio scope text'
        review = studio['review']
        assert isinstance(review, dict), 'Missing studio review status'
        status = review.get('status')
        digest = fingerprint(lesson, references, labs, engine_revision)
        if status == 'pending':
            assert set(review) == {'status'}, 'Pending review cannot claim a signoff'
            assert not require_reviewed, f"Unreviewed studio blocks publication: {lesson['id']}"
        elif status == 'reviewed':
            assert set(review) == {'status', 'record_id', 'reviewer_role', 'content_sha256'}, 'Incomplete studio review record'
            assert isinstance(review['record_id'], str) and re.fullmatch(r'[a-z0-9._-]{1,128}', review['record_id']), 'Invalid review record ID'
            assert isinstance(review['reviewer_role'], str) and 0 < len(review['reviewer_role'].strip()) <= 512, 'Missing reviewer role'
            assert review['content_sha256'] == digest, f"Studio review is stale: {lesson['id']}"
        else:
            raise AssertionError(f"Unknown studio review status: {lesson['id']}")
        result.append({'lesson': lesson['id'], 'domain': studio['domain'], 'status': status,
                       'content_sha256': digest, 'record_id': review.get('record_id')})
    return result


def read_inputs(root):
    course, references, labs = [json.loads((root / 'content' / f'{name}.json').read_text())
                                for name in ['course', 'references', 'labs']]
    packages = tomllib.loads((root / 'Cargo.lock').read_text())['package']
    engine = next(p for p in packages if p['name'] == 'nibli-session')['source'].rsplit('#', 1)[-1]
    return course, references, labs, engine


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-reviewed', action='store_true')
    args = parser.parse_args()
    rows = validate_studios(*read_inputs(Path(__file__).resolve().parent.parent), args.require_reviewed)
    print(json.dumps({'schema': 1, 'kind': 'nibli-studio-review-inventory', 'studios': rows}, indent=2))
