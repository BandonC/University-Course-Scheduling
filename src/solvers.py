import random
import time

from src.constraints import DIFFERENT_DAY, build_conflicts, option_group_ok, overlaps
from src.instances import domain
from src.model import SolverResult

METHODS = ("basic", "mrv", "mrv_fc")


class _LimitReached(Exception):
    pass


def solve(
    instance, method, max_nodes=1_000_000, max_seconds=10.0, value_order_seed=None
) -> SolverResult:
    if method not in METHODS:
        raise ValueError(f"unknown method '{method}', expected one of {METHODS}")

    started_ns = time.perf_counter_ns()
    search = _Search(
        instance, method, max_nodes, max_seconds, started_ns, value_order_seed
    )
    try:
        status = "SOLVED" if search.run() else "INFEASIBLE"
    except _LimitReached:
        status = "LIMIT"
    runtime_ms = (time.perf_counter_ns() - started_ns) / 1_000_000
    return SolverResult(
        status=status,
        assignment=dict(search.assignment) if status == "SOLVED" else None,
        nodes=search.nodes,
        backtracks=search.backtracks,
        runtime_ms=runtime_ms,
    )


class _Search:
    def __init__(
        self,
        instance,
        method,
        max_nodes,
        max_seconds,
        started_ns,
        value_order_seed=None,
    ):
        self.instance = instance
        self.method = method
        self.max_nodes = max_nodes
        self.deadline_ns = started_ns + int(max_seconds * 1_000_000_000)
        self.conflicts = build_conflicts(instance)
        self.blocks = sorted(
            self.conflicts, key=lambda b: (b.course, b.section, b.index)
        )
        self.domains = {block: domain(instance, block) for block in self.blocks}
        if value_order_seed is not None:
            # One generator shuffles every block's values in the fixed
            # (course, section, block index) order, so a seed always gives the
            # same order for every solver (hill climbing restarts, 8.7).
            rng = random.Random(value_order_seed)
            for block in self.blocks:
                values = list(self.domains[block])
                rng.shuffle(values)
                self.domains[block] = tuple(values)
        self.option_streams = _option_streams_by_section(instance)
        priority_by_course = {
            course.code: course.priority for course in instance.courses
        }
        # Tie rule (section 8.4) as an ascending key: higher priority, longer
        # block, more neighbours, then (course, section, block index).
        self.tie_key = {
            block: (
                -priority_by_course[block.course],
                -block.length,
                -len(self.conflicts[block]),
                (block.course, block.section, block.index),
            )
            for block in self.blocks
        }
        # Solver C's current domains; values are kept in self.domains order by
        # filtering, so restoring a set restores the order too.
        self.current = {block: set(self.domains[block]) for block in self.blocks}
        self.assignment = {}
        self.nodes = 0
        self.backtracks = 0

    def run(self) -> bool:
        return self._extend()

    def _extend(self) -> bool:
        if len(self.assignment) == len(self.blocks):
            return True
        block = self._select_block()
        forward_checking = self.method == "mrv_fc"
        for placement in self._values(block):
            # Forward checking already removed every clashing value.
            if not forward_checking and not self._consistent(block, placement):
                continue
            # Every pairwise-consistent value that is assigned is a node, even
            # when H4 or forward checking rejects it at once; that undo is a
            # backtrack (section 8.6), so pruning work shows in the counts.
            self._count_node()
            self.assignment[block] = placement
            if not self._option_groups_ok(block):
                del self.assignment[block]
                self.backtracks += 1
                continue
            removed = []
            if forward_checking:
                removed = self._prune(block, placement)
                if removed is None:
                    del self.assignment[block]
                    self.backtracks += 1
                    continue
            if self._extend():
                return True
            del self.assignment[block]
            self._restore(removed)
            self.backtracks += 1
        return False

    def _values(self, block):
        if self.method != "mrv_fc":
            return self.domains[block]
        current = self.current[block]
        return [placement for placement in self.domains[block] if placement in current]

    def _prune(self, block, placement):
        # Returns the removed (block, value) pairs, or None on a wipe-out after
        # putting back whatever this call removed.
        removed = []
        for neighbour, kind in self.conflicts[block].items():
            if neighbour in self.assignment:
                continue
            neighbour_values = self.current[neighbour]
            for value in list(neighbour_values):
                if _clashes(kind, placement, block.length, value, neighbour.length):
                    neighbour_values.discard(value)
                    removed.append((neighbour, value))
            if not neighbour_values:
                self._restore(removed)
                return None
        return removed

    def _restore(self, removed):
        for neighbour, value in removed:
            self.current[neighbour].add(value)

    def _select_block(self):
        unassigned = [block for block in self.blocks if block not in self.assignment]
        if self.method == "basic":
            return unassigned[0]
        if self.method == "mrv_fc":
            return min(
                unassigned,
                key=lambda block: (len(self.current[block]), self.tie_key[block]),
            )
        return min(
            unassigned,
            key=lambda block: (self._consistent_count(block), self.tie_key[block]),
        )

    def _consistent_count(self, block) -> int:
        # MRV counts pairwise-consistent values only; H4 is not used (8.4).
        return sum(
            1 for placement in self.domains[block] if self._consistent(block, placement)
        )

    def _count_node(self):
        if self.nodes >= self.max_nodes or time.perf_counter_ns() >= self.deadline_ns:
            raise _LimitReached
        self.nodes += 1

    def _consistent(self, block, placement) -> bool:
        for neighbour, kind in self.conflicts[block].items():
            other = self.assignment.get(neighbour)
            if other is not None and _clashes(
                kind, placement, block.length, other, neighbour.length
            ):
                return False
        return True

    def _option_groups_ok(self, block) -> bool:
        return all(
            option_group_ok(self.instance, self.assignment, stream) is not False
            for stream in self.option_streams.get((block.course, block.section), ())
        )


def _clashes(kind, a, a_len, b, b_len) -> bool:
    if kind == DIFFERENT_DAY:
        return a.day == b.day
    return overlaps(a, a_len, b, b_len)


def _option_streams_by_section(instance) -> dict:
    # Only streams with an option group can fail H4, so only those are rechecked
    # when one of their blocks is placed.
    streams_by_section = {}
    for stream in instance.streams:
        if not stream.option_sections:
            continue
        for section_key in stream.core_sections + stream.option_sections:
            streams_by_section.setdefault(section_key, []).append(stream)
    return streams_by_section
