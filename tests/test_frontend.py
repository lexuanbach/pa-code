import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from examples.frontend import parse, ParseError
from examples.interval_analyzer import analyze, compile_program
from examples.analyzer import analyze_source, main, entry_restriction
from examples.intervals import interval
from examples.pebble import execute


class FrontendTests(unittest.TestCase):
    def test_implementation_fingerprint_changes_independently_of_source(self):
        from examples.provenance import fingerprint, ANALYZER_CODE, ROOT
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            for name in ANALYZER_CODE:
                (directory / name).write_bytes((ROOT / 'examples' / name).read_bytes())
            path = directory / 'source.pebble'
            path.write_text('x := 7; assert(x == 7);')
            reports = []
            for changed in (False, True):
                if changed:
                    component = directory / 'intervals.py'
                    component.write_bytes(component.read_bytes() + b'\n# version identity probe\n')
                with patch('examples.analyzer.fingerprint',
                           side_effect=lambda names: fingerprint(names, directory)):
                    stream = io.StringIO()
                    with contextlib.redirect_stdout(stream):
                        self.assertEqual(main([str(path), '--facts', '--implementation']), 0)
                    reports.append(json.loads(stream.getvalue()))
            first, second = reports
            first_identity = first.pop('implementation')
            second_identity = second.pop('implementation')
            self.assertNotEqual(first_identity, second_identity)
            self.assertEqual(first, second)
            self.assertEqual(first['source_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_precedence_associativity_and_unary_minus(self):
        source = 'out := 10 - 3 - 2 * -4;'
        ast = parse(source).program
        self.assertEqual(ast, [('assign', 'out', ('-', ('-', 10, 3), ('*', 2, ('-', 0, 4))))])
        self.assertEqual(execute(ast, {'out': 0}).store['out'], 15)
        self.assertEqual(execute(parse('out := (10 - 3 - 2) * -4;').program, {'out': 0}).store['out'], -20)

    def test_boolean_precedence_and_comparison_desugaring(self):
        ast = parse('assert(x >= -2 and x != 0 or not (x > 3));').program
        for x in range(-5, 6):
            expected = x >= -2 and x != 0 or not (x > 3)
            self.assertEqual(execute(ast, {'x': x}).status, 'done' if expected else 'error')
        self.assertEqual(parse('assert(!(x == 0) && (x <= 1 || x > 2));').program,
                         parse('assert(not (x == 0) and (x <= 1 or x > 2));').program)

    def test_parentheses_keep_integer_and_boolean_categories(self):
        self.assertEqual(execute(parse('assert(((x+1)*2) == 6);').program, {'x': 2}).status, 'done')
        for bad in ['x := true;', 'assert(1);', 'assert(x < 1 < 2);',
                    'x := (x == 0) + 1;', 'assert(1 and true);', 'assert(not x < 0);']:
            with self.subTest(bad=bad), self.assertRaises(ParseError): parse(bad)

    def test_all_commands_and_nested_control_execute(self):
        source = '''x := input(); assume(0 <= x and x <= 3);
        i := 0; out := 0;
        while (i < x) {
            if (i == 1) { out := out + 10; }
            else { out := out + 1; skip; }
            i := i + 1;
        }
        assert(out >= 0);'''
        ast = parse(source).program
        for x, expected in [(0, 0), (1, 1), (2, 11), (3, 12)]:
            run = execute(ast, {'x': 0, 'i': 0, 'out': 0}, [x])
            self.assertEqual((run.status, run.store['out']), ('done', expected))
        self.assertEqual(execute(ast, {}, [-1]).status, 'blocked')

    def test_nested_source_spans_and_error_node_provenance(self):
        source = '// header\nwhile (x < 2) {\n  if (x == 0) {\n    assert(false);\n  } else { x := 2; }\n}\n'
        parsed = parse(source)
        span = parsed.locations[(0, 'body', 0, 'then', 0)]
        self.assertEqual((span.line, span.column, span.end_line, span.end_column), (4, 5, 4, 19))
        graph = compile_program(parsed.program, parsed.locations)
        error = next(n for n, node in graph.nodes.items() if node.kind == 'error')
        self.assertEqual(graph.sources[error], span)
        self.assertNotIn(0, graph.sources)  # Synthetic exit has no statement span.

    def test_reject_unsupported_or_incomplete_syntax_with_location(self):
        for source in ['x := 1 / 0;', 'assert(false); @', 'x = 1;',
                       'if (true) { skip; }', 'while (true) {', 'x := input() + 1;',
                       'x := f();', 'skip; }', 'true := 3;', 'x := 0; /* comment */']:
            with self.subTest(source=source), self.assertRaises(ParseError): parse(source)
        with self.assertRaises(ParseError) as error: parse('skip;\n  @')
        self.assertEqual((error.exception.line, error.exception.column), (2, 3))

    def test_empty_source_comments_and_crlf(self):
        self.assertEqual(parse('// no commands\r\n').program, [])
        parsed = parse('// comment\r\n  skip; // final')
        self.assertEqual(parsed.program, [('skip',)])
        self.assertEqual((parsed.locations[(0,)].line, parsed.locations[(0,)].column), (2, 3))

    def test_source_metadata_does_not_change_analysis(self):
        parsed = parse(Path('examples/programs/counter.pebble').read_text())
        plain = analyze(parsed.program, narrowing_rounds=8)
        mapped = analyze(parsed.program, narrowing_rounds=8, locations=parsed.locations)
        self.assertEqual((plain.status, plain.states, plain.warnings), (mapped.status, mapped.states, mapped.warnings))
        self.assertEqual(plain.graph.nodes, mapped.graph.nodes)
        self.assertEqual(plain.graph.headers, mapped.graph.headers)

    def test_report_proved_warning_and_unreachable_assertions(self):
        report = analyze_source('assert(x == 0);', initial={'x': interval(0, 0)})
        self.assertEqual(report['status'], 'safe')
        self.assertEqual(report['assertions'][0]['status'], 'proved')
        report = analyze_source('x := input(); y := x; assert(x == y);')
        self.assertEqual(report['status'], 'unproved')
        self.assertEqual(report['assertions'][0]['status'], 'warning')
        report = analyze_source('assume(false); assert(false);')
        self.assertEqual(report['status'], 'safe')
        self.assertEqual(report['assertions'][0]['status'], 'unreachable')
        self.assertEqual(analyze_source('assert(false);')['status'], 'unproved')

    def test_budget_never_becomes_safe_from_empty_warning_list(self):
        report = analyze_source('x := 0; assert(false);', update_limit=0)
        self.assertEqual((report['status'], report['engine_status']), ('incomplete', 'budget'))
        self.assertFalse(report['postfixpoint_checked'])
        self.assertEqual(report['assertions'][0]['status'], 'incomplete')

    def test_failed_audit_cannot_certify_and_facts_are_json_safe(self):
        with patch('examples.analyzer.audit', return_value=False):
            self.assertEqual(analyze_source('assert(true);')['status'], 'internal_error')
        report = analyze_source('assert(x < 2);', include_facts=True)
        self.assertEqual(report['entry']['x'], ['-inf', '+inf'])
        json.dumps(report, allow_nan=False)
        self.assertEqual(report['source_sha256'], hashlib.sha256(b'assert(x < 2);').hexdigest())
        self.assertEqual(report, analyze_source('assert(x < 2);', include_facts=True))

    def test_entry_is_explicit_unknown_by_default_and_input_overwrites_it(self):
        self.assertEqual(analyze_source('assert(x == 0);')['status'], 'unproved')
        self.assertEqual(analyze_source('assert(x == 0);', initial={'x': interval(0, 0)})['status'], 'safe')
        self.assertEqual(analyze_source('x := input(); assert(x == 0);', initial={'x': interval(0, 0)})['status'], 'unproved')
        for value in ['x=4:2', 'x=inf:inf', 'x=-inf:-inf', 'x=1', '=0:1']:
            with self.assertRaises(ValueError): entry_restriction(value)
        self.assertEqual(entry_restriction('x=-inf:3')[1].hi, 3)
        with self.assertRaises(ValueError): analyze_source('skip;', initial={'x': interval(0, 1)})

    def test_cli_exit_codes_and_exact_source_fingerprint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.pebble'
            for source, options, expected, status in [
                ('assert(true);', [], 0, 'safe'), ('assert(false);', [], 1, 'unproved'),
                ('x := 0; assert(false);', ['--updates', '0'], 2, 'incomplete'),
                ('x := 1/0;', [], 3, 'invalid_input')]:
                path.write_text(source)
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream): code = main([str(path)] + options)
                self.assertEqual(code, expected)
                self.assertEqual(json.loads(stream.getvalue())['status'], status)
            path.write_bytes(b'// x\r\nassert(true);\r\n')
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream): main([str(path)])
            self.assertEqual(json.loads(stream.getvalue())['source_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_cli_rejects_duplicate_entries_and_negative_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.pebble'; path.write_text('assert(x == 0);')
            for options in [['--entry', 'x=0:0', '--entry', 'x=1:1'], ['--updates', '-1'], ['--entry', 'y=0:1']]:
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream): code = main([str(path)] + options)
                self.assertEqual(code, 3)
                self.assertEqual(json.loads(stream.getvalue())['status'], 'invalid_input')
