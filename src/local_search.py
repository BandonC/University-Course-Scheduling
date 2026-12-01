from dataclasses import dataclass

from src.constraints import DIFFERENT_DAY, build_conflicts, option_group_ok, overlaps
from src.instances import domain
from src.penalty import MoveScorer, PenaltyBreakdown, score
from src.solvers import solve


@dataclass(frozen=True)
class RestartRecord:
    restart: int
    skipped: bool  # Solver C did not return SOLVED for this restart
    start_total: int | None
    final_total: int | None


@dataclass
class HillClimbResult:
    assignment: dict | None  # None when every restart was skipped
    breakdown: PenaltyBreakdown | None
    restarts: tuple[RestartRecord, ...]

    @property
    def penalty_initial(self):
        return self.restarts[0].start_total if self.restarts else None

    @property
    def penalty_final(self):
        return self.breakdown.total if self.breakdown is not None else None


def hill_climb(instance, restarts=10, seed=0) -> HillClimbResult:
    climber = _Climber(instance)
    best_assignment, best_breakdown = None, None
    records = []
    for restart in range(restarts):
        value_order_seed = None if restart == 0 else seed * 1000 + restart
        solver_result = solve(instance, "mrv_fc", value_order_seed=value_order_seed)
        if solver_result.status != "SOLVED":
            records.append(RestartRecord(restart, True, None, None))
            continue
        start_total = score(instance, solver_result.assignment).total
        assignment = climber.descend(solver_result.assignment)
        breakdown = score(instance, assignment)
        records.append(RestartRecord(restart, False, start_total, breakdown.total))
        # Strictly lower, so ties keep the lower restart number.
        if best_breakdown is None or breakdown.total < best_breakdown.total:
            best_assignment, best_breakdown = assignment, breakdown
    return HillClimbResult(best_assignment, best_breakdown, tuple(records))


class _Climber:
    def __init__(self, instance):
        self.instance = instance
        self.conflicts = build_conflicts(instance)
        # Tie order (section 8.7): (course, section, block index, value order).
        self.blocks = sorted(
            self.conflicts, key=lambda b: (b.course, b.section, b.index)
        )
        self.domains = {block: domain(instance, block) for block in self.blocks}
        self.move_scorer = MoveScorer(instance)
        self.option_streams = {}
        for stream in instance.streams:
            if stream.option_sections:
                for section_key in stream.core_sections + stream.option_sections:
                    self.option_streams.setdefault(section_key, []).append(stream)

    def descend(self, start_assignment):
        assignment = dict(start_assignment)
        current_total = score(self.instance, assignment).total
        while True:
            best_move, best_total = None, current_total
            for block in self.blocks:
                original = assignment[block]
                for placement in self.domains[block]:
                    if placement == original or not self._legal(
                        assignment, block, placement
                    ):
                        continue
                    total = current_total + self.move_scorer.delta(
                        assignment, block, placement
                    )
                    # Strict improvement keeps the first move in tie order.
                    if total < best_total:
                        best_move, best_total = (block, placement), total
            if best_move is None:
                return assignment
            block, placement = best_move
            assignment[block] = placement
            current_total = best_total

    def _legal(self, assignment, block, placement) -> bool:
        for neighbour, kind in self.conflicts[block].items():
            other = assignment[neighbour]
            if kind == DIFFERENT_DAY:
                if other.day == placement.day:
                    return False
            elif overlaps(placement, block.length, other, neighbour.length):
                return False
        streams = self.option_streams.get((block.course, block.section), ())
        if not streams:
            return True
        original = assignment[block]
        assignment[block] = placement
        try:
            return all(
                option_group_ok(self.instance, assignment, stream) for stream in streams
            )
        finally:
            assignment[block] = original
