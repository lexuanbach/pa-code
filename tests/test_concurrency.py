import itertools
import unittest
from examples.concurrency import Model, explore, increment_model, store_buffer_model, happens_before_races


def schedule(*threads):
    return tuple(('step', t) for t in threads)


class ConcurrencyTests(unittest.TestCase):
    def test_lost_update_outcomes_and_witnesses(self):
        model = increment_model()
        result = explore(model)
        self.assertTrue(result.complete)
        self.assertEqual({model.shared_store(s)['x'] for s in result.terminals}, {1, 2})
        self.assertFalse(result.errors | result.deadlocks)
        for state in result.terminals:
            self.assertEqual(model.replay(result.witness(state)), state)
        lost = model.replay(schedule(0, 1, 0, 1, 0, 1))
        self.assertEqual(model.shared_store(lost)['x'], 1)
        # Independent hand-coded read/increment/write oracle over all 20 shuffles.
        outcomes = set()
        for positions in itertools.combinations(range(6), 3):
            tids = [0 if i in positions else 1 for i in range(6)]
            pcs, regs, x = [0, 0], [0, 0], 0
            for t in tids:
                if pcs[t] == 0: regs[t] = x
                elif pcs[t] == 1: regs[t] += 1
                else: x = regs[t]
                pcs[t] += 1
            self.assertEqual(model.shared_store(model.replay(schedule(*tids)))['x'], x)
            outcomes.add(x)
        self.assertEqual(outcomes, {1, 2})

    def test_common_lock_and_atomic_rmw_prevent_lost_update(self):
        for protection in ('lock', 'rmw'):
            model = increment_model(protection)
            result = explore(model)
            self.assertTrue(result.complete)
            self.assertEqual({model.shared_store(s)['x'] for s in result.terminals}, {2})
            self.assertFalse(result.deadlocks | result.errors)
            for state in result.terminals:
                _, races = happens_before_races(model, result.witness(state))
                self.assertFalse(races)

    def test_opposite_lock_order_has_replayable_deadlock(self):
        model = Model([[('lock', 'a'), ('lock', 'b'), ('unlock', 'b'), ('unlock', 'a')],
                       [('lock', 'b'), ('lock', 'a'), ('unlock', 'a'), ('unlock', 'b')]], {}, locks=['a', 'b'])
        result = explore(model)
        self.assertTrue(result.complete)
        self.assertTrue(result.deadlocks)
        for state in result.deadlocks:
            self.assertEqual(model.replay(result.witness(state)), state)
            self.assertFalse(model.successors(state))
            self.assertFalse(model.terminal(state))
        fixed = Model([model.threads[0], model.threads[0]], {}, locks=['a', 'b'])
        safe = explore(fixed)
        self.assertTrue(safe.complete)
        self.assertFalse(safe.deadlocks | safe.errors)

    def test_unlock_misuse_is_an_error_not_normal_completion(self):
        model = Model([[('unlock', 'm')]], {}, locks=['m'])
        result = explore(model)
        self.assertEqual(len(result.errors), 1)
        self.assertFalse(result.deadlocks | result.terminals)
        self.assertEqual(next(iter(result.errors)).error, (0, 'unlock without ownership'))
        self_lock = Model([[('lock', 'm'), ('lock', 'm')]], {}, locks=['m'])
        self.assertTrue(explore(self_lock).deadlocks)

    def test_assertions_and_terminal_held_locks_are_distinct(self):
        failed = explore(Model([[('local', 'r', 0), ('assert', ('==', 'r', 1))]], {}))
        self.assertEqual(len(failed.errors), 1)
        held = Model([[('lock', 'm')]], {}, locks=['m'])
        result = explore(held)
        self.assertEqual(len(result.terminals), 1)
        self.assertFalse(result.deadlocks)  # Lock leak is a separate property.
        self.assertEqual(next(iter(result.terminals)).owners, (0,))

    def test_fifo_exposes_store_buffering_outcome(self):
        expected = {'sc': {(0, 1), (1, 0), (1, 1)},
                    'fifo': {(0, 0), (0, 1), (1, 0), (1, 1)}}
        for memory in expected:
            model = store_buffer_model(memory)
            result = explore(model)
            self.assertTrue(result.complete)
            outcomes = {tuple(model.local_store(s, t)['r'] for t in (0, 1)) for s in result.terminals}
            self.assertEqual(outcomes, expected[memory])
            for state in result.terminals:
                self.assertEqual(model.replay(result.witness(state)), state)
                self.assertFalse(any(state.buffers))
        model = store_buffer_model('fifo')
        actions = schedule(0, 1, 0, 1) + (('flush', 0), ('flush', 1))
        state = model.replay(actions)
        self.assertEqual([model.local_store(state, t)['r'] for t in (0, 1)], [0, 0])
        self.assertEqual(model.shared_store(state), {'x': 1, 'y': 1})

    def test_fifo_load_forwards_newest_matching_own_write(self):
        model = Model([[('store', 'x', 1), ('store', 'x', 2), ('load', 'r', 'x')]],
                      {'x': 0}, memory='fifo')
        prefix = model.replay(schedule(0, 0, 0))
        self.assertEqual(model.local_store(prefix, 0)['r'], 2)
        self.assertEqual(model.shared_store(prefix)['x'], 0)
        first = model.replay(schedule(0, 0, 0) + (('flush', 0),))
        self.assertEqual(model.shared_store(first)['x'], 1)
        result = explore(model)
        self.assertEqual({model.local_store(s, 0)['r'] for s in result.terminals}, {2})
        self.assertEqual({model.shared_store(s)['x'] for s in result.terminals}, {2})

    def test_completed_instructions_with_pending_writes_are_not_terminal(self):
        model = Model([[('store', 'x', 1)]], {'x': 0}, memory='fifo')
        state = model.replay(schedule(0))
        self.assertFalse(model.terminal(state))
        self.assertEqual([a for a, _ in model.successors(state)], [('flush', 0)])

    def test_budget_does_not_establish_exhaustion(self):
        model = increment_model()
        result = explore(model, max_states=1)
        self.assertFalse(result.complete)
        self.assertEqual(result.processed, 1)
        self.assertTrue(result.pending)
        self.assertFalse(result.terminals)
        self.assertFalse(explore(model, max_states=0).complete)
        empty = explore(Model([], {}))
        self.assertTrue(empty.complete)
        self.assertEqual(len(empty.terminals), 1)

    def test_observed_schedule_order_is_not_happens_before(self):
        model = increment_model()
        serial = schedule(0, 0, 0, 1, 1, 1)
        state = model.replay(serial)
        self.assertEqual(model.shared_store(state)['x'], 2)
        accesses, races = happens_before_races(model, serial)
        self.assertTrue(races)
        self.assertEqual(set(races), {(0, 5), (2, 3), (2, 5)})
        self.assertEqual(accesses[0].clock, (1, 0))
        self.assertEqual(accesses[2].clock, (0, 1))

    def test_read_read_pair_is_not_a_race(self):
        model = Model([[('load', 'r', 'x')], [('load', 'r', 'x')]], {'x': 0})
        self.assertFalse(happens_before_races(model, schedule(0, 1))[1])
        mixed = Model([[('rmw_add', 'x', 1)], [('load', 'r', 'x')]], {'x': 0})
        self.assertEqual(happens_before_races(mixed, schedule(0, 1))[1], ((0, 1),))

    def test_lock_clock_transfers_order_transitively(self):
        model = Model([[('lock', 'a'), ('store', 'x', 7), ('unlock', 'a')],
                       [('lock', 'a'), ('lock', 'b'), ('unlock', 'a'), ('unlock', 'b')],
                       [('lock', 'b'), ('load', 'r', 'x'), ('unlock', 'b')]], {'x': 0}, locks=['a', 'b'])
        actions = schedule(0, 0, 0, 1, 1, 1, 1, 2, 2, 2)
        accesses, races = happens_before_races(model, actions)
        self.assertFalse(races)
        self.assertTrue(all(a <= b for a, b in zip(accesses[0].clock, accesses[1].clock)))
        self.assertEqual(model.local_store(model.replay(actions), 2)['r'], 7)

    def test_replay_rejects_disabled_actions(self):
        model = increment_model('lock')
        with self.assertRaises(ValueError): model.replay(schedule(0, 1))
        with self.assertRaises(ValueError): model.replay((('flush', 0),))
        with self.assertRaises(ValueError): happens_before_races(store_buffer_model('fifo'), ())

    def test_model_validation_rejects_unsupported_or_misspelled_syntax(self):
        for commands in [[('store', 'unknown', 1)], [('store', 'x', 'missing')],
                         [('while', True, [])], [('load', '', 'x')], [('assert', ('/', 1, 0))]]:
            with self.assertRaises(ValueError): Model([commands], {'x': 0})
        with self.assertRaises(ValueError): Model([[('rmw_add', 'x', 1)]], {'x': 0}, memory='fifo')
        with self.assertRaises(ValueError): Model([[('lock', 'm')]], {}, locks=['m'], memory='fifo')
        with self.assertRaises(ValueError): Model([], {'x': True})

    def test_separately_locked_accesses_can_lose_update_without_races(self):
        body = [('lock', 'm'), ('load', 'r', 'x'), ('unlock', 'm'),
                ('local', 'r', ('+', 'r', 1)), ('lock', 'm'),
                ('store', 'x', 'r'), ('unlock', 'm')]
        model = Model([body, body], {'x': 0}, locks=['m'])
        actions = schedule(0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 1)
        state = model.replay(actions)
        self.assertTrue(model.terminal(state))
        self.assertEqual(model.shared_store(state)['x'], 1)
        self.assertFalse(happens_before_races(model, actions)[1])
