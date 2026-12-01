from dataclasses import dataclass, field
from typing import Literal

Status = Literal["SOLVED", "INFEASIBLE", "LIMIT"]


@dataclass(frozen=True)
class Placement:
    day: str  # "Mon" to "Fri"
    start: float  # decimal hours, 8.5 = 8:30


@dataclass(frozen=True)
class Block:
    course: str
    section: int  # 1 or 2
    index: int  # 0 for the first block of the section
    length: int  # hours


@dataclass(frozen=True)
class Section:
    course: str
    number: int
    instructors: frozenset[str]
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Course:
    code: str
    year: int
    kind: Literal["core", "option", "elective"]
    priority: int
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Stream:
    stream_id: str  # "Y1-A", "Y3", ...
    year: int
    core_sections: tuple[tuple[str, int], ...]  # (course, section)
    option_sections: tuple[tuple[str, int], ...]


@dataclass
class Instance:
    instance_id: str
    family: Literal["base", "planted", "congested", "reference"]
    term: Literal["Fall 2025", "Winter 2026"]
    seed: int
    split: Literal["dev", "test", "none"]
    courses: tuple[Course, ...]
    streams: tuple[Stream, ...]
    day_starts: tuple[float, ...]  # allowed daytime start times
    may_overlap: frozenset[frozenset[str]]  # unordered course pairs
    instructor_disliked: dict[str, frozenset[tuple[str, float]]]  # (day, hour start)
    pinned: dict[Block, Placement] = field(default_factory=dict)
    planted_feasible: bool | None = None
    congestion_level: str = ""


Assignment = dict[Block, Placement]


@dataclass
class SolverResult:
    status: Status
    assignment: Assignment | None
    nodes: int
    backtracks: int
    runtime_ms: float
