"""Finite straight-line concurrency models: SC and a toy FIFO store buffer.

Each thread has private zero-initialized registers and explicit shared loads /
stores. Mutexes and atomic RMW are SC-only. No loops, forks, waits, pointers,
fences, compiler transformations, or complete language memory model.
"""
from collections import deque
from dataclasses import dataclass
from examples.pebble import arithmetic, boolean
from examples.interval_analyzer import validate_arithmetic, validate_boolean, variables


@dataclass(frozen=True)
class State:
    pcs: tuple
    shared: tuple
    registers: tuple
    owners: tuple
    buffers: tuple
    error: object = None


class Model:
    def __init__(self, threads, shared, locks=(), memory='sc'):
        self.threads = tuple(tuple(t) for t in threads)
        if memory not in ('sc', 'fifo'):
            raise ValueError('memory must be sc or fifo')
        self.memory = memory
        if any(not isinstance(k, str) or not k or type(v) is not int for k, v in shared.items()):
            raise ValueError('shared cells need nonempty names and integer values')
        locks = tuple(locks)
        if any(not isinstance(k, str) or not k for k in locks) or len(set(locks)) != len(locks):
            raise ValueError('locks need distinct nonempty names')
        self.cells, self.locks = tuple(sorted(shared)), tuple(sorted(locks))
        self.cell_index = {n: i for i, n in enumerate(self.cells)}
        self.lock_index = {n: i for i, n in enumerate(self.locks)}
        all_names = []
        for thread in self.threads:
            names, used = set(), set()
            for command in thread:
                if not isinstance(command, tuple) or not command:
                    raise ValueError('invalid instruction')
                op = command[0]
                if op in ('load', 'local') and len(command) == 3:
                    if not isinstance(command[1], str) or not command[1]:
                        raise ValueError('invalid register')
                    names.add(command[1])
                if op == 'load' and len(command) == 3:
                    if command[2] not in self.cell_index:
                        raise ValueError('unknown shared cell')
                elif op == 'store' and len(command) == 3:
                    if command[1] not in self.cell_index:
                        raise ValueError('unknown shared cell')
                    validate_arithmetic(command[2]); used.update(variables(command[2]))
                elif op == 'local' and len(command) == 3:
                    validate_arithmetic(command[2]); used.update(variables(command[2]))
                elif op == 'rmw_add' and len(command) == 3:
                    if memory != 'sc' or command[1] not in self.cell_index or type(command[2]) is not int:
                        raise ValueError('atomic addition requires SC, a declared cell, and an integer delta')
                elif op in ('lock', 'unlock') and len(command) == 2:
                    if memory != 'sc' or command[1] not in self.lock_index:
                        raise ValueError('mutex operation requires SC and a declared lock')
                elif op == 'assert' and len(command) == 2:
                    validate_boolean(command[1]); used.update(variables(command[1]))
                else:
                    raise ValueError(f'unsupported instruction {command!r}')
            if not used <= names:
                raise ValueError('expression refers to an undeclared private register')
            all_names.append(tuple(sorted(names)))
        self.names = tuple(all_names)
        self.initial = State((0,) * len(self.threads), tuple(shared[n] for n in self.cells),
                             tuple((0,) * len(names) for names in self.names),
                             (-1,) * len(self.locks), ((),) * len(self.threads))

    def shared_store(self, state):
        return dict(zip(self.cells, state.shared))

    def local_store(self, state, thread):
        return dict(zip(self.names[thread], state.registers[thread]))

    def terminal(self, state):
        return (state.error is None and all(pc == len(t) for pc, t in zip(state.pcs, self.threads))
                and not any(state.buffers))

    def successors(self, state):
        if state.error is not None:
            return ()
        result = []
        for tid, (pc, thread) in enumerate(zip(state.pcs, self.threads)):
            if pc == len(thread):
                continue
            command = thread[pc]
            op = command[0]
            pcs, shared, registers = list(state.pcs), list(state.shared), list(state.registers)
            owners, buffers = list(state.owners), list(state.buffers)
            local = self.local_store(state, tid)
            error = None
            if op == 'lock':
                li = self.lock_index[command[1]]
                if owners[li] != -1:
                    continue  # Non-reentrant acquisition blocks, including self-acquisition.
                owners[li] = tid
            elif op == 'unlock':
                li = self.lock_index[command[1]]
                if owners[li] != tid:
                    error = (tid, 'unlock without ownership')
                else:
                    owners[li] = -1
            elif op == 'load':
                cell = self.cell_index[command[2]]
                local[command[1]] = next((v for c, v in reversed(buffers[tid]) if c == cell), shared[cell])
            elif op == 'store':
                cell, value = self.cell_index[command[1]], arithmetic(command[2], local)
                if self.memory == 'fifo':
                    buffers[tid] += ((cell, value),)
                else:
                    shared[cell] = value
            elif op == 'local':
                local[command[1]] = arithmetic(command[2], local)
            elif op == 'rmw_add':
                shared[self.cell_index[command[1]]] += command[2]
            elif op == 'assert' and not boolean(command[1], local):
                error = (tid, 'assertion')
            registers[tid] = tuple(local[n] for n in self.names[tid])
            pcs[tid] += 1
            target = State(tuple(pcs), tuple(shared), tuple(registers), tuple(owners), tuple(buffers), error)
            result.append((('step', tid), target))
        if self.memory == 'fifo':
            for tid, buffer in enumerate(state.buffers):
                if buffer:
                    cell, value = buffer[0]
                    shared, buffers = list(state.shared), list(state.buffers)
                    shared[cell] = value
                    buffers[tid] = buffer[1:]
                    result.append((('flush', tid), State(state.pcs, tuple(shared), state.registers,
                                                        state.owners, tuple(buffers))))
        return tuple(result)

    def replay(self, actions):
        state = self.initial
        for action in actions:
            enabled = dict(self.successors(state))
            if action not in enabled:
                raise ValueError(f'disabled or invalid action {action!r}')
            state = enabled[action]
        return state


@dataclass(frozen=True)
class Exploration:
    complete: bool
    states: frozenset
    graph: dict
    terminals: frozenset
    deadlocks: frozenset
    errors: frozenset
    previous: dict
    processed: int
    pending: int

    def witness(self, state):
        actions = []
        while self.previous[state] is not None:
            state, action = self.previous[state]
            actions.append(action)
        return tuple(reversed(actions))


def explore(model, max_states=10000):
    if type(max_states) is not int or max_states < 0:
        raise ValueError('state-processing budget must be a nonnegative integer')
    previous, pending, graph = {model.initial: None}, deque([model.initial]), {}
    terminals, deadlocks, errors = set(), set(), set()
    while pending and len(graph) < max_states:
        state = pending.popleft()
        successors = model.successors(state)
        graph[state] = successors
        if state.error is not None:
            errors.add(state)
        elif model.terminal(state):
            terminals.add(state)
        elif not successors:
            deadlocks.add(state)
        for action, target in successors:
            if target not in previous:
                previous[target] = (state, action)
                pending.append(target)
    complete = not pending
    if complete:
        assert set(graph) == set(previous)
        assert all(target in graph for edges in graph.values() for _, target in edges)
    return Exploration(complete, frozenset(previous), graph, frozenset(terminals),
                       frozenset(deadlocks), frozenset(errors), previous, len(graph), len(pending))


@dataclass(frozen=True)
class Access:
    event: int
    thread: int
    cell: str
    writes: bool
    atomic: bool
    clock: tuple


def happens_before_races(model, actions):
    """Conflicting ordinary accesses unordered by thread/lock happens-before.

    The relation is for the modeled SC trace. Atomic-RMW pairs are excluded;
    mixed ordinary/atomic conflicts remain eligible. No fork/join clock logic.
    """
    if model.memory != 'sc':
        raise ValueError('trace race detector is SC-only')
    n = len(model.threads)
    clocks = [[0] * n for _ in range(n)]
    releases = {name: [0] * n for name in model.locks}
    state, accesses, races = model.initial, [], []
    for index, action in enumerate(actions):
        enabled = dict(model.successors(state))
        if action not in enabled:
            raise ValueError('trace contains a disabled action')
        _, tid = action
        command = model.threads[tid][state.pcs[tid]]
        op = command[0]
        if op == 'lock':
            clocks[tid] = [max(a, b) for a, b in zip(clocks[tid], releases[command[1]])]
        clocks[tid][tid] += 1
        target = enabled[action]
        if op == 'unlock' and target.error is None:
            releases[command[1]] = list(clocks[tid])
        if op in ('load', 'store', 'rmw_add'):
            cell = command[2] if op == 'load' else command[1]
            access = Access(index, tid, cell, op != 'load', op == 'rmw_add', tuple(clocks[tid]))
            for old in accesses:
                conflict = (old.thread != tid and old.cell == cell and (old.writes or access.writes)
                            and not (old.atomic and access.atomic))
                ordered = (all(a <= b for a, b in zip(old.clock, access.clock))
                           or all(b <= a for a, b in zip(old.clock, access.clock)))
                if conflict and not ordered:
                    races.append((old.event, access.event))
            accesses.append(access)
        state = target
    return tuple(accesses), tuple(races)


def increment_model(protection='none'):
    body = [('load', 'r', 'x'), ('local', 'r', ('+', 'r', 1)), ('store', 'x', 'r')]
    if protection == 'lock':
        body = [('lock', 'm'), *body, ('unlock', 'm')]
    elif protection == 'rmw':
        body = [('rmw_add', 'x', 1)]
    elif protection != 'none':
        raise ValueError('unknown protection')
    return Model([body, body], {'x': 0}, locks=['m'] if protection == 'lock' else ())


def store_buffer_model(memory='sc'):
    return Model([[('store', 'x', 1), ('load', 'r', 'y')],
                  [('store', 'y', 1), ('load', 'r', 'x')]], {'x': 0, 'y': 0}, memory=memory)


if __name__ == '__main__':
    for protection in ('none', 'lock', 'rmw'):
        model = increment_model(protection)
        result = explore(model)
        outcomes = sorted({model.shared_store(s)['x'] for s in result.terminals})
        print('increments', protection, 'complete', result.complete, 'states', len(result.states), 'x', outcomes)
    for memory in ('sc', 'fifo'):
        model = store_buffer_model(memory)
        result = explore(model)
        outcomes = sorted({tuple(model.local_store(s, t)['r'] for t in (0, 1)) for s in result.terminals})
        print('store buffer', memory, 'complete', result.complete, 'registers', outcomes)
