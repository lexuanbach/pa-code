# pa-code

Companion code for *Introduction to Program Analysis*.

The repository contains small teaching analyzers, concrete interpreters, regression tests, real-tool tutorials, and the exact code fragments and pseudocode printed in the textbook. The implementations have deliberately bounded language and modeling contracts. See [the laboratory guide](examples/README.md) and [tutorial instructions](tutorials/README.md).

## Run the laboratories

Use Python 3.12, as tested in CI. Local release checks also use Python 3.14 and Z3 5.0.0.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-examples.txt
python3 -m unittest discover -s tests -v
```

Run from the repository root so module imports and fixture paths agree.

```sh
python3 -m examples.analyzer examples/benchmarks/constant.pebble
python3 -m examples.case_studies
```

Consult `python3 -m examples.analyzer --help` for the source language and command interface. The exact benchmark filenames are listed in [examples/benchmarks](examples/benchmarks).

## Find textbook code

- [Listings and pseudocode](snippets/README.md)
- [Machine-readable mapping of every code occurrence](snippet-index.json)
- [Analysis implementations](examples)
- [Regression tests](tests)
- [Clang, AddressSanitizer, and Z3 tutorials](tutorials)

Every textbook listing and inline code fragment links to a file in a fixed repository commit. In `snippet-index.json`, `line` is the location in the book source after link annotations are removed. It identifies the extraction input, while `target` identifies the exact public artifact. Inline indexes include short names and notation as well as program fragments. They should not all be run as programs. The pseudocode states algorithms and contracts, while the Python laboratories implement the supported teaching cases described in their guide.

The book manuscript, literature PDFs, and internal review reports are not part of this code repository. No external model API is needed for the supplied candidate-invariant checks.
