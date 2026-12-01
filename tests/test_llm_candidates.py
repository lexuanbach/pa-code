import unittest
import z3
from tutorials.llm.validate_candidates import predicate, strict_object, validate, replay_stride_two


def candidate(*clauses):
    return {'name': 'test', 'constraints': list(clauses)}


def upper():
    return {'coefficients': {'i': 1, 'n': -1}, 'op': '<=', 'rhs': 0}


class CandidateValidationTests(unittest.TestCase):
    def test_upper_bound_is_sufficient_for_unit_step(self):
        result = validate(candidate(upper()))
        self.assertEqual(result['disposition'], 'accepted')
        self.assertTrue(all(x['result'] == 'unsat' for x in result['obligations'].values()))

    def test_true_is_inductive_but_does_not_prove_exit(self):
        result = validate(candidate())
        self.assertEqual(result['obligations']['preservation']['result'], 'unsat')
        self.assertEqual(result['obligations']['exit']['result'], 'sat')
        self.assertEqual(result['disposition'], 'rejected')

    def test_stride_two_breaks_preservation(self):
        result = validate(candidate(upper()), step=2)
        self.assertEqual(result['obligations']['preservation']['result'], 'sat')
        self.assertEqual(result['disposition'], 'rejected')
        i, n = 0, 1
        while i < n:
            i += 2
        self.assertNotEqual(i, n)
        replay = replay_stride_two()
        self.assertEqual(replay['i_values'], [0, 2])
        self.assertFalse(replay['assertion_holds'])

    def test_unknown_is_never_accepted(self):
        result = validate(candidate(upper()), check=lambda _: {'result': 'unknown'})
        self.assertEqual(result['disposition'], 'unresolved')

    def test_initialization_cannot_be_skipped(self):
        equality = {'coefficients': {'i': 1, 'n': -1}, 'op': '==', 'rhs': 0}
        result = validate(candidate(equality))
        self.assertEqual(result['obligations']['initialization']['result'], 'sat')
        self.assertEqual(result['obligations']['preservation']['result'], 'unsat')
        self.assertEqual(result['disposition'], 'rejected')

    def test_data_schema_rejects_code_and_wrong_names(self):
        i, n = z3.Ints('i n')
        for value in [dict(name='x', constraints=[], execute='anything'),
                      candidate({'coefficients': {'j': 1}, 'op': '<=', 'rhs': 0}),
                      candidate({'coefficients': {'i': True}, 'op': '<=', 'rhs': 0}),
                      candidate({'coefficients': {'i': 1}, 'op': '<', 'rhs': 0})]:
            with self.assertRaises(ValueError):
                predicate(value, i, n)

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(ValueError):
            strict_object([('name', 'first'), ('name', 'second')])


if __name__ == '__main__':
    unittest.main()
