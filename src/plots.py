import argparse
import csv
import logging
import os
import statistics

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)

TERMS = ("Fall 2025", "Winter 2026")
SOLVERS = ("basic", "mrv", "mrv_fc")
SOLVER_LABELS = {"basic": "A: basic", "mrv": "B: MRV", "mrv_fc": "C: MRV + FC"}
PREFERENCES = ("s1", "s2", "s3", "s4")
GRID_LEVELS = ("grid=10", "grid=8", "grid=7", "grid=5")
INSTRUCTOR_LEVELS = ("instr=0", "instr=20", "instr=40")
RESOLVED = ("SOLVED", "INFEASIBLE")
# Categorical slots in fixed order from the validated reference palette; slots
# 2 to 4 sit below 3:1 on white, so every figure carries a legend or labels.
SERIES_COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600")
NEUTRAL = "#9c9c9c"
TEXT = "#3d3d3d"
GRID_COLOR = "#e6e6e6"
SEGMENT_GAP = 2
# Solvers often resolve the same share; a small sideways offset and a marker
# shape per solver keep coincident lines visible.
SOLVER_MARKERS = {"basic": "o", "mrv": "s", "mrv_fc": "^"}
SOLVER_OFFSETS = {"basic": -0.06, "mrv": 0.0, "mrv_fc": 0.06}

logger = logging.getLogger(__name__)


def read_rows(results_dir, experiment):
    path = os.path.join(results_dir, f"{experiment}.csv")
    if not os.path.exists(path):
        logger.warning("%s not found, skipping its figure", path)
        return None
    with open(path, newline="", encoding="utf-8") as results_file:
        return list(csv.DictReader(results_file))


def _style(axes):
    axes.spines[["top", "right"]].set_visible(False)
    axes.spines[["left", "bottom"]].set_color(GRID_COLOR)
    axes.tick_params(colors=TEXT, length=0)
    axes.yaxis.grid(True, color=GRID_COLOR, linewidth=1)
    axes.set_axisbelow(True)


def _save(figure, out_dir, name):
    path = os.path.join(out_dir, name)
    figure.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(figure)
    return path


def plot_e1(rows, out_dir):
    figure, panels = plt.subplots(
        1, 2, figsize=(9, 4), layout="constrained", sharey=True
    )
    for axes, term in zip(panels, TERMS):
        # LIMIT runs count at the node count they reached (section 11).
        nodes_by_solver = [
            [
                int(row["nodes"])
                for row in rows
                if row["term"] == term and row["solver"] == solver
            ]
            for solver in SOLVERS
        ]
        boxes = axes.boxplot(
            nodes_by_solver,
            patch_artist=True,
            widths=0.5,
            medianprops={"color": TEXT, "linewidth": 2},
            whiskerprops={"color": TEXT},
            capprops={"color": TEXT},
            flierprops={"marker": "o", "markersize": 4, "markeredgecolor": TEXT},
        )
        for box, color in zip(boxes["boxes"], SERIES_COLORS):
            box.set(facecolor=color, edgecolor=color, alpha=0.85)
        axes.set_xticks(range(1, len(SOLVERS) + 1))
        axes.set_xticklabels([SOLVER_LABELS[solver] for solver in SOLVERS])
        axes.set_yscale("log")
        axes.set_title(term, color=TEXT)
        _style(axes)
    panels[0].set_ylabel("Nodes (log scale)", color=TEXT)
    figure.suptitle("E1: search effort on planted instances", color=TEXT)
    return _save(figure, out_dir, "e1_nodes.png")


def _stacked_bar(axes, x, parts, width, label_total):
    bottom = 0
    for part, value, color in zip(PREFERENCES, parts, SERIES_COLORS):
        axes.bar(
            x,
            value,
            width,
            bottom=bottom,
            color=color,
            edgecolor="white",
            linewidth=SEGMENT_GAP,
            label=part.upper(),
        )
        bottom += value
    if label_total:
        axes.annotate(
            f"{bottom:.1f}",
            (x, bottom),
            ha="center",
            va="bottom",
            color=TEXT,
            fontsize=8,
            xytext=(0, 2),
            textcoords="offset points",
        )


def _mean(rows, column):
    return statistics.mean(float(row[column]) for row in rows)


def plot_e3(rows, out_dir):
    climbed = [row for row in rows if row["penalty_final"] != ""]
    families = [
        family
        for family in ("base", "planted")
        if any(r["family"] == family for r in climbed)
    ]
    figure, panels = plt.subplots(
        1, 2, figsize=(9, 4), layout="constrained", sharey=True
    )
    width = 0.35
    for axes, term in zip(panels, TERMS):
        for position, family in enumerate(families):
            group = [r for r in climbed if r["term"] == term and r["family"] == family]
            if not group:
                continue
            before = _mean(group, "penalty_initial")
            axes.bar(
                position - width / 2,
                before,
                width,
                color=NEUTRAL,
                edgecolor="white",
                linewidth=SEGMENT_GAP,
                label="Before (total)",
            )
            axes.annotate(
                f"{before:.1f}",
                (position - width / 2, before),
                ha="center",
                va="bottom",
                color=TEXT,
                fontsize=8,
                xytext=(0, 2),
                textcoords="offset points",
            )
            _stacked_bar(
                axes,
                position + width / 2,
                [_mean(group, part) for part in PREFERENCES],
                width,
                label_total=True,
            )
        axes.set_xticks(range(len(families)))
        axes.set_xticklabels([f"{family}\nbefore | after" for family in families])
        axes.set_title(term, color=TEXT)
        _style(axes)
    panels[0].set_ylabel("Mean penalty", color=TEXT)
    _dedupe_legend(panels[1])
    figure.suptitle("E3: penalty before and after hill climbing", color=TEXT)
    return _save(figure, out_dir, "e3_penalty.png")


def _dedupe_legend(axes):
    handles, labels = axes.get_legend_handles_labels()
    unique = dict(zip(labels, handles))
    # Outside the plot area so the legend never covers a bar.
    axes.legend(
        unique.values(),
        unique.keys(),
        frameon=False,
        fontsize=8,
        loc="upper left",
        bbox_to_anchor=(1.0, 1.0),
    )


def resolved_share(rows, solver, level):
    runs = [r for r in rows if r["solver"] == solver and r["congestion_level"] == level]
    if not runs:
        return None
    return sum(r["status"] in RESOLVED for r in runs) / len(runs)


def plot_e5(rows, out_dir):
    paths = []
    for name, levels, title in (
        ("e5_grid.png", GRID_LEVELS, "daytime start times kept"),
        ("e5_instructors.png", INSTRUCTOR_LEVELS, "instructors removed"),
    ):
        figure, axes = plt.subplots(figsize=(6, 4), layout="constrained")
        for solver, color in zip(SOLVERS, SERIES_COLORS):
            shares = [resolved_share(rows, solver, level) for level in levels]
            points = [(i, share) for i, share in enumerate(shares) if share is not None]
            if not points:
                continue
            xs, ys = zip(*points)
            axes.plot(
                [x + SOLVER_OFFSETS[solver] for x in xs],
                [100 * y for y in ys],
                color=color,
                linewidth=2,
                marker=SOLVER_MARKERS[solver],
                markersize=8,
                markeredgecolor="white",
                markeredgewidth=SEGMENT_GAP,
                label=SOLVER_LABELS[solver],
            )
        axes.set_xticks(range(len(levels)))
        axes.set_xticklabels(levels)
        axes.set_ylim(0, 105)
        axes.set_ylabel("Runs resolved within limits (%)", color=TEXT)
        axes.set_xlabel(f"Congestion: {title}", color=TEXT)
        axes.legend(frameon=False, fontsize=8)
        axes.set_title("E5: share SOLVED or INFEASIBLE", color=TEXT)
        _style(axes)
        paths.append(_save(figure, out_dir, name))
    return paths


def plot_e6(rows, out_dir):
    sources = (("western", "Western"), ("hill_climb", "Ours"))
    by_key = {(row["term"], row["solver"]): row for row in rows}
    figure, (penalty_axes, flex_axes) = plt.subplots(
        1, 2, figsize=(10, 4), layout="constrained"
    )

    width = 0.35
    for position, term in enumerate(TERMS):
        for offset, (solver, _label) in zip((-width / 2, width / 2), sources):
            row = by_key.get((term, solver))
            if row is None or row["penalty_final"] == "":
                continue
            _stacked_bar(
                penalty_axes,
                position + offset,
                [float(row[part]) for part in PREFERENCES],
                width,
                label_total=True,
            )
    penalty_axes.set_xticks(range(len(TERMS)))
    penalty_axes.set_xticklabels([f"{term}\nWestern | Ours" for term in TERMS])
    penalty_axes.set_ylabel("Penalty", color=TEXT)
    penalty_axes.set_title("Penalty breakdown", color=TEXT)
    _dedupe_legend(penalty_axes)
    _style(penalty_axes)

    groups = [(term, year) for term in TERMS for year in (1, 2)]
    for offset, (solver, label), color in zip(
        (-width / 2, width / 2), sources, SERIES_COLORS
    ):
        for position, (term, year) in enumerate(groups):
            row = by_key.get((term, solver))
            if row is None or row[f"flex_y{year}"] == "":
                continue
            clash_free, total = (int(n) for n in row[f"flex_y{year}"].split("/"))
            share = 100 * clash_free / total
            flex_axes.bar(
                position + offset,
                share,
                width,
                color=color,
                edgecolor="white",
                linewidth=SEGMENT_GAP,
                label=label,
            )
            flex_axes.annotate(
                f"{clash_free}/{total}",
                (position + offset, share),
                ha="center",
                va="bottom",
                color=TEXT,
                fontsize=8,
                xytext=(0, 2),
                textcoords="offset points",
            )
    flex_axes.set_xticks(range(len(groups)))
    flex_axes.set_xticklabels([f"{term.split()[0]} Y{year}" for term, year in groups])
    flex_axes.set_ylim(0, 115)
    flex_axes.set_ylabel("Clash-free section choices (%)", color=TEXT)
    flex_axes.set_title("Student flexibility", color=TEXT)
    _dedupe_legend(flex_axes)
    _style(flex_axes)
    figure.suptitle("E6: Western's real timetable against ours", color=TEXT)
    return _save(figure, out_dir, "e6_reference.png")


FIGURES = (("E1", plot_e1), ("E3", plot_e3), ("E5", plot_e5), ("E6", plot_e6))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Draw the section 11.2 figures.")
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    os.makedirs(arguments.out, exist_ok=True)
    for experiment, plot in FIGURES:
        rows = read_rows(arguments.results, experiment)
        if rows is None:
            continue
        written = plot(rows, arguments.out)
        for path in written if isinstance(written, list) else [written]:
            print(path)


if __name__ == "__main__":
    main()
