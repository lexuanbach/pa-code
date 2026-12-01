import unittest
from examples.pebble import execute, counter_program


class InterpreterTests(unittest.TestCase):
    def test_counter_and_rejected_input(self):
        self.assertEqual(execute(counter_program(), {}, [-1]).status, 'blocked')
        for n in range(12):
            result = execute(counter_program(), {}, [n])
            self.assertEqual(result.status, 'done')
            self.assertEqual(result.store['i'], n)

    def test_assert_is_not_assume(self):
        self.assertEqual(execute([('assert', False)], {}).status, 'error')
        self.assertEqual(execute([('assume', False)], {}).status, 'blocked')

    def test_budget_is_not_termination(self):
        loop = [('while', True, [('skip',)])]
        result = execute(loop, {}, fuel=7)
        self.assertEqual((result.status, result.steps), ('fuel', 7))

    def test_input_exhaustion(self):
        self.assertEqual(execute([('input', 'x')], {}).status, 'input')

    def test_assignments_use_old_store(self):
        initial = {'x': 2}
        result = execute([('assign', 'x', ('*', 'x', 'x'))], initial)
        self.assertEqual(result.store, {'x': 4})
        self.assertEqual(initial, {'x': 2})

    def test_unknown_construct_is_rejected(self):
        with self.assertRaises(ValueError):
            execute([('magic',)], {})

    def test_branch_and_sequence_order(self):
        program = [('if', ('<', 'x', 0), [('assign', 'y', 2)],
                    [('assign', 'y', 3)]), ('assign', 'z', ('+', 'y', 1))]
        self.assertEqual(execute(program, {'x': -1}).store['z'], 3)
        self.assertEqual(execute(program, {'x': 0}).store['z'], 4)


if __name__ == '__main__':
    unittest.main()
