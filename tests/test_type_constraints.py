import unittest
from examples.type_constraints import (Variable, INT, BOOL, arrow, pair, infer,
                                       substitute, unify, TypeFailure, solve_effects, Origin)


class TypeConstraintTests(unittest.TestCase):
    def test_nested_applications_identify_the_responsible_occurrence(self):
        env = {'f': arrow(INT, BOOL), 'g': arrow(BOOL, INT)}
        self.assertEqual(infer(('app', 'g', ('app', 'f', 3)), env).type, INT)
        with self.assertRaises(TypeFailure) as inner:
            infer(('app', 'g', ('app', 'f', True)), env)
        self.assertEqual(inner.exception.origin, Origin((2,), 'function application'))
        with self.assertRaises(TypeFailure) as outer:
            infer(('app', 'g', ('app', 'f', 3)), {**env, 'g': arrow(INT, INT)})
        self.assertEqual(outer.exception.origin, Origin((), 'function application'))
        self.assertIn('root[2]', str(inner.exception))

    def test_decomposing_pair_and_arrow_preserves_origin(self):
        origin = Origin((3, 2), 'test application')
        with self.assertRaises(TypeFailure) as error:
            unify([(arrow(pair(INT, BOOL), INT), arrow(pair(INT, INT), INT), origin)])
        self.assertIs(error.exception.origin, origin)
        result = infer(('lam', 'f', ('lam', 'x', ('pair', ('app', 'f', 'x'),
                                                         ('app', 'f', ('add', 'x', 1))))))
        paths = {origin.path for _, _, origin in result.constraints}
        self.assertIn((2, 2, 1), paths)
        self.assertIn((2, 2, 2), paths)

    def test_higher_order_type_preserves_result_sharing(self):
        term = ('lam', 'f', ('lam', 'x', ('pair', ('app', 'f', 'x'),
                                        ('app', 'f', ('add', 'x', 1)))))
        result = infer(term)
        fn, rest = result.type.arguments
        x_type, outputs = rest.arguments
        argument, output = fn.arguments
        self.assertEqual(argument, INT)
        self.assertEqual(x_type, INT)
        self.assertEqual(outputs, pair(output, output))
        self.assertIsInstance(output, Variable)
        for left, right, _ in result.constraints:
            self.assertEqual(substitute(left, result.substitution),
                             substitute(right, result.substitution))

    def test_occurs_check_direct_and_indirect(self):
        with self.assertRaisesRegex(TypeFailure, 'occurs check'):
            infer(('lam', 'x', ('app', 'x', 'x')))
        a, b = Variable(0), Variable(1)
        for equations in [[(a, pair(b, INT), 'pair'), (b, arrow(a, BOOL), 'arrow')],
                          [(b, arrow(a, BOOL), 'arrow'), (a, pair(b, INT), 'pair')]]:
            with self.assertRaisesRegex(TypeFailure, 'occurs check'):
                unify(equations)

    def test_boolean_not_host_integer_and_both_arms_checked(self):
        self.assertEqual(infer(True).type, BOOL)
        with self.assertRaises(TypeFailure):
            infer(('add', True, 1))
        with self.assertRaisesRegex(TypeFailure, 'conditional arms'):
            infer(('if', True, 3, False))
        with self.assertRaisesRegex(TypeFailure, 'conditional guard'):
            infer(('if', 1, 3, 4))

    def test_lexical_shadowing_and_nonrecursive_let(self):
        term = ('let', 'x', True, ('pair', ('let', 'x', 4, ('add', 'x', 1)), 'x'))
        self.assertEqual(infer(term).type, pair(INT, BOOL))
        with self.assertRaisesRegex(TypeFailure, 'unbound'):
            infer(('let', 'x', 'x', 'x'))

    def test_monomorphic_let_rejects_mixed_identity_uses(self):
        term = ('let', 'id', ('lam', 'x', 'x'),
                ('pair', ('app', 'id', 3), ('app', 'id', True)))
        with self.assertRaises(TypeFailure):
            infer(term)
        accepted = ('let', 'id', ('lam', 'x', 'x'),
                    ('pair', ('app', 'id', 3), ('app', 'id', 4)))
        self.assertEqual(infer(accepted).type, pair(INT, INT))

    def test_external_type_variables_do_not_collide_with_fresh_variables(self):
        a = Variable(0)
        result = infer(('lam', 'x', ('pair', 'x', 'outside')), {'outside': a})
        parameter, body = result.type.arguments
        self.assertNotEqual(parameter, a)
        self.assertEqual(body, pair(parameter, a))

    def test_unsupported_forms_are_rejected(self):
        with self.assertRaises(TypeFailure):
            infer(('divide', 2, 0))
        with self.assertRaises(TypeFailure):
            infer(('lam', '', 3))

    def test_unifier_solves_chains_and_rejects_constructor_mismatch(self):
        a, b, c = [Variable(i) for i in range(3)]
        constraints = [(a, b, 'first'), (b, arrow(c, c), 'second'), (c, INT, 'third')]
        result = unify(constraints)
        self.assertEqual(substitute(a, result), arrow(INT, INT))
        for x, y, _ in constraints:
            self.assertEqual(substitute(x, result), substitute(y, result))
        with self.assertRaises(TypeFailure):
            unify([(pair(INT, BOOL), arrow(INT, BOOL), 'shape')])

    def test_recursive_effects_include_nonreturning_prefixes(self):
        result = solve_effects({'r': {'Read(g)'}, 'w': {'Write(h)'}},
                               {'r': {'w'}, 'w': {'r'}})
        self.assertEqual(result.status, 'converged')
        self.assertEqual(result.rounds, 3)
        self.assertEqual(result.summaries['r'], {'Read(g)', 'Write(h)'})
        self.assertEqual(result.summaries['w'], result.summaries['r'])
        no_return = solve_effects({'forever': {'Read(g)'}}, {'forever': {'forever'}})
        self.assertEqual(no_return.summaries['forever'], {'Read(g)'})

    def test_effect_budget_and_unknown_callee_are_explicit(self):
        partial = solve_effects({'r': set(), 'w': {'Write(h)'}}, {'r': {'w'}}, max_rounds=1)
        self.assertEqual(partial.status, 'budget')
        self.assertEqual(partial.summaries['r'], set())
        with self.assertRaises(ValueError):
            solve_effects({'r': set()}, {'r': {'unknown'}}, max_rounds=0)


if __name__ == '__main__':
    unittest.main()
