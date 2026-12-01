import argparse
import csv
import logging
import os
import statistics
import subprocess
import time
from dataclasses import replace

from src.instances import (
    BASE_SEED,
    DEV_SEEDS,
    GRID_LEVELS,
    INSTRUCTOR_CUT_LEVELS,
    TERM_CODES,
    build_term,
    congested_variant,
    load_course_data,
    planted_variant,
)
from src.local_search import hill_climb
from src.metrics import flexibility
from src.model import Block, Placement
from src.penalty import score
from src.reference import reference_instance
from src.solvers import solve
from src.validator import validate

FALL = "Fall 2025"
WINTER = "Winter 2026"
THESIS = "CS4490Z"
# Western's real thesis slot, used when Fall Solver C does not solve (H6).
REAL_THESIS_PLACEMENT = Placement("Mon", 8.5)
METHODS = ("basic", "mrv", "mrv_fc")
HILL_CLIMB = "hill_climb"
WESTERN = "western"
REPEATS = 3
RESTARTS = 10
SEEDS = {
    "planted": {"dev": DEV_SEEDS, "test": range(1000, 1200)},
    "congested": {"dev": DEV_SEEDS, "test": range(1000, 1050)},
}
DEFAULT_DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)
COLUMNS = (
    "experiment",
    "instance_id",
    "family",
    "term",
    "seed",
    "split",
    "congestion_level",
    "n_courses",
    "n_blocks",
    "n_instructors",
    "planted_feasible",
    "solver",
    "status",
    "nodes",
    "backtracks",
    "runtime_ms",
    "penalty_initial",
    "penalty_final",
    "s1",
    "s2",
    "s3",
    "s4",
    "flex_y1",
    "flex_y2",
    "validator_violations",
    "git_commit",
)

logger = logging.getLogger(__name__)


def git_commit():
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=os.path.dirname(__file__),
        )
    except (OSError, subprocess.CalledProcessError):
        return ""
    return completed.stdout.strip()


def run_solver(instance, method):
    solver_results = [solve(instance, method) for _ in range(REPEATS)]
    counts = {(result.nodes, result.backtracks) for result in solver_results}
    # A time limit can stop repeats at different nodes, so only runs that never
    # hit a limit must agree (section 11).
    if len(counts) > 1 and all(r.status != "LIMIT" for r in solver_results):
        logger.error(
            "%s %s: node counts differ across repeats: %s",
            instance.instance_id,
            method,
            sorted(counts),
        )
    by_runtime = sorted(solver_results, key=lambda result: result.runtime_ms)
    median = by_runtime[len(by_runtime) // 2]
    return replace(
        median,
        runtime_ms=statistics.median(r.runtime_ms for r in solver_results),
    )


def solver_row(experiment, instance, method, solver_result):
    row = instance_fields(experiment, instance)
    row.update(
        solver=method,
        status=solver_result.status,
        nodes=solver_result.nodes,
        backtracks=solver_result.backtracks,
        runtime_ms=round(solver_result.runtime_ms, 3),
    )
    row.update(timetable_fields(instance, solver_result.assignment))
    return row


def instance_fields(experiment, instance):
    sections = [section for course in instance.courses for section in course.sections]
    instructors = {
        instructor for section in sections for instructor in section.instructors
    }
    row = dict.fromkeys(COLUMNS, "")
    row.update(
        experiment=experiment,
        instance_id=instance.instance_id,
        family=instance.family,
        term=instance.term,
        seed=instance.seed,
        split=instance.split,
        congestion_level=instance.congestion_level,
        n_courses=len(instance.courses),
        n_blocks=sum(len(section.blocks) for section in sections),
        n_instructors=len(instructors),
        planted_feasible=(
            "" if instance.planted_feasible is None else instance.planted_feasible
        ),
    )
    return row


def timetable_fields(instance, assignment, ours=True):
    if assignment is None:
        return {}
    violations = validate(instance, assignment)
    if violations and not ours:
        # Western's real timetable is expected to break H2 in Winter (E6).
        logger.info(
            "%s: %d violations in the real timetable",
            instance.instance_id,
            len(violations),
        )
    elif violations:
        # Every returned timetable must be valid (section 8.8); a non-empty
        # list is a bug and is kept in the results rather than hidden.
        logger.error(
            "%s: %d validator violations, first: %s",
            instance.instance_id,
            len(violations),
            violations[0],
        )
    return {
        "flex_y1": "{}/{}".format(*flexibility(instance, assignment, 1)),
        "flex_y2": "{}/{}".format(*flexibility(instance, assignment, 2)),
        "validator_violations": len(violations),
    }


def hill_climb_row(experiment, instance):
    row = instance_fields(experiment, instance)
    row.update(solver=HILL_CLIMB)
    solver_c_result = solve(instance, "mrv_fc")
    if solver_c_result.status != "SOLVED":
        # Hill climbing never runs without a Solver C timetable (section 8.7).
        row.update(status=solver_c_result.status)
        return row
    climb_start = _now_ms()
    climb = hill_climb(instance, restarts=RESTARTS, seed=instance.seed)
    row.update(
        status="SOLVED",
        runtime_ms=round(_now_ms() - climb_start, 3),
        penalty_initial=climb.penalty_initial,
        penalty_final=climb.penalty_final,
        s1=climb.breakdown.s1,
        s2=climb.breakdown.s2,
        s3=climb.breakdown.s3,
        s4=climb.breakdown.s4,
    )
    row.update(timetable_fields(instance, climb.assignment))
    return row


def _now_ms():
    return time.perf_counter_ns() / 1_000_000


def winter_pin(course_data, fall_solver_c_result):
    # H6 sources, in order: Fall Solver C for the same family, seed and level,
    # then Western's real slot (section 6).
    thesis_blocks = [
        Block(course=THESIS, section=1, index=index, length=length)
        for index, length in enumerate(_thesis_block_lengths(course_data))
    ]
    if fall_solver_c_result.status == "SOLVED":
        return {
            block: fall_solver_c_result.assignment[block] for block in thesis_blocks
        }
    return {block: REAL_THESIS_PLACEMENT for block in thesis_blocks}


def _thesis_block_lengths(course_data):
    for course_entry in course_data["courses"]:
        if course_entry["code"] == THESIS:
            return course_entry["block_lengths"]
    raise ValueError(f"{THESIS} is missing from the course data")


def term_pair(course_data, make_variant):
    # Fall first, then Winter pinned from Fall Solver C (section 10.2).
    fall = make_variant(build_term(course_data, FALL, BASE_SEED))
    if fall is None:
        return None, None, None
    fall_solver_c_result = solve(fall, "mrv_fc")
    pinned = winter_pin(course_data, fall_solver_c_result)
    winter = make_variant(build_term(course_data, WINTER, BASE_SEED, pinned=pinned))
    return fall, winter, fall_solver_c_result


def solver_rows(experiment, instance):
    return [
        solver_row(experiment, instance, method, run_solver(instance, method))
        for method in METHODS
    ]


def base_instances(course_data):
    fall, winter, _ = term_pair(course_data, lambda base: base)
    return fall, winter


def planted_instances(course_data, seeds):
    for seed in seeds:
        fall, winter, _ = term_pair(
            course_data, lambda base, seed=seed: planted_variant(base, seed)
        )
        if fall is None:
            logger.warning("planted seed %s skipped: Fall could not be planted", seed)
            continue
        yield fall
        if winter is None:
            logger.warning("planted seed %s skipped for Winter", seed)
            continue
        yield winter


def run_e1(course_data, seeds):
    for instance in planted_instances(course_data, seeds):
        yield from solver_rows("E1", instance)


def run_e2(course_data, seeds):
    for instance in base_instances(course_data):
        yield from solver_rows("E2", instance)


def run_e3(course_data, seeds, experiment="E3"):
    for instance in base_instances(course_data):
        yield hill_climb_row(experiment, instance)
    for instance in planted_instances(course_data, seeds):
        yield hill_climb_row(experiment, instance)


def run_e4(course_data, seeds):
    # CSVs hold no timetables, so E4 reruns E2 and E3 and keeps the
    # flexibility of each result.
    for instance in base_instances(course_data):
        yield from solver_rows("E4", instance)
    yield from run_e3(course_data, seeds, experiment="E4")


def congestion_levels():
    levels = [(grid_starts, 0, f"grid={grid_starts}") for grid_starts in GRID_LEVELS]
    levels += [(10, cut, f"instr={cut}") for cut in INSTRUCTOR_CUT_LEVELS]
    return levels


def run_e5(course_data, seeds):
    for seed in seeds:
        # grid=10 and instr=0 are the same instance; run it once and report it
        # under both labels (R1.14 note in docs/progress.md).
        rows_by_instance = {}
        for grid_starts, cut, label in congestion_levels():
            key = (grid_starts, cut)
            if (10, 0) == key and key in rows_by_instance:
                for row in rows_by_instance[key]:
                    yield _relabel(row, label)
                continue
            fall, winter, _ = term_pair(
                course_data,
                lambda base: congested_variant(
                    base, seed, grid_starts=grid_starts, instructor_cut=cut
                ),
            )
            rows = []
            for instance in (fall, winter):
                instance = _labelled(instance, label)
                rows += solver_rows("E5", instance)
            rows_by_instance[key] = rows
            yield from rows


def _labelled(instance, label):
    if instance.congestion_level == label:
        return instance
    return replace(
        instance,
        congestion_level=label,
        instance_id=f"congested-{TERM_CODES[instance.term]}-{instance.seed}-{label}",
    )


def _relabel(row, label):
    relabelled = dict(row)
    relabelled["congestion_level"] = label
    relabelled["instance_id"] = row["instance_id"].rsplit("-", 1)[0] + f"-{label}"
    return relabelled


def run_e6(course_data, seeds):
    for term in (FALL, WINTER):
        instance, western_assignment = reference_instance(course_data, term, BASE_SEED)
        western = instance_fields("E6", instance)
        breakdown = score(instance, western_assignment)
        western.update(
            solver=WESTERN,
            penalty_final=breakdown.total,
            s1=breakdown.s1,
            s2=breakdown.s2,
            s3=breakdown.s3,
            s4=breakdown.s4,
        )
        western.update(timetable_fields(instance, western_assignment, ours=False))
        yield western
        yield hill_climb_row("E6", instance)


EXPERIMENTS = {
    "E1": run_e1,
    "E2": run_e2,
    "E3": run_e3,
    "E4": run_e4,
    "E5": run_e5,
    "E6": run_e6,
}


def seeds_for(experiment, split, seed_count):
    family = "congested" if experiment == "E5" else "planted"
    seeds = list(SEEDS[family][split])
    return seeds if seed_count is None else seeds[:seed_count]


def write_results(experiment, rows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{experiment}.csv")
    commit = git_commit()
    with open(path, "w", newline="", encoding="utf-8") as results_file:
        writer = csv.DictWriter(results_file, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            row["git_commit"] = commit
            writer.writerow(row)
            # Long runs write as they go, so a crash keeps finished rows.
            results_file.flush()
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run experiments E1 to E6.")
    parser.add_argument("--experiment", required=True, choices=sorted(EXPERIMENTS))
    parser.add_argument("--split", required=True, choices=("dev", "test"))
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--seeds",
        type=int,
        default=None,
        help="use only the first N seeds of the split (dry runs)",
    )
    parser.add_argument("--data", default=DEFAULT_DATA_PATH)
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    course_data = load_course_data(arguments.data)
    seeds = seeds_for(arguments.experiment, arguments.split, arguments.seeds)
    rows = EXPERIMENTS[arguments.experiment](course_data, seeds)
    path = write_results(arguments.experiment, rows, arguments.out)
    print(path)


if __name__ == "__main__":
    main()
