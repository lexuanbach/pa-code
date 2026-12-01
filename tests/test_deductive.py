import unittest
try:
    import z3
except ImportError:
    z3 = None
if z3 is not None:
    from examples.deductive import generate, check, counter_example, triangular_example
    from examples.symbolic import Query
    from examples.pebble import execute


@unittest.skipIf(z3 is None, 'install requirements-examples.txt for solver laboratories')
class DeductiveTests(unittest.TestCase):
    def test_sequential_substitution_reads_old_store(self):
        program = [('assign', 'x', ('+', 'x', 'y')),
                   ('assign', 'y', ('-', 'x', 'y'))]
        conditions = generate(program, ('==', 'x', 7), ('==', 'y', 7))
        self.assertTrue(check(conditions).proved)
        self.assertFalse(check(generate(program, True, ('==', 'y', 7))).proved)
        for y in range(-4, 5):
            self.assertEqual(execute(program, {'x': 7, 'y': y}).store['y'], 7)

    def test_assert_and_assume_have_different_error_meanings(self):
        self.assertFalse(check(generate([('assert', False)])).proved)
        self.assertTrue(check(generate([('assume', False), ('assert', False)])).proved)
        self.assertFalse(check(generate([('assert', False), ('assume', False)])).proved)

    def test_input_is_universal_and_independent(self):
        self.assertFalse(check(generate([('input', 'x')], post=('==', 'x', 0))).proved)
        self.assertTrue(check(generate([('input', 'x'), ('assign', 'x', 0)],
                                       post=('==', 'x', 0))).proved)
        self.assertFalse(check(generate([('input', 'a'), ('input', 'b')],
                                        post=('==', 'a', 'b'))).proved)
        self.assertTrue(check(generate([('input', 'x'), ('assume', ('<=', 0, 'x'))],
                                       post=('<=', 0, 'x'))).proved)

    def test_branches_keep_guard_and_store_dependencies(self):
        program = [('if', ('<', 'x', 0), [('assign', 'y', ('-', 0, 'x'))],
                    [('assign', 'y', 'x')])]
        self.assertTrue(check(generate(program, post=('<=', 0, 'y'))).proved)
        broken = [('if', ('<', 'x', 0), [('assign', 'y', 'x')],
                   [('assign', 'y', 'x')])]
        self.assertFalse(check(generate(broken, post=('<=', 0, 'y'))).proved)

    def test_counter_initialization_preservation_and_exit(self):
        program, pre, invariants = counter_example()
        result = check(generate(program, pre, invariants=invariants))
        self.assertTrue(result.proved)
        self.assertEqual(len(result.checks), 3)
        self.assertFalse(check(generate(program, True, invariants=invariants)).proved)
        buggy, pre, invariants = counter_example(2)
        result = check(generate(buggy, pre, invariants=invariants))
        failed = [c for c in result.checks if c.status == 'invalid']
        self.assertEqual(len(failed), 1)
        self.assertIn('preserve', failed[0].label)
        i, n = failed[0].valuation['i'], failed[0].valuation['n']
        self.assertTrue(0 <= i < n and i + 2 > n)
        self.assertEqual(execute(buggy, {'n': 1, 'i': 0}).status, 'error')

    def test_weak_invariant_can_fail_for_safe_program(self):
        program, pre, _ = counter_example()
        result = check(generate(program, pre, invariants={(1,): True}))
        failed = [c for c in result.checks if c.status == 'invalid']
        self.assertEqual(len(failed), 1)
        self.assertIn('exit', failed[0].label)
        self.assertGreater(failed[0].valuation['i'], failed[0].valuation['n'])
        for n in range(12):
            self.assertEqual(execute(program, {'n': n, 'i': -100}).status, 'done')

    def test_partial_proof_does_not_claim_termination(self):
        program = [('while', True, [('skip',)]), ('assert', False)]
        self.assertTrue(check(generate(program, invariants={(0,): True})).proved)
        self.assertEqual(execute(program, {}, fuel=20).status, 'fuel')

    def test_polynomial_invariant_and_concrete_sums(self):
        program, pre, post, invariants = triangular_example()
        self.assertTrue(check(generate(program, pre, post, invariants)).proved)
        for n in range(15):
            result = execute(program, {'n': n, 'i': 100, 's': -7})
            self.assertEqual(result.status, 'done')
            self.assertEqual(result.store['s'], sum(range(n)))

    def test_nested_loops_have_distinct_annotations(self):
        program = [('assign', 'i', 0), ('while', ('<', 'i', 2),
                  [('assign', 'j', 0), ('while', ('<', 'j', 3),
                    [('assign', 'j', ('+', 'j', 1))]),
                   ('assert', ('==', 'j', 3)), ('assign', 'i', ('+', 'i', 1))])]
        outer = ('and', ('<=', 0, 'i'), ('<=', 'i', 2))
        inner = ('and', ('and', ('<=', 0, 'i'), ('<', 'i', 2)),
                 ('and', ('<=', 0, 'j'), ('<=', 'j', 3)))
        conditions = generate(program, post=('==', 'i', 2),
                              invariants={(1,): outer, (1, 'body', 1): inner})
        self.assertTrue(check(conditions).proved)
        self.assertEqual(len(conditions.obligations), 5)
        weak_inner = ('and', outer, ('and', ('<=', 0, 'j'), ('<=', 'j', 3)))
        weak = check(generate(program, post=('==', 'i', 2),
                              invariants={(1,): outer, (1, 'body', 1): weak_inner}))
        self.assertFalse(weak.proved)
        failed = [c for c in weak.checks if c.status == 'invalid']
        self.assertEqual([c.label for c in failed], ["(1, 'body', 1): exit"])
        self.assertEqual(failed[0].valuation['i'], 2)

    def test_unknown_never_counts_as_valid(self):
        result = check(generate([('assert', True)]),
                       query_fn=lambda _: Query('unknown', reason='forced'))
        self.assertFalse(result.proved)
        self.assertEqual(result.checks[0].status, 'unknown')
        self.assertEqual(result.checks[0].reason, 'forced')

    def test_missing_stale_and_invalid_annotations_rejected(self):
        program, pre, invariants = counter_example()
        with self.assertRaises(ValueError):
            generate(program, pre)
        with self.assertRaises(ValueError):
            generate([], invariants=invariants)
        with self.assertRaises(ValueError):
            generate(program, invariants={(1,): ('<=', ('/', 'i', 2), 'n')})
        with self.assertRaises(ValueError):
            generate([('if', False, [('mystery',)], [])])

    def test_unreachable_loop_obligations_are_conservatively_unconditional(self):
        program = [('if', False, [('while', False, [('skip',)])], []),
                   ('assert', False)]
        result = check(generate(program, False, invariants={(0, 'then', 0): True}))
        self.assertFalse(result.proved)
        self.assertEqual([c.label for c in result.checks if c.status == 'invalid'],
                         ["(0, 'then', 0): exit"])
