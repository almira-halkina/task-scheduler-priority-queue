"""Example task set: one weekday, twelve tasks, four hard deadlines.

Run with ``python -m scheduler.demo``. The task set is small enough to verify by
hand and exercises every branch of the scheduler: dependency chains, hard start
times, and idle gaps where nothing is eligible.
"""

from .task import Task
from .scheduler import TaskScheduler

# Times are minutes past midnight. Four tasks have hard start times; the rest
# float and are placed by priority within the constraints those four impose.
EXAMPLE_TASKS = [
    (0,  "Wake up",                          15, [],   8 * 60,       "Necessity"),
    (1,  "Breakfast",                        20, [0],  None,         "Necessity"),
    (2,  "Apply for internships",           120, [1],  None,         "Professional"),
    (3,  "Complete SS144 pre-class work",    90, [1],  None,         "Academic"),
    (4,  "Attend a cappella practice",       90, [1],  14 * 60,      "Life Quality"),
    (5,  "Lunch",                            20, [4],  None,         "Necessity"),
    (6,  "Attend CS110 class",               90, [],   16 * 60 + 30, "Academic"),
    (7,  "Gym",                              90, [3],  None,         "Life Quality"),
    (8,  "Shower",                           15, [6],  None,         "Life Quality"),
    (9,  "Prepare SS144 questions",          15, [3],  None,         "Academic"),
    (10, "Attend SS144 class",               90, [3],  20 * 60 + 30, "Academic"),
    (11, "Work on SS144 assignment",         60, [10], None,         "Academic"),
]


def build_example_tasks():
    """Return a fresh list of the example tasks.

    Built fresh on every call because the scheduler mutates dependency lists and
    task statuses in place, so a task list cannot be reused across runs.

    Returns:
        A list of :class:`~scheduler.task.Task`.
    """
    return [
        Task(id, desc, dur, list(deps), start, segment)
        for id, desc, dur, deps, start, segment in EXAMPLE_TASKS
    ]


def main():
    """Print the example task set's priorities, then run and print the schedule."""
    tasks = build_example_tasks()

    print("Task priorities:")
    print("-------------------")
    scratch = TaskScheduler(build_example_tasks())
    for task in scratch.tasks:
        print(f"  '{task.description}': {task.compute_priority()}")
    print()

    scheduler = TaskScheduler(tasks)
    scheduler.print_self()
    print()
    scheduler.run_task_scheduler(8 * 60)


if __name__ == "__main__":
    main()
