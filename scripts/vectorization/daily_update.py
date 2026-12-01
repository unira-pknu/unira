"""Plan daily non-syllabus coverage and run one isolated ingestion scope.

Planning uses only registry JSON and the standard library. Collection, model and
database imports are delayed until an explicit --scope execution.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEPARTMENT_PARTITIONS = 3


def build_matrix(root: Path = PROJECT_ROOT) -> dict:
    registry = json.loads((root / "scripts/crawlers/departments/registry.json").read_text(encoding="utf-8"))
    enabled = [row for row in registry["departments"] if row.get("enabled", True)
               and any(section.get("enabled", True) for section in row.get("sections", []))]
    count = min(DEPARTMENT_PARTITIONS, len(enabled))
    units = [{"id": f"departments-{i}", "scope": "department", "partition": f"{i}/{count}",
              "category": ""} for i in range(count)]
    pages = json.loads((root / "scripts/crawlers/main/pages.json").read_text(encoding="utf-8"))
    categories = sorted({row["category_path"][0] for row in pages["pages"] if row.get("enabled")})
    units += [{"id": f"main-{i}", "scope": "main", "partition": "", "category": category}
              for i, category in enumerate(categories)]
    units.append({"id": "regulations", "scope": "rule", "partition": "", "category": ""})
    return {"include": units}


def state_paths(scope: str, completed: list[str], root: Path = PROJECT_ROOT) -> list[Path]:
    """Stage only acknowledged scopes, never state from an unfinished main/rule run."""
    state = root / "state"
    if scope == "department":
        registry = json.loads((root / "scripts/crawlers/departments/registry.json").read_text(encoding="utf-8"))
        locations = {row["dataset"]: row["storage_path"] for row in registry["departments"]}
        candidates = []
        for name in set(completed):
            if name not in locations:
                raise ValueError(f"Unknown completed department: {name}")
            parts = locations[name]
            candidates.append(state.joinpath("department", *parts[:-1], parts[-1] + ".json"))
    elif scope == "main":
        candidates = ([state / (name + ".json") for name in
                       ("pknu_main", "pknu_notice", "pknu_student_life")]
                      if "pknu_main" in completed else [])
    elif scope == "rule":
        candidates = [state / "rule.json"] if "rule" in completed else []
    else:
        raise ValueError(f"Unknown scope: {scope}")
    for path in candidates:
        if not path.resolve().is_relative_to(state.resolve()):
            raise ValueError("State path outside state directory")
    return sorted(path for path in candidates if path.is_file())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--plan", action="store_true")
    actions.add_argument("--stage-completed-state", action="store_true")
    parser.add_argument("--scope", choices=("department", "main", "rule"))
    parser.add_argument("--partition", default="")
    parser.add_argument("--category", default="")
    parser.add_argument("--recent-pages", type=int, default=3)
    parser.add_argument("--completed-file", type=Path)
    args = parser.parse_args(argv)
    if args.plan:
        print(json.dumps(build_matrix(), ensure_ascii=False))
        return
    if not args.scope or args.completed_file is None:
        parser.error("--scope and --completed-file are required")
    if args.stage_completed_state:
        completed = (args.completed_file.read_text(encoding="utf-8").splitlines()
                     if args.completed_file.is_file() else [])
        paths = state_paths(args.scope, completed)
        if paths:
            subprocess.run(["git", "add", "--", *(str(p.relative_to(PROJECT_ROOT)) for p in paths)],
                           cwd=PROJECT_ROOT, check=True)
        print(f"Acknowledged state files: {len(paths)}")
        return
    if args.recent_pages < 1:
        parser.error("--recent-pages must be positive")
    command = ["--completed-file", str(args.completed_file), "--recent-pages", str(args.recent_pages),
               "--skip-priority-refresh"]
    if args.scope == "department":
        if not args.partition or args.category:
            parser.error("department scope requires --partition and no --category")
        command += ["--department-shard", args.partition]
    elif args.scope == "main":
        if not args.category or args.partition:
            parser.error("main scope requires --category and no --partition")
        command += ["--dataset", "pknu_main", "--main-category", args.category]
    else:
        if args.partition or args.category:
            parser.error("rule scope does not accept a partition/category")
        command += ["--dataset", "rule"]
    if args.completed_file.resolve().is_relative_to((PROJECT_ROOT / "state").resolve()):
        parser.error("--completed-file must not overwrite a crawl state file")
    args.completed_file.parent.mkdir(parents=True, exist_ok=True)
    args.completed_file.write_text("", encoding="utf-8")
    from scripts.vectorization.preprocessing_pipeline_recent import main as run_recent
    run_recent(command)


if __name__ == "__main__":
    main()
