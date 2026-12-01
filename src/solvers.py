import time

from src.constraints import DIFFERENT_DAY, build_conflicts, option_group_ok, overlaps
from src.instances import domain
from src.model import SolverResult

METHODS = ("basic", "mrv", "mrv_fc")
IMPLEMENTED_METHODS = ("basic",)


class _LimitReached(Exception):
    pass


def solve(
    instance, method, max_nodes=1_000_000, max_seconds=10.0, value_order_seed=None
) -> SolverResult:
    if method not in METHODS:
        raise ValueError(f"unknown method '{method}', expected one of {METHODS}")
    if method not in IMPLEMENTED_METHODS:
        raise ValueError(f"method '{method}' is not implemented yet")
    if value_order_seed is not None:
        raise ValueError("value_order_seed is not implemented yet")

    started_ns = time.perf_counter_ns()
    search = _Search(instance, max_nodes, max_seconds, started_ns)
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
    def __init__(self, instance, max_nodes, max_seconds, started_ns):
        self.instance = instance
        self.max_nodes = max_nodes
        self.deadline_ns = started_ns + int(max_seconds * 1_000_000_000)
        self.conflicts = build_conflicts(instance)
        self.blocks = sorted(
            self.conflicts, key=lambda b: (b.course, b.section, b.index)
        )
        self.domains = {block: domain(instance, block) for block in self.blocks}
        self.option_streams = _option_streams_by_section(instance)
        self.assignment = {}
        self.nodes = 0
        self.backtracks = 0

    def run(self) -> bool:
        return self._extend(0)

    def _extend(self, depth) -> bool:
        if depth == len(self.blocks):
            return True
        block = self.blocks[depth]
        for placement in self.domains[block]:
            if not self._consistent(block, placement):
                continue
            self.assignment[block] = placement
            if not self._option_groups_ok(block):
                del self.assignment[block]
                continue
            self._count_node()
            if self._extend(depth + 1):
                return True
            del self.assignment[block]
            self.backtracks += 1
        return False

    def _count_node(self):
        if self.nodes >= self.max_nodes or time.perf_counter_ns() >= self.deadline_ns:
            raise _LimitReached
        self.nodes += 1

    def _consistent(self, block, placement) -> bool:
        for neighbour, kind in self.conflicts[block].items():
            other = self.assignment.get(neighbour)
            if other is None:
                continue
            if kind == DIFFERENT_DAY:
                if other.day == placement.day:
                    return False
            elif overlaps(placement, block.length, other, neighbour.length):
                return False
        return True

    def _option_groups_ok(self, block) -> bool:
        return all(
            option_group_ok(self.instance, self.assignment, stream) is not False
            for stream in self.option_streams.get((block.course, block.section), ())
        )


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
