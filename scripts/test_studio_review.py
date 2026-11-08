"""Publication gate adversarial cases; fixtures are synthetic, not human reviews."""
import copy
import unittest
from studio_review import fingerprint, validate_studios


class ReviewGate(unittest.TestCase):
    def setUp(self):
        self.course = {'schema': 5, 'lessons': [{'id': 'studio.synthetic', 'version': 1, 'track': 'studio',
            'studio': {'domain': 'fixture', 'scenario': 'Synthetic test', 'limits': 'No actual signoff', 'review': {'status': 'pending'}},
            'activities': [{'id': 'synthetic', 'references': ['reference'], 'local_lab': 'lab'}]}]}
        self.refs = {'entries': [{'id': 'reference', 'body': 'Reference test fixture'}]}
        self.labs = {'entries': [{'id': 'lab', 'kit_sha256': '1' * 64}]}
        self.engine = 'a' * 40

    def validate(self, release=True):
        return validate_studios(self.course, self.refs, self.labs, self.engine, release)

    def declare_synthetic_review(self):
        lesson = self.course['lessons'][0]
        lesson['studio']['review'] = {'status': 'reviewed', 'record_id': 'synthetic-test-only',
            'reviewer_role': 'Synthetic role, not a real reviewer',
            'content_sha256': fingerprint(lesson, self.refs, self.labs, self.engine)}

    def test_pending_build_allowed_publication_refused(self):
        self.assertEqual(self.validate(False)[0]['status'], 'pending')
        with self.assertRaisesRegex(AssertionError, 'Unreviewed studio'): self.validate()

    def test_declared_record_matches_only_its_exact_inputs(self):
        self.declare_synthetic_review()
        self.assertEqual(self.validate()[0]['record_id'], 'synthetic-test-only')
        baseline = copy.deepcopy((self.course, self.refs, self.labs, self.engine))
        for field in ['lesson', 'reference', 'lab', 'engine']:
            self.course, self.refs, self.labs, self.engine = copy.deepcopy(baseline)
            if field == 'lesson': self.course['lessons'][0]['activities'][0]['objective'] = 'Changed meaning'
            elif field == 'reference': self.refs['entries'][0]['body'] += ' Changed teaching context'
            elif field == 'lab': self.labs['entries'][0]['kit_sha256'] = '2' * 64
            else: self.engine = 'b' * 40
            with self.subTest(field=field), self.assertRaisesRegex(AssertionError, 'stale'): self.validate(False)

    def test_omitting_review_context_does_not_bypass_gate(self):
        del self.course['lessons'][0]['studio']
        with self.assertRaisesRegex(AssertionError, 'context missing'): self.validate()

    def test_moving_context_to_another_track_does_not_bypass_gate(self):
        self.course['lessons'][0]['track'] = 'build'
        with self.assertRaises(AssertionError): self.validate()

    def test_unknown_status_or_unattributed_signoff_refused(self):
        for review in [{'status': 'approved'}, {'status': 'reviewed'}, {'status': 'pending', 'record_id': 'fake'}]:
            self.course['lessons'][0]['studio']['review'] = review
            with self.subTest(review=review), self.assertRaises(AssertionError): self.validate(False)

    def test_empty_role_refused(self):
        self.declare_synthetic_review()
        self.course['lessons'][0]['studio']['review']['reviewer_role'] = ' '
        with self.assertRaisesRegex(AssertionError, 'reviewer role'): self.validate()

    def test_orphaned_studio_reference_cannot_bypass_review(self):
        self.course['lessons'] = []
        self.refs['entries'] = [{'id': 'studio-orphaned', 'body': 'Unreviewed scenario'}]
        with self.assertRaisesRegex(AssertionError, 'lacks its reviewed lesson'): self.validate()

    def test_general_course_does_not_require_studio_review(self):
        self.course['lessons'] = [{'track': 'build'}]
        self.assertEqual(self.validate(), [])


if __name__ == '__main__': unittest.main()
