"""Fixed-label checker for termination-insensitive final-public-store security.

Accepted syntax: integer assignment, skip, structured if and while, sequence.
No inputs during execution, assertions, assumptions, heap, calls, or output.
Initial stores supply inputs. Labels are fixed LOW/HIGH, and every variable
must be declared. Acceptance concerns the restricted theorem in the Dependencies and Information Flow section;
it does not establish timing or termination-sensitive noninterference.
"""
from dataclasses import dataclass
from examples.interval_analyzer import (validate_arithmetic, validate_boolean,
                                       variables)

LOW, HIGH = 0, 1


@dataclass(frozen=True)
class Violation:
    path: tuple
    target: str
    expression_label: int
    control_label: int
    target_label: int


def check(program, labels):
    labels = dict(labels)
    if any(not isinstance(name, str) or not name or type(label) is not int or
           label not in (LOW, HIGH) for name, label in labels.items()):
        raise ValueError('labels must map variable names to LOW or HIGH')
    violations = []

    def label_of(expr, boolean=False):
        (validate_boolean if boolean else validate_arithmetic)(expr)
        names = variables(expr)
        if not names <= labels.keys():
            raise ValueError(f'undeclared variables {sorted(names - labels.keys())}')
        return max((labels[name] for name in names), default=LOW)

    def commands(sequence, pc, prefix):
        if not isinstance(sequence, (tuple, list)):
            raise ValueError('command sequence must be a list or tuple')
        for i, command in enumerate(sequence):
            path = prefix + (i,)
            if not isinstance(command, tuple) or not command:
                raise ValueError('invalid command')
            op = command[0]
            if op == 'skip' and len(command) == 1:
                continue
            if op == 'assign' and len(command) == 3:
                name, expr = command[1:]
                if name not in labels:
                    raise ValueError(f'undeclared target {name}')
                value_label = label_of(expr)
                if max(pc, value_label) > labels[name]:
                    violations.append(Violation(path, name, value_label, pc, labels[name]))
            elif op == 'if' and len(command) == 4:
                nested = max(pc, label_of(command[1], boolean=True))
                commands(command[2], nested, path + ('then',))
                commands(command[3], nested, path + ('else',))
            elif op == 'while' and len(command) == 3:
                nested = max(pc, label_of(command[1], boolean=True))
                commands(command[2], nested, path + ('body',))
            else:
                raise ValueError(f'unsupported information-flow command {command!r}')

    commands(program, LOW, ())
    return tuple(violations)


def public_projection(store, labels):
    return {name: store[name] for name, level in labels.items() if level == LOW}


def accepted_example():
    return [('assign', 'result', ('+', 'budget', 1)),
            ('if', ('<=', 'secret', 0),
             [('assign', 'scratch', ('+', 'result', 4))],
             [('assign', 'scratch', ('+', 'secret', 'result'))]),
            ('assign', 'result', ('+', 'result', 2))]


if __name__ == '__main__':
    labels = {'budget': LOW, 'result': LOW, 'secret': HIGH, 'scratch': HIGH}
    print('accepted computation:', not check(accepted_example(), labels))
    leaking = [('if', ('==', 'secret', 0), [('assign', 'result', 1)], [('skip',)])]
    for finding in check(leaking, labels):
        print('implicit-flow violation:', finding)
    divergence = [('while', ('not', ('==', 'secret', 0)), [('skip',)]),
                  ('assign', 'result', 1)]
    print('termination-insensitive example accepted:', not check(divergence, labels))
