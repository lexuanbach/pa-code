import copy
import json
from pathlib import Path
import tempfile
import unittest

from examples.evaluation import evaluate, load_tasks, summarize


class EvaluationTests(unittest.TestCase):
    def test_empty_or_nontext_rationale_fails_setup(self):
        for reason in ('', '   ', None, 17):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, 'rationale'):
                self.temporary_manifest(lambda m: m['tasks'][0].update(reason=reason))

    def test_counting_unit_and_selection_must_be_declared(self):
        for field, value in [('unit', None), ('unit', 'warnings'), ('selection', ''), ('tasks', {})]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.temporary_manifest(lambda m: m.update({field: value}))

    def test_schema_validation_does_not_verify_rationale_truth(self):
        tasks = self.temporary_manifest(lambda m: m['tasks'][0].update(reason='Unreviewed assertion.'))
        self.assertEqual(tasks[0]['reason'], 'Unreviewed assertion.')

    def test_labels_are_independent_and_unsafe_witnesses_replay(self):
        tasks = load_tasks()
        self.assertEqual(sum(t['label'] == 'safe' for t in tasks), 5)
        self.assertEqual(sum(t['label'] == 'unsafe' for t in tasks), 3)
        self.assertTrue(all(t['oracle_replay'] == 'assertion-error' for t in tasks if t['label'] == 'unsafe'))
        self.assertTrue(all(t['reason'] for t in tasks))

    def test_three_configurations_retain_all_submitted_tasks(self):
        result = evaluate()
        self.assertEqual(len(result['runs']), 27)
        for config in result['summaries']:
            rows = [r for r in result['runs'] if r['configuration'] == config]
            self.assertEqual(len({r['id'] for r in rows}), 9)
            self.assertEqual(result['summaries'][config]['unsupported_rejected'], 1)
        base, narrow, limited = (result['summaries'][c] for c in ('ascending', 'narrowed', 'budget-zero'))
        self.assertEqual((base['safe_proved'], base['safe_warned'], base['unsafe_warned']), (3, 2, 3))
        self.assertEqual((narrow['safe_proved'], narrow['safe_warned'], narrow['unsafe_warned']), (4, 1, 3))
        self.assertEqual((limited['completed'], limited['incomplete'], limited['safe_proved']), (1, 7, 1))
        self.assertEqual(base['ascending_updates'], 35)
        self.assertEqual(narrow['ascending_updates'], 35)
        self.assertTrue(all(s['unsafe_certified'] == 0 for s in result['summaries'].values()))

    def test_no_warning_ratio_is_undefined_not_perfect_precision(self):
        summary = summarize([{'label': 'safe', 'status': 'safe'}, {'label': 'unsafe', 'status': 'incomplete'}])
        self.assertIsNone(summary['unsafe_fraction_of_warnings']['value'])
        self.assertEqual(summary['completion_rate']['value'], .5)
        self.assertEqual(summary['incomplete'], 1)
        self.assertIsNone(summarize([])['completion_rate']['value'])

    def test_wrong_safe_claim_and_invalid_runs_remain_visible(self):
        summary = summarize([{'label': 'unsafe', 'status': 'safe'},
                             {'label': 'safe', 'status': 'invalid_input'},
                             {'label': 'unsupported', 'status': 'safe'}])
        self.assertEqual(summary['unsafe_certified'], 1)
        self.assertEqual(summary['invalid'], 1)
        self.assertEqual(summary['eligible'], 2)
        self.assertEqual(summary['submitted'], 3)
        self.assertEqual(summary['unsupported_accepted'], 1)

    def temporary_manifest(self, mutate):
        manifest = json.loads(Path('examples/benchmarks/tasks.json').read_text())
        mutate(manifest)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tasks.json'
            path.write_text(json.dumps(manifest))
            return load_tasks(path)

    def test_hash_mismatch_requires_oracle_review(self):
        with self.assertRaisesRegex(ValueError, 'source changed'):
            self.temporary_manifest(lambda m: m['tasks'][0].update(sha256='0' * 64))

    def test_incorrect_unsafe_witness_is_rejected(self):
        def wrong_witness(manifest):
            next(t for t in manifest['tasks'] if t['id'] == 'input-zero')['witness'] = [0]
        with self.assertRaisesRegex(ValueError, 'does not replay'):
            self.temporary_manifest(wrong_witness)

    def test_duplicate_task_does_not_inflate_denominator(self):
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.temporary_manifest(lambda m: m['tasks'].append(copy.deepcopy(m['tasks'][0])))

    def test_repeated_evaluation_is_deterministic_and_cached_counts_match(self):
        first, second = evaluate(), evaluate()
        self.assertEqual(first, second)
        cached = json.loads(Path('examples/results/evaluation.json').read_text())
        self.assertEqual(first['summaries'], cached['summaries'])
        self.assertEqual(len(first['code_sha256']), 7)
        json.dumps(first, allow_nan=False)
