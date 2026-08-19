"""Tests for priority computation, dependency handling, and schedule stability."""

from scheduler import Task, TaskScheduler


def build(defs):
    """Construct a scheduler from ``(id, desc, dur, deps, start, segment)`` tuples.

    Dependency lists are copied because the scheduler mutates them in place.
    """
    return TaskScheduler([
        Task(i, desc, dur, list(deps), start, seg)
        for i, desc, dur, deps, start, seg in defs
    ])


def execution_order(defs):
    """Run a schedule and return the ids in the order they were executed.

    Uses a fixed 15-minute step when nothing is eligible so the loop cannot
    stall on a fixed-time task.
    """
    sched = build(defs)
    order = []
    clock = 8 * 60

    while sched.check_unscheduled_tasks() or len(sched.priority_queue) > 0:
        sched.get_tasks_ready(clock)
        if len(sched.priority_queue) > 0:
            task = sched.priority_queue.heappop()
            order.append(task.id)
            clock += task.duration
            sched.remove_dependency(task.id)
            task.status = TaskScheduler.COMPLETED
        else:
            clock += 15

    return order


TEMPLATE = [
    (0, "Fixed class", 90, [], 8 * 60, "Academic"),
    (1, "Study",       60, [], None,   "Academic"),
    (2, "Relax",       30, [], None,   "Life Quality"),
]


def test_higher_priority_runs_first():
    """The fixed-time academic task outranks the flexible ones."""
    assert execution_order(TEMPLATE) == [0, 1, 2]


def test_input_order_stability():
    """Shuffling the input produces an identical schedule.

    Guaranteed by the id tie-break in ``Task.__lt__``, which makes the ordering
    total rather than merely partial.
    """
    shuffled = [TEMPLATE[2], TEMPLATE[0], TEMPLATE[1]]

    assert execution_order(TEMPLATE) == execution_order(shuffled)


def test_fixed_start_time_doubles_base_utility():
    """A hard start time doubles the category weight."""
    flexible = Task(0, "Study", 60, [], None, "Academic")
    fixed = Task(1, "Class", 60, [], 9 * 60, "Academic")
    TaskScheduler([flexible, fixed])

    assert fixed.compute_priority() == 2 * flexible.compute_priority()


def test_unlock_bonus_counts_dependents():
    """Each blocked downstream task adds 5 to the blocker's priority."""
    blocker = Task(0, "Blocker", 10, [], None, "Life Quality")
    sched = TaskScheduler([
        blocker,
        Task(1, "Dependent A", 10, [0], None, "Life Quality"),
        Task(2, "Dependent B", 10, [0], None, "Life Quality"),
    ])

    # Base 10 for Life Quality, plus 5 per dependent.
    assert blocker.compute_priority() == 10 + 2 * 5
    assert sched.tasks[1].compute_priority() == 10


def test_dependency_blocks_until_prerequisite_completes():
    """A dependent task is not eligible before its prerequisite finishes."""
    sched = build([
        (0, "First",  10, [],  None, "Academic"),
        (1, "Second", 10, [0], None, "Academic"),
    ])

    sched.get_tasks_ready(8 * 60)
    assert len(sched.priority_queue) == 1

    first = sched.priority_queue.heappop()
    sched.remove_dependency(first.id)
    first.status = TaskScheduler.COMPLETED

    sched.get_tasks_ready(8 * 60 + 10)
    assert len(sched.priority_queue) == 1
    assert sched.priority_queue.heappop().id == 1


def test_fixed_task_not_eligible_before_its_start_time():
    """The state the scheduler uses to tell 'wait' from 'deadlocked'.

    A task with no dependencies, not in the heap, and not started is exactly a
    task whose fixed start time is still in the future.
    """
    sched = build([(0, "Later class", 60, [], 16 * 60, "Academic")])

    sched.get_tasks_ready(8 * 60)
    assert len(sched.priority_queue) == 0
    assert sched.tasks[0].status == TaskScheduler.NOT_STARTED

    sched.get_tasks_ready(16 * 60)
    assert len(sched.priority_queue) == 1


def test_cyclic_dependencies_halt_rather_than_hang(capsys):
    """A dependency cycle is reported as blocked instead of looping forever."""
    sched = build([
        (0, "A", 10, [1], None, "Academic"),
        (1, "B", 10, [0], None, "Academic"),
    ])

    sched.run_task_scheduler(8 * 60)

    assert "dependency-blocked" in capsys.readouterr().out
    assert all(t.status == TaskScheduler.NOT_STARTED for t in sched.tasks)


def test_schedule_completes_every_task_in_the_example():
    """The example task set schedules all twelve tasks with none missed."""
    from scheduler.demo import build_example_tasks

    sched = TaskScheduler(build_example_tasks())
    sched.run_task_scheduler(8 * 60)

    assert all(t.status == TaskScheduler.COMPLETED for t in sched.tasks)
