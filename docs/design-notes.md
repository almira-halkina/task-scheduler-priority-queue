# Design notes

## 1. The utility function, and why these weights

Each task scores a priority from three terms:

```
priority = base_weight[category] × (2 if fixed_start_time else 1) + 5 × (tasks unblocked)
```

**Base weights** (necessity 40, academic 30, professional 20, life-quality 10) are an ordinal
encoding of a preference ranking, not measured quantities. The spacing of 10 is arbitrary; what
the model actually commits to is the *ordering*, plus the claim that one category step is worth
roughly two unblocked dependents. Nothing was calibrated against outcomes.

**The ×2 multiplier on fixed-time tasks** encodes loss aversion: missing a task with a hard start
time forfeits it entirely, whereas a flexible task merely slips. Doubling is the conventional
loss-aversion ratio from prospect theory. It is a modelling choice, not a derivation.

**The unlock bonus** (+5 per dependent task) makes a task's priority partly a function of its
position in the dependency graph, so bottleneck tasks surface earlier than their category alone
would place them.

### Sensitivity

The output schedule is not very sensitive to the base weights, because dependency and fixed-time
constraints dominate: most tasks are only eligible during a narrow window, so priority rarely gets
to act as a tiebreaker between many candidates. It *is* sensitive to the unlock bonus — raising it
past ~10 makes graph position outrank category entirely and inverts the ordering of early-morning
tasks. A scoring function without the loss-aversion multiplier produces the same schedule here,
because fixed-time tasks are already gated by the clock (see §2).

## 2. Fixed vs. flexible tasks — and an honest limitation

Fixed-time tasks are handled in **two** places, which pull in different directions:

1. **In the priority calculation.** A fixed start time doubles base utility, so a fixed task
   outranks a flexible task of the same category.
2. **In eligibility gating.** `get_tasks_ready` refuses to enqueue a fixed task while
   `current_time < start_time`.

The second mechanism largely overrides the first. Because a fixed task cannot enter the heap
before its start time, its inflated priority only matters for tie-breaking against whatever else
happens to be eligible at that same moment.

**This means the scheduler does not schedule tasks in global priority order, and it cannot.** It is
greedy over the *currently eligible* set: at each step it takes the highest-priority task among
those whose prerequisites are met and whose start time has arrived. A global priority ordering
would be infeasible in general — a high-priority task may depend on a low-priority one, and a
fixed-time task cannot be pulled earlier no matter what it scores. Priority resolves contention
within the feasible set; it does not override feasibility.

## 3. When the scheduler fails to produce a schedule

Four distinct failure modes, only the first of which is currently detected:

| Failure | Detected? | Behaviour |
|---|---|---|
| Dependency deadlock (cycle, or unsatisfiable prerequisite) | Yes | Halts, reports remaining tasks as dependency-blocked |
| A fixed task whose prerequisites cannot finish before its start time | No | The task is silently never scheduled and counted as missed |
| Two fixed tasks whose windows overlap | No | The second is silently dropped |
| Total duration exceeds the day horizon | No | The schedule simply runs past midnight |

The first case is handled by the `else` branch that breaks when the heap is empty and there are no
future fixed start times. The other three would need interval-conflict detection and a horizon
check — deliberately out of scope, but they are the reason the "missed tasks" count is a floor and
not a diagnosis.

### A question worth answering explicitly

*Under what condition is a task not in the heap, without dependencies, and not yet started?*

Exactly one: it has a fixed `start_time` still in the future. `get_tasks_ready` reaches the
`continue` and leaves status at `NOT_STARTED`. This is also what the `future_times` branch scans
for, and it is the state that lets the scheduler distinguish "wait" from "deadlocked" — if such
tasks exist, fast-forward; if none do and the heap is empty, nothing can ever become eligible.

## 4. Complexity — including a correction

An earlier version of this analysis wrote `O(n) × O(n log n) ≈ O(n² log n) → O(n²)`. **That step is
wrong.** The log factor cannot be dropped: for any n > 1, n² log n > n², and the two differ by an
unbounded factor asymptotically.

The correct position is narrower. `O(n² log n)` is the bound on the heap-driven portion. It is
*empirically indistinguishable* from `n²` over the range tested (n = 10–300), because log n only
moves from ≈2.3 to ≈5.7 across that whole range — under a 2.5× change while n² changes by 900×. A
one-parameter fit cannot separate the two curves with that little leverage, which is why both
score high R². "n² fits best" is a statement about the resolution of the experiment, not evidence
that the log factor is absent.

### Why the *worst* case is faster in wall-clock time than the *best* case

This is the most interesting result in the benchmark, and it is not a measurement error.

Measured at n = 290, median of 25 trials:

| Case | Asymptotic | Measured |
|---|---|---|
| Best (fixed times, no dependencies) | O(n²) | 17.3 ms |
| Average (~40% single dependency) | O(n² log n) | 79.2 ms |
| Worst (maximal dependency chain) | O(n³) | **9.5 ms** |

The worst case is asymptotically cubic and runs in *half* the time of the quadratic best case. The
asymptotic ordering is correct; the constants invert it over the tested range.

- **Worst case** spends nearly all its time inside `id in t.dependencies` and `list.remove` —
  operations that loop in C, at roughly nanoseconds per element. Its n³ term is
  ≈ n³/6 ≈ 4×10⁶ element comparisons, which at C speed is milliseconds.
- **Best case** spends its time in `get_tasks_ready`, `check_unscheduled_tasks`, and the
  `future_times` comprehension — four separate *interpreter-level* loops over all n tasks per
  iteration, at ~50–100 ns per element. That is only ≈3.4×10⁵ operations, but each costs 30–50×
  more than a C-level comparison.

So the crossover has not been reached: n would need to grow by roughly another order of magnitude
before the cubic term overwhelms the interpreter-overhead constant. This is a concrete instance of
the general point that asymptotic classes describe behaviour in the limit and say nothing about
which algorithm is faster at the sizes you actually run.

It is also why the worst case fits `n²` empirically (R² = 0.998) despite being cubic: over
n ≤ 290 the measured curve is still dominated by the same O(n) scans that bound the best case, and
the cubic term has not yet separated from them.

### The peak in the best-case curve — resolved

An earlier version of this benchmark showed a pronounced spike near n ≈ 240 in the best case and
n ≈ 220 in the worst. It was a benchmarking artefact, not algorithmic behaviour.

The harness reported the **mean** across trials, which is not robust to outliers, and the
measurements were taken on shared cloud CPU where a single descheduled trial inflates the mean for
that input size alone — hence a spike at one n rather than a sustained change in slope. (A prior
write-up described the harness as recording the median while the code computed the mean; that
discrepancy is what prompted the check.)

Switching to the median removed the spikes completely and improved every fit:

| Case | R² (mean) | R² (median) |
|---|---|---|
| Best | 0.889 | 0.997 |
| Average | 0.967 | 0.999 |
| Worst | 0.852 | 0.998 |

The average case now fits `n² log n` marginally better than `n²`, which is the expected result:
it is the only one of the three where the heap holds many tasks at once, so it is the only one
where heap comparisons contribute a genuine log factor. That the fitter can see this at all is a
consequence of the noise reduction — under the mean it was invisible.

## 5. The improvement that isn't implemented

Every quadratic term traces to the same root cause: dependencies live in per-task Python lists that
must be rescanned in full on every iteration. Replacing that with an explicit DAG — edges from each
task to its dependents, plus a per-task counter of unresolved prerequisites — means completing a
task touches only its direct dependents rather than the whole list. Combined with an event queue
keyed on time instead of the repeated `future_times` scan, the scheduler would run in O(n log n).

Interval-based structures (an interval tree or a sorted event list) would additionally give
overlap detection for fixed-time tasks, closing failure modes 2–4 in §3.

Neither is implemented here. The point of the project was to build the heap and measure what the
naive structure costs; the redesign is the conclusion, not the deliverable.
