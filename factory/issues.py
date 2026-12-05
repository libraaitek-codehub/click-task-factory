"""Real, open feature requests from click users (checked online on 2026-12-01).

Grounding tasks in real demand makes them realistic and useful: the task
solves a problem actual click users asked for. The novelty gate still checks
that the feature is absent from click 8.5.1 and from upstream main.
Several of these had AI-written pull requests that maintainers rejected.
"""

ISSUES = [
    {"url": "https://github.com/pallets/click/issues/3652", "area": "help",
     "title": "show '...' in the metavar of options with multiple=True"},
    {"url": "https://github.com/pallets/click/issues/3022", "area": "termui",
     "title": "respect FORCE_COLOR / NO_COLOR environment variables"},
    {"url": "https://github.com/pallets/click/issues/2992", "area": "core",
     "title": "include the usage line in to_info_dict()"},
    {"url": "https://github.com/pallets/click/issues/2881", "area": "help",
     "title": "allow an epilog without indentation"},
    {"url": "https://github.com/pallets/click/issues/2679", "area": "help",
     "title": "option to hide IntRange/FloatRange bounds in help"},
    {"url": "https://github.com/pallets/click/issues/2676", "area": "parser",
     "title": "parse negative numbers as arguments instead of options"},
    {"url": "https://github.com/pallets/click/issues/1428", "area": "types",
     "title": "Path type that requires the path to NOT exist"},
    {"url": "https://github.com/pallets/click/issues/1378", "area": "files",
     "title": "atomic file output that is only replaced if the content changed"},
    {"url": "https://github.com/pallets/click/issues/2683", "area": "help",
     "title": "substitute the command path into help text and epilog"},
    {"url": "https://github.com/pallets/click/issues/2740", "area": "core",
     "title": "show exception __notes__ in error output"},
    {"url": "https://github.com/pallets/click/issues/2778", "area": "help",
     "title": "mark options that can be given multiple times in help"},
]


def issues_for(area: str) -> list[dict]:
    """Issues matching the cell's area first, then two others as wider inspiration.
    They come from the profile (profiles/<name>.json "issues"); for click that is the list above."""
    from .config import PROFILE
    pool = PROFILE.issues if PROFILE.name != "click" or PROFILE.issues else ISSUES
    same = [i for i in pool if i.get("area") == area]
    other = [i for i in pool if i.get("area") != area][:2]
    return same + other
