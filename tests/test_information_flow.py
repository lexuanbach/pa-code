import itertools
import unittest
from examples.information_flow import (LOW, HIGH, check, public_projection,
                                       accepted_example)
from examples.pebble import execute


class InformationFlowTests(unittest.TestCase):
    def test_accepted_example_on_low_equivalent_stores(self):
        labels = {'budget': LOW, 'result': LOW, 'secret': HIGH, 'scratch': HIGH}
        program = accepted_example()
        self.assertEqual(check(program, labels), ())
        for budget in range(-2, 4):
            outputs = []
            for secret, scratch in itertools.product(range(-2, 3), repeat=2):
                result = execute(program, dict(budget=budget, result=0,
                                               secret=secret, scratch=scratch))
                self.assertEqual(result.status, 'done')
                outputs.append(public_projection(result.store, labels))
                self.assertEqual(result.store['result'], budget + 3)
            self.assertTrue(all(out == outputs[0] for out in outputs))

    def test_implicit_leak_has_concrete_pair_and_control_violation(self):
        labels = {'secret': HIGH, 'flag': LOW}
        program = [('if', ('==', 'secret', 0), [('assign', 'flag', 1)], [('skip',)])]
        findings = check(program, labels)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].expression_label, LOW)
        self.assertEqual(findings[0].control_label, HIGH)
        first = execute(program, {'secret': 0, 'flag': 0})
        second = execute(program, {'secret': 1, 'flag': 0})
        self.assertNotEqual(public_projection(first.store, labels),
                            public_projection(second.store, labels))

    def test_equal_arms_are_conservatively_rejected(self):
        labels = {'secret': HIGH, 'flag': LOW}
        program = [('if', ('==', 'secret', 0), [('assign', 'flag', 1)],
                    [('assign', 'flag', 1)])]
        self.assertEqual(len(check(program, labels)), 2)
        for h in range(-3, 4):
            self.assertEqual(execute(program, {'secret': h, 'flag': 0}).store['flag'], 1)

    def test_explicit_flow_remains_high_after_branch(self):
        labels = {'budget': LOW, 'result': LOW, 'secret': HIGH, 'scratch': HIGH}
        program = accepted_example() + [('assign', 'result', 'scratch')]
        finding, = check(program, labels)
        self.assertEqual(finding.expression_label, HIGH)
        self.assertEqual(finding.control_label, LOW)

    def test_low_and_high_guarded_terminating_loops(self):
        labels = {'n': LOW, 'i': LOW, 'secret': HIGH, 'scratch': HIGH}
        program = [('assign', 'i', 0),
                   ('while', ('<', 'i', 'n'),
                    [('assign', 'scratch', ('+', 'scratch', 'secret')),
                     ('assign', 'i', ('+', 'i', 1))]),
                   ('while', ('<', 0, 'secret'),
                    [('assign', 'secret', ('-', 'secret', 1))])]
        self.assertEqual(check(program, labels), ())
        for n in range(4):
            outputs = []
            for h in range(-2, 4):
                result = execute(program, {'n': n, 'i': -1, 'secret': h, 'scratch': 0})
                self.assertEqual(result.status, 'done')
                outputs.append(public_projection(result.store, labels))
            self.assertTrue(all(out == outputs[0] for out in outputs))

    def test_termination_sensitive_property_is_not_claimed(self):
        labels = {'secret': HIGH, 'public': LOW}
        program = [('while', ('not', ('==', 'secret', 0)), [('skip',)]),
                   ('assign', 'public', 1)]
        self.assertEqual(check(program, labels), ())
        self.assertEqual(execute(program, {'secret': 0, 'public': 0}, fuel=10).status, 'done')
        self.assertEqual(execute(program, {'secret': 1, 'public': 0}, fuel=10).status, 'fuel')
        # Fuel exhaustion is only a bounded observation; the unchanging true
        # guard supplies the separate mathematical divergence argument.

    def test_unsupported_commands_rejected_even_in_unreachable_arm(self):
        for command in [('input', 'x'), ('assert', True), ('assume', True), ('magic',)]:
            with self.assertRaises(ValueError):
                check([('if', False, [command], [('skip',)])], {'x': LOW})
        with self.assertRaises(ValueError):
            check([('assign', 'x', 'missing')], {'x': LOW})
        with self.assertRaises(ValueError):
            check([('assign', 'x', 1)], {})


if __name__ == '__main__':
    unittest.main()
