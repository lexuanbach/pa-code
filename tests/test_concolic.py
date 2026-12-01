import unittest
try:
    import z3
except ImportError:
    z3 = None
if z3 is not None:
    from examples.concolic import explore, gate_example, shadow, flip_condition, decision_signature
    from examples.dynamic import trace, coverage_example
    from examples.symbolic import Query
    from examples.pebble import execute


@unittest.skipIf(z3 is None, 'install requirements-examples.txt for solver laboratories')
class ConcolicTests(unittest.TestCase):
    def test_nested_gate_finds_and_replays_specific_failure(self):
        program = gate_example()
        campaign = explore(program, {'x': 0, 'y': 0}, (0, 0))
        self.assertEqual(campaign.status, 'exhausted')
        self.assertIn((4, 7), campaign.replayed_failures)
        for inputs in campaign.replayed_failures:
            self.assertEqual(execute(program, {'x': 0, 'y': 0}, inputs).status, 'error')
        self.assertFalse(campaign.unresolved)

    def test_prefix_is_kept_but_suffix_is_discarded(self):
        program = gate_example()
        run = trace(program, {'x': 0, 'y': 0}, (4, 0))
        symbolic = shadow(program, {'x': 0, 'y': 0}, run)
        condition = flip_condition(symbolic.decisions, 1)
        solver = z3.Solver(); solver.add(condition)
        self.assertEqual(solver.check(), z3.sat)
        values = tuple(solver.model().eval(s).as_long() for s in symbolic.input_symbols)
        self.assertEqual(values, (4, 7))
        replay = trace(program, {'x': 0, 'y': 0}, values)
        self.assertEqual([truth for _, truth in decision_signature(replay)[:2]], [True, True])
        repeated = [('input', 'x'), ('if', ('<', 'x', 0), [], []),
                    ('if', ('<', 'x', 0), [], [])]
        old = trace(repeated, {'x': 0}, (-1,))
        predicates = shadow(repeated, {'x': 0}, old)
        solver = z3.Solver(); solver.add(flip_condition(predicates.decisions, 0))
        self.assertEqual(solver.check(), z3.sat)
        value = solver.model().eval(predicates.input_symbols[0]).as_long()
        self.assertGreaterEqual(value, 0)
        self.assertEqual([t for _, t in decision_signature(trace(repeated, {'x': 0}, [value]))],
                         [False, False])

    def test_impossible_flips_are_not_candidate_inputs(self):
        program = [('input', 'x'), ('if', ('<', 'x', 0),
                   [('if', ('<=', 0, 'x'), [('assert', False)], [])], [])]
        campaign = explore(program, {'x': 0}, (-1,))
        self.assertTrue(any(a.status == 'unsat' for a in campaign.attempts))
        self.assertFalse(campaign.replayed_failures)

    def test_unknown_and_budgets_remain_visible(self):
        unknown = explore(gate_example(), {'x': 0, 'y': 0}, (0, 0),
                          query_fn=lambda _: Query('unknown', reason='forced'))
        self.assertEqual(unknown.status, 'unresolved')
        self.assertTrue(any(u[0] == 'solver unknown' for u in unknown.unresolved))
        budget = explore(gate_example(), {'x': 0, 'y': 0}, max_runs=0)
        self.assertEqual((budget.status, budget.pending, budget.runs), ('budget', 1, ()))
        loop = explore([('while', True, [('skip',)])], {}, max_steps=4, max_runs=3)
        self.assertEqual(loop.status, 'unresolved')
        self.assertTrue(any(u[0] == 'step budget' for u in loop.unresolved))
        self.assertFalse(loop.replayed_failures)

    def test_new_branch_can_consume_additional_inputs(self):
        program = [('input', 'x'), ('if', ('==', 'x', 1),
                   [('input', 'a'), ('input', 'b'), ('assert', ('==', 'a', 'b'))], [])]
        campaign = explore(program, {'x': 0, 'a': 0, 'b': 0}, (0,))
        self.assertTrue(any(r.filled >= 2 for r in campaign.runs))
        self.assertTrue(campaign.replayed_failures)
        for inputs in campaign.replayed_failures:
            self.assertEqual(len(inputs), 3)
            self.assertEqual(inputs[0], 1)
            self.assertNotEqual(inputs[1], inputs[2])

    def test_overwritten_reads_remain_distinct_events(self):
        program = [('input', 'x'), ('input', 'x'), ('assert', ('==', 'x', 0))]
        campaign = explore(program, {'x': 0}, (7, 0))
        self.assertTrue(campaign.replayed_failures)
        self.assertTrue(all(len(i) == 2 and i[1] != 0 for i in campaign.replayed_failures))

    def test_blocked_assumption_can_be_flipped_to_admitted_behavior(self):
        program = [('input', 'x'), ('assume', ('<=', 0, 'x')),
                   ('assert', ('not', ('==', 'x', 0)))]
        campaign = explore(program, {'x': 0}, (-1,))
        self.assertEqual(campaign.runs[0].status, 'blocked')
        self.assertIn((0,), campaign.replayed_failures)
        self.assertTrue(any(r.status == 'blocked' for r in campaign.runs))

    def test_control_coverage_does_not_stop_search_before_bug(self):
        campaign = explore(coverage_example(), {'x': 0, 'y': 0}, (-1,))
        self.assertIn((0,), campaign.replayed_failures)
        self.assertFalse(campaign.unresolved)

    def test_initial_state_is_fixed_not_an_extra_symbolic_input(self):
        program = [('assert', ('==', 'x', 3))]
        campaign = explore(program, {'x': 3})
        self.assertEqual(len(campaign.runs), 1)
        self.assertEqual(campaign.attempts[0].status, 'unsat')
        self.assertFalse(campaign.replayed_failures)
        failure = explore(program, {'x': 4})
        self.assertEqual(failure.replayed_failures, ((),))

    def test_bad_model_is_exposed_by_target_replay(self):
        program = [('input', 'x'), ('if', ('==', 'x', 1), [('assert', False)], [])]
        def broken_adapter(_):
            solver = z3.Solver()
            solver.check()
            return Query('sat', solver.model())  # Deliberately ignores the query.
        campaign = explore(program, {'x': 0}, (2,), query_fn=broken_adapter)
        self.assertEqual(campaign.status, 'unresolved')
        self.assertTrue(any(u[0] == 'target mismatch' for u in campaign.unresolved))
        self.assertFalse(campaign.replayed_failures)
