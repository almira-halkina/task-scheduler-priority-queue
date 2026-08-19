# task-scheduler-priority-queue

A single-day task scheduler built on a hand-rolled binary max-heap. Given a set of tasks with
durations, prerequisite dependencies, and optional fixed start times, it produces an executable
schedule and reports total elapsed time, idle time, and any task it could not place.

The heap is implemented from scratch rather than using `heapq`, because the point of the project
was to understand what a priority queue costs and where those costs show up in a scheduler that
sits on top of it.

## What it does

- **Priority model.** Every task scores a utility from three components: a base weight by category
  (necessity / academic / professional / life-quality), a multiplier for tasks with a hard start
  time, and a bonus proportional to how many other tasks it unblocks.
- **Dependency resolution.** A task becomes eligible only once every prerequisite has completed.
- **Fixed-time tasks.** Tasks with a hard start time are held until the clock reaches them; when
  nothing is eligible, the scheduler fast-forwards to the next fixed start and books the gap as
  idle time.
- **Infeasibility reporting.** If tasks remain that are neither eligible nor waiting on a future
  fixed time, the scheduler halts and reports them as dependency-blocked rather than looping.

## Results

| Input shape | Measured growth | Why |
|---|---|---|
| Fixed start times, no dependencies | ~n² | heap stays at size 1; cost is the repeated full-list scans |
| ~40% of tasks with one dependency | ~n² | short dependency lists, moderate heap occupancy |
| Task *i* depends on all of 0..*i*-1 | ~n³ | one task unlocks per iteration and dependency cleanup is itself quadratic |

The quadratic floor is structural: `remove_dependency` and `check_unscheduled_tasks` each scan the
full task list on every iteration, regardless of heap behaviour. Replacing the list scans with an
explicit DAG plus per-task unresolved-prerequisite counters would drop this to O(n log n); that
change is described in [docs/design-notes.md](docs/design-notes.md) and is not implemented here.

## Layout

```
src/scheduler/     heap, task model, scheduler
tests/             heap invariants, priority ordering, input-order stability
benchmarks/        runtime measurement and model fitting
docs/              design notes and known limitations
```

## Running it

```bash
pip install -r requirements.txt
python -m scheduler.demo          # schedule the example task set
pytest                            # test suite
python benchmarks/run.py          # regenerate the scaling figures
```

## Known limitations

Documented honestly in [docs/design-notes.md](docs/design-notes.md) — the notable ones are that
preference ordering beyond hard dependencies is not expressible (the scheduler has no way to know
"shower *immediately* after the gym"), fixed-time tasks are gated by clock time rather than
competing on priority, and everything is assumed to fit inside a single day.

## License

MIT
