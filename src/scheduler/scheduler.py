"""Greedy scheduler over the currently-eligible task set.

The scheduler repeatedly asks "of everything I could legally start right now,
what is worth the most?" and runs that. It does **not** produce a globally
priority-ordered schedule, and cannot: a high-priority task may depend on a
low-priority one, and a fixed-time task cannot be pulled earlier than its start
time no matter what it scores. Priority resolves contention within the feasible
set; it does not override feasibility. See docs/design-notes.md.
"""

from .heap import MaxHeapq


class TaskScheduler:
    """Schedules a set of tasks across a single day.

    Each iteration of the main loop promotes every newly-eligible task into the
    priority queue, pops the highest-scoring one, advances the clock by its
    duration, and releases it as a prerequisite. When nothing is eligible the
    scheduler either fast-forwards to the next fixed start time or halts.

    Attributes:
        tasks: The task list. Mutated in place as the schedule runs.
        priority_queue: The :class:`~scheduler.heap.MaxHeapq` holding eligible tasks.
    """

    NOT_STARTED = "N"
    IN_PRIORITY_QUEUE = "I"
    COMPLETED = "C"

    def __init__(self, tasks):
        """Initialise the scheduler and wire up the dependency back-references.

        Args:
            tasks: List of :class:`~scheduler.task.Task`. Taken by reference and
                mutated, so pass fresh instances per run.
        """
        self.tasks = tasks
        self.priority_queue = MaxHeapq()
        # Each task needs to see the whole list to count its dependents.
        for task in self.tasks:
            task.set_all_tasks_reference(self.tasks)

    def print_self(self):
        """Print the scheduler's input: every task, its duration, and whether it is blocked."""
        print("Tasks added to the simple scheduler:")
        print("--------------------------------------")
        for t in self.tasks:
            print(f"  '{t.description}', duration = {t.duration} mins.")
            if len(t.dependencies) > 0:
                print("\t  This task depends on others!")

    def remove_dependency(self, id):
        """Release ``id`` as a prerequisite everywhere it appears.

        Called once per completed task. Scans every task and, for each, performs
        a linear membership test against its dependency list -- so this is
        O(n * d) where d is the longest dependency list, degrading to O(n^2) per
        call when dependency chains are long. Summed over n completions that is
        the O(n^3) worst case the benchmarks measure.

        Destructive: the dependency lists of the caller's Task objects shrink.

        Args:
            id: Id of the task that has just completed.
        """
        for t in self.tasks:
            if t.id != id and id in t.dependencies:
                t.dependencies.remove(id)

    def get_tasks_ready(self, current_time):
        """Promote every newly-eligible task into the priority queue.

        A task is eligible when its dependency list is empty and, if it has a
        hard start time, the clock has reached it. Tasks failing the second test
        are left at ``NOT_STARTED`` and retried on later iterations -- this is
        the only state in which a task has no dependencies, is not in the heap,
        and has not started, and it is what lets
        :meth:`run_task_scheduler` distinguish "wait" from "deadlocked".

        Scans the full task list, so O(n) per call plus O(log n) per push.

        Args:
            current_time: Current clock position in minutes past midnight.
        """
        for task in self.tasks:
            if task.status == self.NOT_STARTED and not task.dependencies:

                # Hard start time not yet reached: leave it for a later pass.
                if task.start_time is not None and current_time < task.start_time:
                    continue

                task.status = self.IN_PRIORITY_QUEUE
                self.priority_queue.heappush(task)

    def check_unscheduled_tasks(self):
        """Return True if any task is still at ``NOT_STARTED``.

        Short-circuits on the first match, but is O(n) whenever the answer is
        False -- which is every iteration near the end of a run.
        """
        for task in self.tasks:
            if task.status == self.NOT_STARTED:
                return True
        return False

    def format_time(self, time):
        """Format minutes-past-midnight as ``HhMM``.

        Args:
            time: Minutes past midnight.

        Returns:
            A string such as ``'14h05'``. Hours are not wrapped at 24, so a
            schedule running past midnight reads ``'25h30'`` -- deliberate, so
            that overrunning the day horizon is visible rather than silently
            wrapping.
        """
        return f"{time//60}h{time%60:02d}"

    def run_task_scheduler(self, starting_time):
        """Run the full schedule and print it, starting at ``starting_time``.

        Loops until every task is either completed or provably unschedulable.
        On each pass:

        1. Promote newly-eligible tasks into the queue.
        2. If the queue is non-empty, pop the highest-priority task, advance the
           clock by its duration, and release its dependents.
        3. If the queue is empty but fixed-time tasks remain in the future,
           fast-forward the clock to the earliest one and book the gap as idle.
        4. If the queue is empty and no fixed-time tasks remain, halt -- the
           remaining tasks are dependency-blocked.

        Prints elapsed time, count of unscheduled tasks, and total idle time on
        completion. The missed-task count is a floor, not a diagnosis: fixed
        tasks whose prerequisites finish too late, overlapping fixed windows,
        and horizon overruns are all undetected. See docs/design-notes.md.

        Args:
            starting_time: Clock start in minutes past midnight.
        """
        current_time = starting_time
        total_waiting_time = 0
        print("Running a simple scheduler:\n")

        while self.check_unscheduled_tasks() or len(self.priority_queue) > 0:
            self.get_tasks_ready(current_time)

            if len(self.priority_queue) > 0:
                task = self.priority_queue.heappop()

                print(f"  t={self.format_time(current_time)}")
                print(f"\tstarted '{task.description}' for {task.duration} mins...")
                current_time += task.duration
                print(f"\t  t={self.format_time(current_time)}, task completed!")

                self.remove_dependency(task.id)
                task.status = self.COMPLETED
            else:
                # Nothing eligible. Is anything going to become eligible later?
                future_times = [
                    t.start_time for t in self.tasks
                    if t.start_time is not None and t.status == self.NOT_STARTED
                ]

                if future_times:
                    next_fixed_task_time = min(future_times)
                    if next_fixed_task_time > current_time:
                        waiting_duration = next_fixed_task_time - current_time
                        total_waiting_time += waiting_duration
                        print(
                            f"  t={self.format_time(current_time)} Waiting for "
                            f"{self.format_time(waiting_duration)} until "
                            f"{self.format_time(next_fixed_task_time)}..."
                        )
                        current_time = next_fixed_task_time
                    # If the fixed time has already passed, the task is blocked
                    # on dependencies rather than on the clock. It stays at
                    # NOT_STARTED and is counted as missed at the end.
                else:
                    # Queue empty and no future fixed times: nothing can ever
                    # become eligible. Halt rather than spin.
                    if self.check_unscheduled_tasks():
                        print(
                            f"  t={self.format_time(current_time)} No ready tasks and no "
                            f"upcoming fixed-time tasks. Remaining tasks are dependency-blocked."
                        )
                    break

        total_time = current_time - starting_time
        print(f"\n  Completed all planned tasks in {total_time//60}h{total_time%60:02d}min!")

        missed_tasks_count = sum(1 for t in self.tasks if t.status == self.NOT_STARTED)
        print(f"  Missed/Skipped tasks: {missed_tasks_count}")
        print(f"  Total waiting time: {self.format_time(total_waiting_time)}")
