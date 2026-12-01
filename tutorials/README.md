# Real-tool tutorials

Run from the repository root. The examples are intentionally small and include
faulty and repaired variants. Their observations do not certify unrelated code.

## Prerequisites and reproduction

- A Clang installation with Static Analyzer and AddressSanitizer support.
- Python 3 and `z3-solver==5.0.0.0` (`python3 -m pip install -r requirements-examples.txt`).
- `python3 tutorials/run_tutorials.py` runs the three tutorials, validates the
  intended outcomes, and writes `tutorials/results/tool-runs.json`.
- Executables and debug products go under ignored `build/tutorials/`.

The retained run used Apple Clang 21.0.0 (clang-2100.0.123.102), arm64 macOS,
and Z3 5.0.0. Exact environment and complete commands are in the transcript.
Other tool versions may change wording, model values, addresses, and stack traces.

## Clang Static Analyzer

```sh
clang --analyze -Xanalyzer -analyzer-output=text tutorials/clang/null_bad.c
clang --analyze -Xanalyzer -analyzer-output=text tutorials/clang/null_fixed.c
```

The bad version reports a null dereference along its null branch. The repaired
version returns zero on that branch. No diagnostic on this example is not a
whole-program memory-safety proof; non-null callers still need a live readable
integer. The analyzer may return process status zero while issuing a warning.

Official references: [overview](https://clang.llvm.org/docs/ClangStaticAnalyzer.html),
[driver options](https://clang.llvm.org/docs/ClangCommandLineReference.html), and
[whole-build workflows](https://clang.llvm.org/docs/analyzer/user-docs/CommandLineUsage.html).

## AddressSanitizer

```sh
mkdir -p build/tutorials
clang -O1 -g -fsanitize=address -fno-omit-frame-pointer tutorials/asan/bounds_bad.c -o build/tutorials/bounds_bad
build/tutorials/bounds_bad 3
build/tutorials/bounds_bad 4
clang -O1 -g -fsanitize=address -fno-omit-frame-pointer tutorials/asan/bounds_fixed.c -o build/tutorials/bounds_fixed
build/tutorials/bounds_fixed 4
```

Index 3 completes; index 4 in the bad program produces `heap-buffer-overflow`
and a nonzero exit. The fixed program rejects 4 with exit 1 and no sanitizer
error. An ordinary nonzero program exit is distinct from a sanitizer report.
The fixture accepts small decimal arguments; it does not model robust parsing
of arbitrary input through `atoi`.

Official reference: [AddressSanitizer](https://clang.llvm.org/docs/AddressSanitizer.html).

## Z3

```sh
python3 tutorials/z3/reservation.py
```

The correct remaining-capacity guard gives `unsat` for the encoded error query.
The weakened guard gives `sat` and a witness whose failure is replayed with
Python integer arithmetic. The retained witness is requested=8, used=1; another
valid witness is equally acceptable. `unknown` must remain unresolved.

Official reference: [Z3 Python introduction](https://microsoft.github.io/z3guide/programming/Z3%20Python/Introduction/).

## LLM proposal validation

Run `python3 tutorials/llm/validate_candidates.py` to validate explicit candidate
fixtures. No model call or measured LLM success rate is implied. The checker
accepts only a small JSON predicate grammar and checks entry, step, and exit
obligations for its fixed integer loop. A separate concrete execution records
the stride-two mutant's failure at n=1. The retained report is
`tutorials/results/candidate-validation.json`; run
`python3 -m unittest tests.test_llm_candidates -v` for focused acceptance checks.
