import contextlib
import csv
import importlib.util
import io
import os
import tempfile
import unittest

from src.experiments import COLUMNS

HAS_MATPLOTLIB = importlib.util.find_spec("matplotlib") is not None
if HAS_MATPLOTLIB:
    from src import plots

FIGURES = (
    "e1_nodes.png",
    "e3_penalty.png",
    "e5_grid.png",
    "e5_instructors.png",
    "e6_reference.png",
)


def _row(**fields):
    row = dict.fromkeys(COLUMNS, "")
    row.update(fields)
    return row


def _write(results_dir, experiment, rows):
    path = os.path.join(results_dir, f"{experiment}.csv")
    with open(path, "w", newline="", encoding="utf-8") as results_file:
        writer = csv.DictWriter(results_file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _hand_built_results(results_dir):
    terms = ("Fall 2025", "Winter 2026")
    solvers = ("basic", "mrv", "mrv_fc")
    _write(
        results_dir,
        "E1",
        [
            _row(term=term, solver=solver, status="SOLVED", nodes=nodes)
            for term in terms
            for solver in solvers
            for nodes in (60, 200, 1_000_000)
        ],
    )
    _write(
        results_dir,
        "E3",
        [
            _row(
                term=term,
                family=family,
                solver="hill_climb",
                status="SOLVED",
                penalty_initial=250,
                penalty_final=6,
                s1=2,
                s2=3,
                s3=0,
                s4=1,
            )
            for term in terms
            for family in ("base", "planted")
        ],
    )
    levels = ("grid=10", "grid=8", "grid=7", "grid=5", "instr=0", "instr=20")
    _write(
        results_dir,
        "E5",
        [
            _row(term=term, solver=solver, congestion_level=level, status=status)
            for term in terms
            for solver in solvers
            for level in levels
            for status in ("SOLVED", "LIMIT")
        ],
    )
    _write(
        results_dir,
        "E6",
        [
            _row(
                term=term,
                solver=solver,
                penalty_final=10,
                s1=4,
                s2=3,
                s3=2,
                s4=1,
                flex_y1="2/2",
                flex_y2="0/1",
            )
            for term in terms
            for solver in ("western", "hill_climb")
        ],
    )


@unittest.skipUnless(HAS_MATPLOTLIB, "plots.py needs matplotlib")
class PlotsTest(unittest.TestCase):
    def run_cli(self, results_dir, out_dir):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertLogs(
            plots.logger, "INFO"
        ) as logs:
            plots.logger.info("start")
            plots.main(["--results", results_dir, "--out", out_dir])
        return output.getvalue(), logs.output

    def test_one_command_draws_every_figure(self):
        with tempfile.TemporaryDirectory() as results_dir:
            _hand_built_results(results_dir)
            out_dir = os.path.join(results_dir, "figures")
            printed, _ = self.run_cli(results_dir, out_dir)
            for name in FIGURES:
                with self.subTest(figure=name):
                    path = os.path.join(out_dir, name)
                    self.assertIn(path, printed)
                    self.assertGreater(os.path.getsize(path), 0)

    def test_missing_csv_skips_its_figure_with_a_warning(self):
        with tempfile.TemporaryDirectory() as results_dir:
            _hand_built_results(results_dir)
            os.remove(os.path.join(results_dir, "E5.csv"))
            out_dir = os.path.join(results_dir, "figures")
            _, logs = self.run_cli(results_dir, out_dir)
            self.assertFalse(os.path.exists(os.path.join(out_dir, "e5_grid.png")))
            self.assertTrue(os.path.exists(os.path.join(out_dir, "e6_reference.png")))
            self.assertTrue(any("E5.csv not found" in line for line in logs))

    def test_resolved_share_counts_solved_and_infeasible(self):
        rows = [
            _row(solver="basic", congestion_level="grid=5", status=status)
            for status in ("SOLVED", "INFEASIBLE", "LIMIT", "LIMIT")
        ]
        self.assertEqual(plots.resolved_share(rows, "basic", "grid=5"), 0.5)
        self.assertIsNone(plots.resolved_share(rows, "mrv", "grid=5"))


if __name__ == "__main__":
    unittest.main()
