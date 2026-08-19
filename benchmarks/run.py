"""Empirical scaling of the scheduler across best, average and worst inputs.

Measures ``run_task_scheduler`` end to end rather than timing heap operations in
isolation, because the dominant cost is ``remove_dependency`` -- which is only
called from the real scheduling loop.

Run with ``python benchmarks/run.py``. Writes two figures to
``benchmarks/figures/``.

A note on what the fits can and cannot establish: over n = 10..300, log n moves
only from about 2.3 to 5.7 while n^2 moves by a factor of 900. A one-parameter
fit therefore cannot separate n^2 from n^2 log n with any confidence. "n^2 fits
best" is a statement about the resolution of this experiment, not evidence that
the log factor is absent. See docs/design-notes.md.
"""

import io
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from scheduler import Task, TaskScheduler  # noqa: E402

FIGURES = Path(__file__).resolve().parent / "figures"
SEED = 20260819


# ---------------------------------------------------------------- generators

def make_best_case(n):
    """Fixed, evenly-spaced start times and no dependencies.

    Each task starts 6 minutes after the last and runs for 5, so exactly one
    task is eligible at any moment and the heap never exceeds size 1. Heap
    comparisons are therefore free, and the cost per iteration is the O(n) list
    scans in ``get_tasks_ready``, ``check_unscheduled_tasks`` and the
    ``future_times`` comprehension. With k = n iterations that is **O(n^2)**.

    This is the floor for the current design: those scans happen regardless of
    what the heap does.
    """
    return [
        Task(i, f"Task {i}", 5, [], 8 * 60 + i * 6, "Academic")
        for i in range(n)
    ]


def make_average_case(n, rng):
    """About 40% of tasks carry a single dependency on a random earlier task.

    Dependency lists have length 0 or 1, so ``remove_dependency`` scans all n
    tasks per call but edits at most one short list: O(n) per call, **O(n^2)**
    over n completions. The heap holds a moderate number of tasks, so heap
    comparison cost sits between the two extremes but stays dominated by the
    quadratic term.

    Args:
        n: Number of tasks.
        rng: A seeded :class:`random.Random` so runs are reproducible.
    """
    tasks = []
    for i in range(n):
        deps = [rng.randint(0, i - 1)] if i > 0 and rng.random() < 0.4 else []
        tasks.append(Task(i, f"Task {i}", 5, deps, None, "Academic"))
    return tasks


def make_worst_case(n):
    """Task *i* depends on every task 0..*i*-1 -- a maximal dependency chain.

    Two costs rise together. Only one task unlocks per iteration, so k = n. And
    when task *i* completes, ``remove_dependency`` scans all n tasks, where task
    *j > i* holds a list of length *j - i*; that is O((n-i)^2) element checks for
    one call, summing to **O(n^3)** across all n calls.

    The heap holds at most one task, so heap cost is negligible here.
    """
    return [
        Task(i, f"Task {i}", 5, list(range(i)), None, "Academic")
        for i in range(n)
    ]


# ---------------------------------------------------------------- benchmarking

def benchmark_case(generator, sizes, trials, rng=None):
    """Time the full scheduler across input sizes, reporting the median.

    The **median** is used rather than the mean. These measurements run on
    shared CPU, where a single descheduled trial inflates a mean badly enough to
    put a visible spike at one input size -- an artefact that reads as
    algorithmic behaviour but is not. The median is insensitive to it.

    Scheduler output is redirected to a buffer so console I/O does not enter the
    timing.

    Args:
        generator: One of the ``make_*_case`` functions.
        sizes: Input sizes to test.
        trials: Independent runs per size.
        rng: Seeded RNG, required for the average case.

    Returns:
        ``(sizes, medians)`` as numpy arrays, medians in seconds.
    """
    medians = []
    for n in sizes:
        durations = []
        for _ in range(trials):
            tasks = generator(n, rng) if rng is not None else generator(n)
            sched = TaskScheduler(tasks)
            sys.stdout = io.StringIO()
            try:
                t0 = time.perf_counter()
                sched.run_task_scheduler(8 * 60)
                durations.append(time.perf_counter() - t0)
            finally:
                sys.stdout = sys.__stdout__
        medians.append(statistics.median(durations))
    return np.array(sizes), np.array(medians)


# ---------------------------------------------------------------- curve fitting

def _fit_and_r2(x, y):
    """Fit ``y ~ a*x`` by one-parameter least squares.

    Minimising ``sum((y - a*x)^2)`` gives ``a = (x.y)/(x.x)``.

    Returns:
        ``(a, y_predicted, r_squared)``.
    """
    a = (x @ y) / (x @ x)
    yhat = a * x
    ss_res = np.sum((y - yhat) ** 2)
    ss_tot = np.sum((y - y.mean()) ** 2)
    return a, yhat, (1 - ss_res / ss_tot if ss_tot > 0 else 0.0)


def evaluate_models(n, y):
    """Score four candidate complexity classes against measured runtimes.

    ``n^2 log n`` is included deliberately. Without it the fitter must choose
    between n^2 and n^3 for the best case, and noise flips it between them; the
    correct theoretical candidate gives it a proper target. Its R^2 will be
    close to n^2's, which is the point -- see the module docstring.

    Returns:
        ``(best_model_name, {name: (y_predicted, r_squared)})``.
    """
    models = {
        "n log n": n * np.log(np.maximum(n, 2)),
        "n^2": n ** 2.0,
        "n^2 log n": n ** 2.0 * np.log(np.maximum(n, 2)),
        "n^3": n ** 3.0,
    }
    scores = {}
    for name, x in models.items():
        _, yhat, r2 = _fit_and_r2(x.astype(float), y.astype(float))
        scores[name] = (yhat, r2)
    return max(scores, key=lambda k: scores[k][1]), scores


def print_summary(label, n, y):
    """Print R^2 for every candidate model alongside the winner."""
    best, scores = evaluate_models(n, y)
    parts = "  ".join(f"{k}={v[1]:.3f}" for k, v in scores.items())
    print(f"{label:14s} -> best: {best:10s} | R^2  {parts}")


# ---------------------------------------------------------------- plotting

def overlay_best(ax, n, y, title):
    """Plot measured runtimes with the best-fitting theoretical curve."""
    best, scores = evaluate_models(n, y)
    yhat, r2 = scores[best]
    ax.plot(n, y, "o-", lw=2, label="measured (median)")
    ax.plot(n, yhat, "--", lw=2, label=f"best fit: {best} (R²={r2:.3f})")
    ax.set_title(title)
    ax.set_xlabel("n (number of tasks)")
    ax.set_ylabel("runtime (s)")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend()


def main():
    """Run all three cases, print the fits, and write both figures."""
    FIGURES.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    # n runs to 290 in steps of 10. Beyond that the worst case's cubic term
    # makes the trial count expensive without changing the conclusion: the fits
    # are already stable by n = 200, and the interesting result here is the
    # constant-factor inversion (below), which is visible across this whole
    # range rather than at any particular n.
    sizes = list(range(10, 300, 10))
    trials = 25

    sizes_b, rt_b = benchmark_case(make_best_case, sizes, trials)
    sizes_m, rt_m = benchmark_case(make_average_case, sizes, trials, rng=rng)
    sizes_w, rt_w = benchmark_case(make_worst_case, sizes, trials)

    print_summary("Best case", sizes_b, rt_b)
    print_summary("Average case", sizes_m, rt_m)
    print_summary("Worst case", sizes_w, rt_w)

    print(
        f"\nAt n={sizes[-1]}: best={rt_b[-1]*1000:.1f}ms  "
        f"average={rt_m[-1]*1000:.1f}ms  worst={rt_w[-1]*1000:.1f}ms"
    )
    print(
        "Note the worst case (O(n^3)) may measure FASTER than the best case "
        "(O(n^2)) here.\nThat is a constant-factor effect, not an error: the "
        "worst case's hot path is\n`id in list` and `list.remove`, which loop in "
        "C at ~ns per element, while the\nbest case's is four interpreter-level "
        "scans per iteration at ~50-100ns each.\nSee docs/design-notes.md."
    )

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for ax, (n, y, t) in zip(axes, [
        (sizes_b, rt_b, "Best case"),
        (sizes_m, rt_m, "Average case"),
        (sizes_w, rt_w, "Worst case"),
    ]):
        ax.plot(n, y, "o-", lw=2)
        ax.set_title(f"{t} runtime (measured)")
        ax.set_xlabel("n (number of tasks)")
        ax.set_ylabel("runtime (seconds)")
        ax.grid(True, linestyle="--", alpha=0.5)
    fig.suptitle("Empirical runtime of TaskScheduler (median of 25 trials)", fontsize=14)
    plt.tight_layout()
    fig.savefig(FIGURES / "empirical_runtime.png", dpi=150)

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    overlay_best(axes[0], sizes_b, rt_b, "Best case — empirical fit")
    overlay_best(axes[1], sizes_m, rt_m, "Average case — empirical fit")
    overlay_best(axes[2], sizes_w, rt_w, "Worst case — empirical fit")
    fig.suptitle("Measured runtime with line of best fit", fontsize=14)
    plt.tight_layout()
    fig.savefig(FIGURES / "runtime_with_fits.png", dpi=150)

    print(f"\nFigures written to {FIGURES}")


if __name__ == "__main__":
    main()
