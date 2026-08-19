"""The unit of work scheduled by :class:`~scheduler.scheduler.TaskScheduler`.

A task carries a duration, a list of prerequisite task ids, an optional hard
start time, and a category used to score its utility. Priority is computed on
demand rather than stored, because the unlock bonus depends on how many other
tasks still list this one as a prerequisite -- a quantity that changes as the
schedule runs.
"""

# Ordinal encoding of a preference ranking, not a measured quantity. The spacing
# of 10 is arbitrary; what the model commits to is the ordering, plus the claim
# that one category step is worth roughly two unblocked dependents. See
# docs/design-notes.md for the sensitivity analysis.
SEGMENT_WEIGHTS = {
    "Necessity": 40,
    "Academic": 30,
    "Professional": 20,
    "Life Quality": 10,
}

# Conventional loss-aversion ratio from prospect theory: missing a task with a
# hard start time forfeits it entirely, whereas a flexible task merely slips.
FIXED_TIME_MULTIPLIER = 2.0

# Utility credited per downstream task unblocked, so bottleneck tasks surface
# earlier than their category alone would place them.
UNLOCK_BONUS_PER_DEPENDENT = 5


class Task:
    """A single unit of work with dependencies, timing and a utility score.

    Attributes:
        id: Stable integer identifier, also used as the tie-break key.
        description: Human-readable label used in the schedule printout.
        duration: Wall-clock length in minutes.
        dependencies: Ids of tasks that must complete first. **Mutated
            destructively** by ``TaskScheduler.remove_dependency`` as the
            schedule runs, so a Task instance is single-use -- benchmarks build
            fresh instances per trial for this reason.
        start_time: Hard start as minutes past midnight, or ``None`` if the task
            is flexible. A task with a start time cannot be scheduled before it.
        priority_segment: Key into :data:`SEGMENT_WEIGHTS`. An unrecognised
            value scores a base utility of 0 rather than raising.
        status: One of the ``TaskScheduler`` status constants -- ``'N'`` not
            started, ``'I'`` in the priority queue, ``'C'`` completed.
    """

    def __init__(self, id, description, duration, dependencies,
                 start_time=None, priority_segment=None, status="N"):
        """Initialise a task.

        Args:
            id: Stable integer identifier.
            description: Human-readable label.
            duration: Length in minutes.
            dependencies: List of prerequisite task ids.
            start_time: Hard start in minutes past midnight, or ``None``.
            priority_segment: Category name keying into :data:`SEGMENT_WEIGHTS`.
            status: Initial status, ``'N'`` unless being reconstructed.
        """
        self.id = id
        self.description = description
        self.duration = duration
        self.dependencies = dependencies
        self.start_time = start_time
        self.priority_segment = priority_segment
        self.status = status
        # Back-reference to the full task list, injected by TaskScheduler so
        # that _count_dependents can see the whole graph. None until then.
        self._all_tasks = None

    def set_all_tasks_reference(self, all_tasks_list):
        """Give this task visibility of the full task list.

        Called by :class:`~scheduler.scheduler.TaskScheduler` at construction.
        Without it, :meth:`_count_dependents` returns 0 and the unlock bonus
        silently drops out of the priority calculation.

        Args:
            all_tasks_list: The scheduler's list of every task.
        """
        self._all_tasks = all_tasks_list

    def _count_dependents(self):
        """Count how many tasks still list this one as a prerequisite.

        Scans the full task list, so this is O(n). Because it is called from
        :meth:`compute_priority`, which is called from :meth:`__lt__`, every
        heap comparison costs O(n) -- this is the dominant constant factor in
        the best-case benchmark and is analysed in docs/design-notes.md. The
        count shrinks as the schedule runs, since ``remove_dependency`` deletes
        satisfied prerequisites in place.

        Returns:
            The number of tasks currently blocked on this one.
        """
        count = 0
        if self._all_tasks:
            for task in self._all_tasks:
                if self.id in task.dependencies:
                    count += 1
        return count

    def compute_priority(self):
        """Return this task's current utility score.

        Three additive components::

            priority = base_weight[category]
                       * (2 if fixed start time else 1)
                       + 5 * (tasks still blocked on this one)

        Recomputed on every call rather than cached, because the unlock bonus is
        a function of mutable scheduler state. The weights and the multiplier
        are modelling choices, not derived quantities; docs/design-notes.md
        records how sensitive the output schedule is to each.

        Returns:
            The utility score as a float.
        """
        base_utility = SEGMENT_WEIGHTS.get(self.priority_segment, 0)

        if self.start_time is not None:
            base_utility *= FIXED_TIME_MULTIPLIER

        unlock_bonus = self._count_dependents() * UNLOCK_BONUS_PER_DEPENDENT
        return base_utility + unlock_bonus

    def __lt__(self, other):
        """Order tasks by ascending priority, breaking ties by id.

        ``MaxHeapq`` orders with ``>``, so defining ``<`` by ascending priority
        makes the highest-priority task surface at the root. Ties fall back to
        task id, which guarantees a total order and therefore makes the output
        schedule independent of the order tasks were supplied in -- the property
        asserted by ``tests/test_scheduler.py::test_input_order_stability``.

        Note that this calls :meth:`compute_priority` up to four times per
        comparison, each of which is O(n). Caching would change the measured
        constants that the benchmarks report, so it is deliberately not done.
        """
        if self.compute_priority() != other.compute_priority():
            return self.compute_priority() < other.compute_priority()
        return self.id < other.id

    def __repr__(self):
        """Return an unambiguous representation for debugging and test output."""
        return f"Task({self.id}, {self.description!r}, {self.duration}min, status={self.status!r})"
