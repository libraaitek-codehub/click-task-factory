"""The variation matrix: where in click a feature lives, and what kind of thinking it needs.

A seed picks N cells so that no two tasks share a row (area) or a column
(behaviour shape). Each cell becomes a brief for the feature designer.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .config import PROFILE  # noqa: E402

# Rows of the grid: where in the repository a feature lives (from the profile;
# profiles/click.json holds click's eight areas, init-repo makes one per module).
AREAS = dict(PROFILE.areas)

# The module(s) each area is about. A task whose gold touches NONE of them has drifted
# into another area (seen 2 Dec 2026: a "parser" cell produced a NO_COLOR/FORCE_COLOR task
# in termui.py), so the variation grid would be wrong. pipeline.finish flags it.
AREA_FILES = {k: set(v) for k, v in PROFILE.area_files.items()}


def area_drift(area: str, gold_files: list[str]) -> bool:
    """True when the gold changes none of the area's own modules."""
    own = AREA_FILES.get(area)
    return bool(own) and not any(f.rsplit("/", 1)[-1] in own for f in gold_files)


SHAPES = {
    "grammar": "parse a new textual input format with precise accept/reject rules",
    "precedence": "merge several sources of a value with an exact priority order",
    "lifecycle": "make things happen in an exact order, including on errors and cleanup",
    "rendering": "produce output in an exact, byte-for-byte specified layout",
    "stateful": "track state or resources across calls, with reset and limits",
    "api": "design a new public API (class, decorator or keyword) that composes with existing ones",
}

# Ideas the designer must avoid: already upstream, or so common they would not be new.
BANNED_IDEAS = list(PROFILE.banned_ideas)


@dataclass(frozen=True)
class Cell:
    area: str
    shape: str

    @property
    def brief(self) -> str:
        return (f"AREA = {self.area}: {AREAS[self.area]}\n"
                f"BEHAVIOUR SHAPE = {self.shape}: {SHAPES[self.shape]}")


def pick_cells(n: int, seed: int) -> list[Cell]:
    """n cells with no repeated area and no repeated shape."""
    if n > min(len(AREAS), len(SHAPES)):
        raise ValueError(f"at most {min(len(AREAS), len(SHAPES))} cells fit without repeats")
    rng = random.Random(seed)
    areas = rng.sample(sorted(AREAS), n)
    shapes = rng.sample(sorted(SHAPES), n)
    return [Cell(a, s) for a, s in zip(areas, shapes)]


# What makes a coding task genuinely hard for an AI agent (not just long).
# The designer must use at least 3 of these; the evolve step adds more.
DIFFICULTY_LEVERS = {
    "cross-module": "the change must be coordinated across 2+ modules (e.g. parser + core + help)",
    "existing-interaction": "it must interact correctly with existing features: defaults, envvars, "
                            "multiple=True, nargs, prompts, callbacks, chain=True groups",
    "ordering": "the exact order of checks or events matters (which error wins, when callbacks run)",
    "state": "state must be carried across calls or contexts and reset correctly",
    "exact-output": "byte-exact output: help layout, wrapping, error text",
    "backward-compat": "old call signatures and behaviour must keep working in subtle cases",
    "error-paths": "several distinct failure modes, each with its own exact message",
    "resource-lifecycle": "resources (files, streams, contexts) must be closed/cleaned even on errors",
    "grammar": "a small input language with precise accept/reject rules",
}

# Patterns of hard features in click, as inspiration for the designer.
HARD_PATTERNS = [
    "a new parameter source that must slot into the existing default/envvar/prompt priority chain",
    "a validation that runs after ALL parameters are parsed and reports errors in a defined order",
    "help output that adds a new section, with wrapping that must match click's formatter exactly",
    "a group-level feature that must behave correctly with chain=True and nested subgroups",
    "a parser extension that must not break '--', option clustering (-abc) or negative numbers",
    "context state that is inherited by subcommands but can be overridden, and is reset per invocation",
    "a resource opened lazily that must be closed on success, on error and on --help",
    "shell-completion output for the new feature in all supported shells' formats",
]
