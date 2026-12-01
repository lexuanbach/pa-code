# Executable book examples

Run these from the project root with Python 3. The core and finite-graph laboratories use only the standard library. The symbolic, deductive, and concolic laboratories require the solver package in `requirements-examples.txt`, validated here as `z3-solver==5.0.0.0`. Install it in an active virtual environment with `python3 -m pip install -r requirements-examples.txt`. Without it, solver tests are explicitly skipped; a full validation must include them.

```sh
python3 examples/pebble.py
python3 examples/fixedpoint.py
python3 examples/intervals.py
python3 -m examples.interval_analyzer
python3 -m examples.difference_bounds
python3 -m examples.partitions
python3 -m examples.summary_relations
python3 -m examples.points_to
python3 -m examples.heap_updates
python3 -m examples.type_constraints
python3 -m examples.information_flow
python3 -m examples.modelchecking
python3 -m examples.symbolic
python3 -m examples.deductive
python3 -m examples.dynamic
python3 -m examples.concolic
python3 -m examples.concurrency
python3 examples/check_numeric_rules.py
python3 -m unittest discover -s tests -v
```

- `pebble.py`: concrete execution of the integer-only Pebble core on a supplied input stream. It distinguishes normal completion, assertion error, blocked assumption, exhausted input, and fuel exhaustion.
- `fixedpoint.py`: finite-height monotone worklist solver with a final abstract-constraint audit. Its status does not independently prove transfer soundness.
- `classical.py`: forward/backward may/must bit-vector equations for a graph-reachable CFG. The Chapter 3 tables are checked in `tests/test_classical.py`; `tests/test_classical_paths.py` compares independent path oracles on acyclic graphs and retains an infinite-avoidance cycle.
- `intervals.py`: immutable mathematical-integer intervals, arithmetic, widening, threshold widening, and narrowing. Infinite bounds are markers, not floating-point program values.
- `interval_analyzer.py`: AST-to-CFG translation and an interval analysis for core Pebble, widening at structured loop headers, finite synchronous narrowing, explicit error nodes, and a post-fixpoint audit. This accepts the tuple AST used by `pebble.py`; the separate `frontend.py` and `analyzer.py` now provide the textual source interface and located reports.
- `difference_bounds.py`: integer DBM laboratory operations for Chapter 6, with explicit integer-index/range validation. It is not an integrated relational analyzer and does not implement octagon strong closure or a relational widening policy.
- `check_numeric_rules.py`: bounded concrete membership checks for the interval-squaring derivation.

For the interval analyzer, check `result.status == 'converged'` before interpreting the warning set. Empty warnings on a `budget` or `invalid` result do not establish safety. A warning is an abstract possibility, not a validated counterexample. Normal exit states describe only executions that reached normal exit; inspect warnings separately for earlier failures.

The million-bound counter demonstration needs enough narrowing rounds to propagate its recovered header bound to the error node. The documented nested-loop example can retain a warning with ordinary widening and narrowing; fixed thresholds `(0, 2, 3)` preserve the relation-free bounds needed for that case. See the regression tests for both outcomes.

The tests and prose proofs provide complementary evidence. The Python implementations are not machine-verified and are not models of C, Java, or floating-point arithmetic.

- `partitions.py`: historical partitions over interval environments, binary splitting, coarsening, and the mode-dependent request demonstration. Keys never reassert a stale predicate. This is a straight-line domain laboratory, not automatic refinement or an integrated loop analysis.
- `summary_relations.py`: finite distributive may-fact relations, unconditional generation, composition, and recursive normal-summary equations. It exhaustively checks distributivity on its tiny declared fact universe. This is not a full IFDS engine and has no call-frame or error-summary implementation.
- `points_to.py`: finite flow-insensitive inclusion constraints over non-null pointer targets, including load/store dependencies and a final constraint audit. It has no nullness or memory-validity checker. Empty sets do not mean unreachable states, and no-alias conclusions require a converged result.

The partition demonstration reports a warning after joining, after a two-history interval split, and after resetting the mode in a three-history split. A three-history sign split with the unchanged mode proves both request bounds. The recursive relation demonstration stabilizes after two growing rounds and a third stability check. The pointer example inserts six distinct edges; its regression suite checks all 120 constraint orderings and concrete prefixes of 150 seeded random straight-line programs.

- `heap_updates.py`: strong and weak field-contents updates over finite integer sets. Valid targets and singleton metadata are explicit caller assumptions; there is no inferred liveness, pointer validity, recency, or shape analysis.
- `type_constraints.py`: equation generation and occurs-checking unification for a pure simply typed expression language with pairs and monomorphic let. A separate helper solves finite recursive effect-set equations. It does not implement let polymorphism, references, subtyping, or latent-effect inference from expressions.
- `information_flow.py`: fixed LOW/HIGH classifications and a program-counter label for assignments, skip, structured branches, and loops. Its guarantee is termination-insensitive equality of final public stores for the stated deterministic integer language. It rejects inputs during execution, assertions, assumptions, calls, heap commands, and output; it makes no timing or termination-sensitive guarantee.

For the heap update helper, one target abstract cell is insufficient for a strong update unless that cell is known to represent at most one concrete live field cell. For type inference, successful unification must satisfy the generated equations, but missing equations remain a generator correctness issue. For information flow, equal-arm secret branches can be conservatively rejected; the accepted secret-controlled divergence example demonstrates the limits of its observation model.

- `symbolic.py`: exact per-path integer terms and path conditions, fresh input events, BFS exploration of the validated Pebble CFG, three-way solver results, explicit unresolved frontiers, and concrete replay of error models. It has no merging, subsumption, procedures, heap, or unbounded loop summaries. Inspect `report.complete`, `report.failures`, and `report.unresolved` separately; `report.safe` requires complete exploration with no replayed failure.
- `modelchecking.py`: finite explicit graph reachability with predecessor paths and closure audit, deadlock-totalized AF-goal, bounded bad-state reachability, and partition-image abstractions. It rejects undeclared targets. It does not implement general LTL/CTL, fairness, SAT-based BMC, or source-level predicate refinement.

The symbolic demos find a replayed input at or below -3 in the branch example, prove its nonnegative-input restriction, leave the arbitrary-bound unit counter incomplete, complete the counter with `0 <= n <= 3`, and find errors for step two at odd bounds. The graph demos distinguish depth two from depth three on the overflow model and expose an abstract path assembled from incompatible concrete edge witnesses.

- `deductive.py`: safety-aware partial-correctness verification conditions for core Pebble with user-supplied loop invariants. It uses exact loop-free backward rules, universal input, and labeled loop preservation/exit conditions. All conditions must be valid for `report.proved`. A failed condition's valuation is not a program trace. The implementation does not infer invariants, prove termination, or support procedures and heap; auxiliary loop checks are conservatively unconditional.

The deductive demos prove the unit-step counter and polynomial triangular-sum invariant, and reject the increment-two counter's preservation obligation. Tests distinguish assumption blocking from assertion failure, check nested loop summaries and input quantification, and deliberately accept a diverging program's partial contract without making a termination claim.

- `dynamic.py`: standard-library concrete CFG tracing with before/after stores, consumed inputs, explicit optional input fill, execution status, and syntactic if/while outcome coverage. The denominator excludes assertions and assumptions but includes infeasible control outcomes. A separate one-resource event monitor requires explicit trace-completion information and does not instrument heap programs.
- `concolic.py`: Z3-backed concrete-guided prefix flips, fixed initial store, fresh input events, symbolic/concrete consistency checks, zero fill for newly reached reads, target-prefix replay, and independent interpreter checks. `exhausted` means no queued work and no recorded unresolved issue; it is **not a safety result**. Unknowns, step bounds, target mismatches, and pending candidates remain explicit. No procedure, heap, external-call, or concurrency model is supplied.

The dynamic example reaches 4/4 control outcomes with inputs -1 and 1 but misses the assertion error at zero. Concolic search finds zero and the nested-gate failure (4, 7). Tests include variable-length input paths, overwritten reads, impossible flips, assertion/assumption outcomes, unknowns, budgets, and an intentionally broken solver adapter whose model is exposed by target replay.

- `concurrency.py`: finite straight-line thread models with private registers, shared integer loads/stores, SC mutexes and atomic addition, and a separate toy FIFO store-buffer mode. BFS records terminal states, errors, deadlocks, budgets, and replayable schedules. Complete exploration concerns the supplied instruction model and initial state. Buffered mode rejects mutexes and atomic addition; it is not a complete language or hardware memory model.
- `happens_before_races` in that module analyzes one supplied SC schedule using program-order and mutex-transfer vector clocks. It reports eligible conflicting ordinary accesses, excludes read/read and atomic-RMW/atomic-RMW pairs, and preserves mixed ordinary/atomic conflicts. It does not infer aliases or model fork/join, condition variables, weak-memory race rules, or all synchronization histories. One predecessor per explored machine state is **not** exhaustive race detection.

The concurrency examples enumerate lost-update outcomes {1, 2}, repairs yielding only 2, and the store-buffer litmus where both zero reads are excluded by SC but admitted by the defined FIFO model. Tests compare all 20 unprotected increment shuffles with a separate arithmetic oracle; replay deadlocks; check transitive lock clocks, separate-lock-section lost updates without races, forwarding of the newest own write, and explicit incomplete exploration.


- `optimization.py`: one structured constant-simplification pass followed by backward dead-assignment elimination for exact mathematical-integer Pebble. Whole syntax is validated before rewriting; loop-written variables are removed from constant facts; loop liveness iterates to closure. Inputs, assertions, assumptions, and potentially diverging loops remain unless control-flow simplification proves a path unexecuted. The caller declares normal output variables; private temporaries and dispatch counts are outside the observation contract.
- Its `compare` helper compares finite executions on the same initial store and ordered input tape. Complete outcomes compare status, consumed values, and selected normal outputs. Fuel/input exhaustion yields `inconclusive`, and a `match` is finite evidence, not universal translation validation. No heap, calls, machine arithmetic, code motion, maximal optimization, or machine-checked compiler proof is supplied.

Run `python3 -m examples.optimization` for the scale/waste example (seven source commands become four target commands on the shown runs), and `python3 -m unittest tests.test_optimization -v` for the focused suite. Tests cover output projection, preserved input effects, error/blocking distinction, branch joins, loop-carried liveness, nested loops, initial versus repeated guards, exact large integers, unsupported dead syntax, and bounded comparisons. A separate structured interpreter checks a small generated program family.


## Source-to-report analyzer

`frontend.py` parses a strict textual core Pebble grammar into the existing tuple AST, retaining one-based character positions and exclusive end positions for statement spans. Simple statements end with semicolons; control bodies use braces; every `if` requires `else`. Input occurs only as `x := input();`. Arithmetic is exact integer `+`, `-`, `*`; conditions support comparisons, `and`/`or`/`not` (also `&&`/`||`/`!`), and parentheses. Unary negation binds tightly: write `not (x < 0)`. Booleans and integers are separate categories. Unsupported operations, trailing invalid input, missing delimiters, and implicit coercions are rejected. Comments use `//`. Source is never host-evaluated.

`analyzer.py` connects that parser, source-aware CFG lowering, the interval engine, its closure audit, and JSON diagnostics. It does not integrate the separate DBM, pointer, symbolic, or concurrency laboratories. Entry variables default to arbitrary integers; `--entry x=0:10` is a recorded initial-state assumption, which a later input overwrites. Empty, duplicate, and unknown-variable entry restrictions are rejected.

```sh
python3 -m examples.analyzer examples/programs/request.pebble
python3 -m examples.analyzer examples/programs/counter.pebble --narrowing 8 --facts
python3 -m examples.analyzer examples/programs/relational.pebble
python3 -m unittest tests.test_frontend -v
```

Analysis exit codes: 0 `safe`, 1 `unproved`, 2 `incomplete`, 3 `invalid_input`/`internal_error`. Argument-parser usage errors follow argparse's conventional stderr/exit behavior. `safe` means assertion safety under the reported model/entry, not termination or a nonvacuous obligation. Per-assertion statuses distinguish proved, unreachable, warning, and incomplete. An abstract error state is not a concrete witness. Every report includes exact UTF-8 source SHA-256, configuration, entry, and ascending-update statistics; `--facts` adds states before graph nodes. Infinite bounds use strings and bottom uses null. Node numbers are local to a report; source mappings do not change transfer semantics.

The frontend tests cover precedence, nested control, source provenance, full-source rejection, entry/input distinction, error and assumption outcomes, budgets, audit rejection, JSON infinities, exact CRLF source hashing, and exit codes. This is an instructional parser/CLI, not a hardened resource-isolated service.


## Instructional evaluation

`evaluation.py` runs nine submitted sources under three configurations: no narrowing, eight narrowing rounds, and a zero ascending-update budget. Eight supported tasks have one assertion each (five independently justified safe, three unsafe with replayed witnesses); one division probe checks unsupported-syntax rejection. `benchmarks/tasks.json` binds labels/rationales/witnesses to source hashes. Safe rationales are human proofs, not generated certificates. This is a hand-constructed suite, not a representative sample or a runtime benchmark.

```sh
python3 -m examples.evaluation --output examples/results/evaluation.json
python3 -m unittest tests.test_evaluation -v
```

The artifact retains every run, analyzer reports, oracle evidence, source and component fingerprints, Python version, and configurations. Completed configurations prove 3/5 and 4/5 safe tasks and warn on all three unsafe tasks, with no erroneous safety claims. Budget-zero completes only the vacuous task and leaves seven incomplete. Ratios with a zero denominator are null. Unsupported, invalid, incomplete, and wrong-safe results remain visible; warnings are not called tool-generated bug witnesses. The 35 ascending updates in both complete configurations exclude narrowing cost and imply no timing comparison. Tests verify accounting, task identity, oracle binding/replay, zero denominators, and deterministic cached counts.


## Connected case studies

`case_studies.py` coordinates four explicit models: bounded reservation sources analyzed by intervals, symbolic execution, and deductive conditions; a finite resource-event control graph composed with the one-resource protocol and checked by reachability/monitor replay; final-public-store information flow contrasted with numeric bounds and a constant-output optimization; and manual historical partitions for mode-dependent cost/limit pairs. Six source files are in `examples/cases`; demonstration results are in `examples/results/case-studies.json`.

```sh
python3 -m examples.case_studies
python3 -m unittest tests.test_case_studies -v
```

Reservation SMT checks require the pinned optional Z3 dependency. The good guard remains an interval warning but is proved by both complete symbolic exploration and the loop-free deductive condition; the weakened guard yields a concretely replayed failure. Solver unknowns remain unresolved. The resource product proves valid operations and closed resources at completed exits after repair; an infinite use loop still prevents guaranteed eventual completion. It is a supplied event model, not heap instrumentation. Information flow observes final LOW stores only; a bounded public bit can still leak, while constant propagation exposes a secure constant release. Partitions are explicitly constructed, not automatically inferred.

The case-study tests cover all 81 admitted reservation input pairs per version, real and unknown solver outcomes, monitor/product agreement on bounded paths, invalid resource operations, the cleanup/liveness distinction, partition coverage and a real failing arm, paired concrete secret executions, and optimization of a false-alarm example. Finite checks supplement the chapter's arithmetic and inductive arguments. Tool composition does not extend any component's semantic scope automatically.


## Project-design support

`python3 -m examples.project_designs` reproduces the small checks behind Chapter 14's proposed projects; retained output is `examples/results/project-design-checks.json`. Existing DBM operations check the supplied counter invariant's initialization, unit-step preservation, and exit equality, and reject increment-two preservation. A supplied reverse-dependency graph yields the affected set H/F/R; separate inlined core executions show why changing a helper from n+1 to n-1 invalidates a positive-return assertion at n=0. These are local design checks, **not** completed relational, interprocedural, incremental, or compiler-validation projects. The chapter explicitly leaves those extensions as student work.


## Audit follow-up interfaces

- DBM operations reject Boolean, negative, and out-of-range indices. `None` represents dimensionless bottom, so its upper index bound cannot be checked; type and lower-bound checks still apply.
- Type constraints carry `Origin(path, description)` records. Paths use tuple child indices from the root, survive arrow/pair decomposition, and are retained on `TypeFailure`. Child equations precede enclosing applications. The reported failing equation depends on constraint order; it is not a unique causal diagnosis of an inconsistent system.
- Symbolic witnesses require agreement between structured execution and CFG tracing, including the error node, full node/decision sequence, and consumed inputs. Disagreements stay unresolved. A falsely unsatisfiable query remains outside this witness check.
- `optimize_stages` exposes simplified and optimized ASTs. `compare_stages` retains source/intermediate/final observations at both pass boundaries. Exhausted fuel or inputs remains inconclusive; the first observed mismatch does not resolve an earlier inconclusive boundary.
- `python3 -m examples.analyzer examples/programs/request.pebble --implementation` adds six component fingerprints as report metadata. It does not change the abstract states. `provenance.py` is the shared fingerprint helper; the evaluation runner fingerprints seven components including itself.
- Benchmark loading requires nonempty rationale and selection text, the declared counting unit, and the existing source/assertion/witness checks. Schema completeness does not verify a mathematical argument.
- Each case-study result embeds source text/hashes, model identity, component fingerprints, and limits. Resource provenance serializes the supplied graph and completion convention. The JSON requires the matching source package/dependencies to run; a custom query adapter is identified but not archived.
- `tests/test_project_designs.py` is discovered by `make check`; it protects the local matrices, dependency direction, and inlined outcomes. It does not implement the proposed student projects.

See [the follow-up report](../revisions/audit-followup/REPORT.md) for requirement-level evidence.
