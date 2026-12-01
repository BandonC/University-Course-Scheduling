import contextlib
import csv
import functools
import io
import os
import tempfile
import unittest
from unittest import mock

from src import experiments
from src.instances import build_term, load_course_data
from src.model import Block, Placement, SolverResult
from src.solvers import solve

DATA_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "western_courses.json"
)
SPEC_HEADER = (
    "experiment,instance_id,family,term,seed,split,congestion_level,n_courses,"
    "n_blocks,n_instructors,planted_feasible,solver,status,nodes,backtracks,"
    "runtime_ms,penalty_initial,penalty_final,s1,s2,s3,s4,flex_y1,flex_y2,"
    "validator_violations,git_commit"
)
THESIS_BLOCK = Block("CS4490Z", 1, 0, 1)
# Caps Solver A's long LIMIT runs so these tests check experiment logic, not
# solver speed.
capped_solve = functools.partial(solve, max_nodes=20_000)


def _fake_result(status="SOLVED", nodes=10, runtime_ms=1.0):
    return SolverResult(
        status=status, assignment=None, nodes=nodes, backtracks=0, runtime_ms=runtime_ms
    )


class ExperimentTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course_data = load_course_data(DATA_PATH)


class CsvFormatTest(ExperimentTestCase):
    def test_columns_match_section_11_1(self):
        self.assertEqual(",".join(experiments.COLUMNS), SPEC_HEADER)

    def test_cli_writes_csv_with_git_commit_on_every_row(self):
        # The CLI configures logging and prints the CSV path; keep both out of
        # the test output.
        with tempfile.TemporaryDirectory() as out_dir, mock.patch.object(
            experiments, "solve", capped_solve
        ), mock.patch.object(
            experiments.logging, "basicConfig"
        ), contextlib.redirect_stdout(
            io.StringIO()
        ):
            experiments.main(["--experiment", "E2", "--split", "dev", "--out", out_dir])
            with open(os.path.join(out_dir, "E2.csv"), encoding="utf-8") as results:
                header = results.readline().strip()
                results.seek(0)
                rows = list(csv.DictReader(results))
        self.assertEqual(header, SPEC_HEADER)
        self.assertEqual(len(rows), 6)
        commits = {row["git_commit"] for row in rows}
        self.assertEqual(len(commits), 1)
        self.assertEqual(commits.pop(), experiments.git_commit())

    def test_dry_run_takes_the_first_seeds_of_the_split(self):
        self.assertEqual(experiments.seeds_for("E1", "dev", 5), [0, 1, 2, 3, 4])
        self.assertEqual(len(experiments.seeds_for("E1", "test", None)), 200)
        self.assertEqual(experiments.seeds_for("E5", "test", None)[-1], 1049)


class RepeatTest(ExperimentTestCase):
    def test_runtime_is_the_median_of_three_repeats(self):
        fakes = iter([_fake_result(runtime_ms=ms) for ms in (5.0, 1.0, 3.0)])
        with mock.patch.object(experiments, "solve", lambda *args: next(fakes)):
            solver_result = experiments.run_solver(None, "basic")
        self.assertEqual(solver_result.runtime_ms, 3.0)

    def test_differing_node_counts_are_logged(self):
        fakes = iter([_fake_result(nodes=nodes) for nodes in (10, 10, 11)])
        instance = mock.Mock(instance_id="hand-built")
        with mock.patch.object(experiments, "solve", lambda *args: next(fakes)):
            with self.assertLogs(experiments.logger, "ERROR"):
                experiments.run_solver(instance, "basic")

    def test_limit_runs_may_differ_without_an_error(self):
        fakes = iter([_fake_result("LIMIT", nodes) for nodes in (900, 950, 1000)])
        with mock.patch.object(experiments, "solve", lambda *args: next(fakes)):
            with self.assertNoLogs(experiments.logger, "ERROR"):
                experiments.run_solver(None, "basic")


class WinterPinTest(ExperimentTestCase):
    def test_pin_comes_from_fall_solver_c(self):
        fall = build_term(self.course_data, "Fall 2025", 1000)
        fall_result = solve(fall, "mrv_fc")
        pin = experiments.winter_pin(self.course_data, fall_result)
        self.assertEqual(pin, {THESIS_BLOCK: fall_result.assignment[THESIS_BLOCK]})

    def test_pin_falls_back_to_the_real_slot(self):
        pin = experiments.winter_pin(self.course_data, _fake_result("LIMIT"))
        self.assertEqual(pin, {THESIS_BLOCK: Placement("Mon", 8.5)})

    def test_winter_instances_carry_the_pin(self):
        fall, winter, fall_result = experiments.term_pair(
            self.course_data, lambda base: base
        )
        self.assertEqual(fall.pinned, {})
        self.assertEqual(
            winter.pinned, {THESIS_BLOCK: fall_result.assignment[THESIS_BLOCK]}
        )


class ExperimentRowsTest(ExperimentTestCase):
    def test_e1_rows_for_one_planted_seed(self):
        with mock.patch.object(experiments, "solve", capped_solve):
            rows = list(experiments.run_e1(self.course_data, [0]))
        self.assertEqual(len(rows), 6)
        self.assertEqual(
            {(row["instance_id"], row["solver"]) for row in rows},
            {
                (instance_id, method)
                for instance_id in ("planted-F25-0", "planted-W26-0")
                for method in experiments.METHODS
            },
        )
        for row in rows:
            self.assertIs(row["planted_feasible"], True)
            self.assertEqual(row["penalty_final"], "")
            if row["status"] == "SOLVED":
                self.assertEqual(row["validator_violations"], 0)
                self.assertTrue(row["flex_y2"].endswith("/64"))

    def test_e5_reports_grid_10_again_as_instr_0(self):
        with mock.patch.object(experiments, "solve", capped_solve):
            rows = list(experiments.run_e5(self.course_data, [0]))
        levels = {row["congestion_level"] for row in rows}
        self.assertEqual(
            levels,
            {
                "grid=10",
                "grid=8",
                "grid=7",
                "grid=5",
                "instr=0",
                "instr=20",
                "instr=40",
            },
        )
        self.assertEqual(len(rows), 7 * 2 * 3)
        grid_10 = [row for row in rows if row["congestion_level"] == "grid=10"]
        instr_0 = [row for row in rows if row["congestion_level"] == "instr=0"]
        for grid_row, instr_row in zip(grid_10, instr_0):
            self.assertEqual(
                instr_row["instance_id"],
                grid_row["instance_id"].replace("grid=10", "instr=0"),
            )
            for column in ("solver", "status", "nodes", "backtracks"):
                self.assertEqual(instr_row[column], grid_row[column])
        for row in rows:
            self.assertIs(row["planted_feasible"], False)
            self.assertTrue(row["instance_id"].endswith(row["congestion_level"]))

    def test_e6_compares_western_with_hill_climbing(self):
        rows = list(experiments.run_e6(self.course_data, []))
        by_key = {(row["term"], row["solver"]): row for row in rows}
        self.assertEqual(len(rows), 4)
        western_fall = by_key[("Fall 2025", experiments.WESTERN)]
        western_winter = by_key[("Winter 2026", experiments.WESTERN)]
        self.assertEqual(western_fall["validator_violations"], 0)
        # The CS2209 and CS2211 overlap (section 11, expected E6 finding).
        self.assertEqual(western_winter["validator_violations"], 1)
        self.assertEqual(western_winter["flex_y2"], "0/1")
        for term in ("Fall 2025", "Winter 2026"):
            ours = by_key[(term, experiments.HILL_CLIMB)]
            self.assertEqual(ours["validator_violations"], 0)
            western = by_key[(term, experiments.WESTERN)]
            self.assertEqual(
                western["penalty_final"],
                sum(western[part] for part in ("s1", "s2", "s3", "s4")),
            )

    def test_hill_climbing_is_skipped_when_solver_c_fails(self):
        instance = build_term(self.course_data, "Fall 2025", 1000)
        with mock.patch.object(
            experiments, "solve", lambda *args: _fake_result("LIMIT")
        ):
            row = experiments.hill_climb_row("E3", instance)
        self.assertEqual(row["status"], "LIMIT")
        self.assertEqual(row["penalty_initial"], "")
        self.assertEqual(row["validator_violations"], "")


if __name__ == "__main__":
    unittest.main()
