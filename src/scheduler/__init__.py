"""A single-day task scheduler built on a hand-rolled binary max-heap.

Exposes the three pieces that make up the scheduler:

- :class:`MaxHeapq`      -- binary max-heap used as the priority queue
- :class:`Task`          -- a unit of work with duration, dependencies and utility
- :class:`TaskScheduler` -- greedy scheduler over the currently-eligible task set
"""

from .heap import MaxHeapq
from .task import Task
from .scheduler import TaskScheduler

__all__ = ["MaxHeapq", "Task", "TaskScheduler"]
__version__ = "1.0.0"
