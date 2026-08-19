"""Tests for the max-heap invariant and its boundary behaviour.

Elements are ``(priority, label)`` tuples, which compare lexicographically and
so behave like Task objects do under ``compute_priority`` with an id tie-break.
"""

import pytest

from scheduler import MaxHeapq


def assert_heap_invariant(heap):
    """Assert every node compares >= both of its children.

    Args:
        heap: The backing list of a :class:`MaxHeapq`.
    """
    for i in range(len(heap)):
        left, right = 2 * i + 1, 2 * i + 2
        if left < len(heap):
            assert heap[i] >= heap[left], f"invariant broken at {i} vs left child {left}"
        if right < len(heap):
            assert heap[i] >= heap[right], f"invariant broken at {i} vs right child {right}"


def test_max_sits_at_root():
    """The largest pushed element ends up at index 0."""
    pq = MaxHeapq()
    for item in [(10, "a"), (50, "b"), (30, "c"), (80, "d")]:
        pq.heappush(item)

    assert pq.heap[0][0] == 80


def test_pops_in_descending_order():
    """Draining the heap yields elements largest-first."""
    pq = MaxHeapq()
    values = [10, 50, 30, 80, 25, 65]
    for v in values:
        pq.heappush((v, "x"))

    drained = [pq.heappop()[0] for _ in range(len(values))]

    assert drained == sorted(values, reverse=True)


def test_heapify_restores_a_deliberately_broken_heap():
    """``heapify`` repairs the invariant after the root is swapped downward."""
    pq = MaxHeapq()
    for v in [100, 200, 50, 300, 150]:
        pq.heappush((v, "x"))

    # Deliberately violate the invariant by demoting the root.
    pq.heap[0], pq.heap[1] = pq.heap[1], pq.heap[0]
    pq.heapify(0)

    assert pq.heap[0][0] == max(item[0] for item in pq.heap)
    assert_heap_invariant(pq.heap)


def test_pop_on_empty_heap_returns_none():
    """Popping an empty heap returns None rather than raising.

    The scheduler's main loop treats an empty queue as a normal control-flow
    branch, so this must not be an error path.
    """
    assert MaxHeapq().heappop() is None


def test_invariant_holds_after_every_insertion():
    """The invariant is maintained incrementally, not just at the end."""
    pq = MaxHeapq()
    for v in [45, 12, 88, 34, 99, 72, 5]:
        pq.heappush((v, "x"))
        assert_heap_invariant(pq.heap)


def test_single_element_heap():
    """A one-element heap pops that element and reports empty."""
    pq = MaxHeapq()
    pq.heappush((7, "only"))

    assert len(pq) == 1
    assert pq.heappop() == (7, "only")
    assert len(pq) == 0


@pytest.mark.parametrize("values", [
    [1, 1, 1, 1],
    [5, 4, 3, 2, 1],
    [1, 2, 3, 4, 5],
])
def test_invariant_across_adversarial_orderings(values):
    """Duplicates and pre-sorted input do not break the invariant."""
    pq = MaxHeapq()
    for v in values:
        pq.heappush((v, "x"))

    assert_heap_invariant(pq.heap)
    assert [pq.heappop()[0] for _ in range(len(values))] == sorted(values, reverse=True)
