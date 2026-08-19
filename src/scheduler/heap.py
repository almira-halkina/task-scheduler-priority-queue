"""Binary max-heap backed by a flat Python list.

Implemented from scratch rather than using :mod:`heapq` so that the cost of each
priority-queue operation is visible and attributable in the scaling benchmarks.
``heapq`` is a min-heap written in C; using it would both invert the comparison
direction and hide the comparison count behind a C loop, which is exactly the
measurement this project is trying to make.

The heap stores its elements in a list using the standard implicit-tree layout:
the element at index ``i`` has children at ``2i + 1`` and ``2i + 2`` and a parent
at ``(i - 1) // 2``. No node objects or pointers are allocated.

Elements are ordered by Python's ``>`` operator, so any type implementing
``__lt__`` can be stored. :class:`~scheduler.task.Task` defines ``__lt__`` in
terms of computed priority.
"""


class MaxHeapq:
    """A max-heap: ``heappop`` always returns the largest element.

    The heap invariant is that every node compares greater than or equal to both
    of its children, which puts the maximum at index 0 and makes peeking O(1).

    Attributes:
        heap: The backing list. Exposed rather than private because the test
            suite asserts on the invariant directly.
    """

    def __init__(self):
        """Create an empty heap."""
        self.heap = []

    def left(self, i):
        """Return the index of the left child of the node at index ``i``.

        The index is not bounds-checked; callers compare it against
        ``len(self.heap)`` before use.
        """
        return 2 * i + 1

    def right(self, i):
        """Return the index of the right child of the node at index ``i``.

        The index is not bounds-checked; callers compare it against
        ``len(self.heap)`` before use.
        """
        return 2 * i + 2

    def parent(self, i):
        """Return the index of the parent of the node at index ``i``.

        Floor division means ``parent(0)`` returns ``-1``; callers guard with
        ``i > 0`` rather than relying on this.
        """
        return (i - 1) // 2

    def _heapify_up_helper(self, index):
        """Restore the heap invariant by sifting ``index`` toward the root.

        Used after an append, where the only possible violation is between the
        new element and its ancestors. Swaps upward while the element compares
        greater than its parent, so at most ``log n`` swaps occur.

        Args:
            index: Position of the element that may violate the invariant.
        """
        parent_index = self.parent(index)
        while index > 0 and self.heap[index] > self.heap[parent_index]:
            self.heap[index], self.heap[parent_index] = (
                self.heap[parent_index],
                self.heap[index],
            )
            index = parent_index
            parent_index = self.parent(index)

    def heapify(self, index):
        """Restore the heap invariant by sifting ``index`` toward the leaves.

        Used after a pop moves the last element to the root. At each step the
        node is compared against both children and swapped with the larger one
        if either exceeds it; the loop stops as soon as no swap is needed, so
        this costs at most ``log n`` comparisons.

        Args:
            index: Position of the element that may violate the invariant.
        """
        n = len(self.heap)
        while True:
            left_child_index = self.left(index)
            right_child_index = self.right(index)
            largest = index

            if left_child_index < n and self.heap[left_child_index] > self.heap[largest]:
                largest = left_child_index
            if right_child_index < n and self.heap[right_child_index] > self.heap[largest]:
                largest = right_child_index

            if largest != index:
                self.heap[index], self.heap[largest] = (
                    self.heap[largest],
                    self.heap[index],
                )
                index = largest
            else:
                break

    def heappush(self, key):
        """Insert ``key`` into the heap in O(log n).

        Appends at the end (amortised O(1)) then sifts up to restore the
        invariant.

        Args:
            key: Any object supporting ``<`` against the other elements.
        """
        self.heap.append(key)
        self._heapify_up_helper(len(self.heap) - 1)

    def heappop(self):
        """Remove and return the largest element in O(log n).

        The root is saved, the last element is moved into its place, and the new
        root is sifted down. Returns ``None`` on an empty heap rather than
        raising, because the scheduler's main loop tests the queue by length and
        treats emptiness as a normal control-flow branch, not an error.

        Returns:
            The maximum element, or ``None`` if the heap is empty.
        """
        if not self.heap:
            return None
        if len(self.heap) == 1:
            return self.heap.pop()

        root = self.heap[0]
        self.heap[0] = self.heap.pop()
        self.heapify(0)
        return root

    def __len__(self):
        """Return the number of elements currently in the heap."""
        return len(self.heap)
