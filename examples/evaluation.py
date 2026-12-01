"""A deterministic instructional evaluation with separately justified task labels.

Counts are program-level observations, not bug counts or timing measurements.
Unsupported cases, incomplete runs, and erroneous safety claims stay explicit.
"""
import argparse
import json
import platform
from pathlib import Path
from examples.analyzer import analyze_source
from examples.frontend import parse
from examples.interval_analyzer import compile_program
from examples.pebble import execute
from examples.provenance import digest, fingerprint

ROOT = Path(__file__).resolve().parents[1]
CONFIGURATIONS = {
    'ascending': dict(narrowing_rounds=0),
    'narrowed': dict(narrowing_rounds=8),
    'budget-zero': dict(narrowing_rounds=8, update_limit=0),
}
CODE = ('evaluation.py', 'analyzer.py', 'frontend.py', 'interval_analyzer.py',
        'intervals.py', 'pebble.py', 'provenance.py')


def load_tasks(path=None):
    manifest = json.loads((Path(path) if path else ROOT / 'examples/benchmarks/tasks.json').read_text())
    if manifest.get('schema') != 1: raise ValueError('unsupported benchmark schema')
    if manifest.get('unit') != 'one source program with one assertion':
        raise ValueError('counting unit must be one source program with one assertion')
    if not isinstance(manifest.get('selection'), str) or not manifest['selection'].strip():
        raise ValueError('manifest must describe task selection')
    if not isinstance(manifest.get('tasks'), list):
        raise ValueError('tasks must be a list')
    tasks, ids = [], set()
    for record in manifest['tasks']:
        task = dict(record)
        if task['id'] in ids: raise ValueError('duplicate benchmark identifier')
        ids.add(task['id'])
        if task['label'] not in ('safe', 'unsafe', 'unsupported'): raise ValueError('unknown oracle label')
        if not isinstance(task.get('reason'), str) or not task['reason'].strip():
            raise ValueError('task requires nonempty rationale text; validity needs human review')
        data = (ROOT / task['path']).read_bytes()
        if digest(data) != task['sha256']: raise ValueError('source changed: review oracle before updating its hash')
        task['source'] = data.decode('utf-8')
        if task['label'] != 'unsupported':
            ast = parse(task['source']).program
            graph = compile_program(ast)
            if sum(node.kind == 'error' for node in graph.nodes.values()) != 1:
                raise ValueError('this instructional suite requires one assertion per eligible task')
            if task['label'] == 'unsafe':
                if task['witness'] is None: raise ValueError('unsafe task lacks a witness')
                run = execute(ast, {x: 0 for x in graph.variables}, task['witness'], fuel=100)
                if run.status != 'error': raise ValueError('unsafe oracle witness does not replay')
                task['oracle_replay'] = 'assertion-error'
            else:
                task['oracle_replay'] = 'not-applicable: proof rationale supplied'
        tasks.append(task)
    return tasks


def summarize(rows):
    counts = {key: 0 for key in ('submitted', 'eligible', 'safe_tasks', 'unsafe_tasks',
              'completed', 'incomplete', 'invalid', 'safe_proved', 'safe_warned',
              'unsafe_warned', 'unsafe_certified', 'unsupported_rejected', 'unsupported_accepted')}
    counts['ascending_updates'] = 0
    for row in rows:
        label, status = row['label'], row['status']
        counts['submitted'] += 1
        if label == 'unsupported':
            counts['unsupported_rejected' if status == 'rejected' else 'unsupported_accepted'] += 1
            continue
        if label not in ('safe', 'unsafe'): raise ValueError('unknown oracle label')
        counts['eligible'] += 1
        counts[label + '_tasks'] += 1
        counts['ascending_updates'] += row.get('ascending_updates', 0)
        if status in ('safe', 'unproved'):
            counts['completed'] += 1
            if label == 'safe': counts['safe_proved' if status == 'safe' else 'safe_warned'] += 1
            else: counts['unsafe_certified' if status == 'safe' else 'unsafe_warned'] += 1
        elif status == 'incomplete': counts['incomplete'] += 1
        else: counts['invalid'] += 1
    def ratio(numerator, denominator):
        return {'numerator': numerator, 'denominator': denominator,
                'value': None if denominator == 0 else numerator / denominator}
    counts['completion_rate'] = ratio(counts['completed'], counts['eligible'])
    counts['safe_proof_rate'] = ratio(counts['safe_proved'], counts['safe_tasks'])
    counts['unsafe_fraction_of_warnings'] = ratio(counts['unsafe_warned'], counts['unsafe_warned'] + counts['safe_warned'])
    return counts


def evaluate(tasks=None, configurations=None):
    tasks = load_tasks() if tasks is None else tasks
    configurations = CONFIGURATIONS if configurations is None else configurations
    runs, summaries = [], {}
    for name, options in configurations.items():
        current = []
        for task in tasks:
            row = {key: task[key] for key in ('id', 'path', 'sha256', 'label', 'reason', 'witness')}
            row['oracle_replay'] = task.get('oracle_replay', 'not-applicable: unsupported')
            row['configuration'] = name
            try:
                report = analyze_source(task['source'], task['path'], **options)
                row.update(status=report['status'], ascending_updates=report['statistics']['ascending_updates'], report=report)
            except ValueError as error:
                row.update(status='rejected' if task['label'] == 'unsupported' else 'invalid_input', message=str(error))
            current.append(row)
        runs.extend(current)
        summaries[name] = summarize(current)
    return {'schema': 1, 'scope': 'instructional program-level suite; no timing or generalization claim',
            'python': platform.python_version(), 'configurations': configurations,
            'code_sha256': fingerprint(CODE),
            'runs': runs, 'summaries': summaries}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    result = evaluate()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result['summaries'], sort_keys=True, indent=2, allow_nan=False))
    return 1 if any(s['unsafe_certified'] or s['invalid'] or s['unsupported_accepted'] for s in result['summaries'].values()) else 0


if __name__ == '__main__':
    raise SystemExit(main())
