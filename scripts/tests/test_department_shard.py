"""Daily full-scope coverage, isolated partitions and safe state acknowledgement."""

from __future__ import annotations

import subprocess
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.vectorization import preprocessing_pipeline_recent as recent

DEPARTMENTS = ["ce", "chem", "english", "me", "mae", "physics", "stat"]


def shard_args(**overrides):
    values = {
        "department_shard": "0/3",
        "between_datasets_delay": 5.0,
        "max_consecutive_crawl_failures": 3,
        "completed_file": None,
        "time_budget_minutes": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class DepartmentShardTests(unittest.TestCase):
    def test_slices_cover_every_department_once_including_ce(self):
        slices = [recent.department_shard(f"{n}/3", DEPARTMENTS) for n in range(3)]
        self.assertEqual(sorted(name for part in slices for name in part), sorted(set(DEPARTMENTS)))
        self.assertEqual(len(DEPARTMENTS), len(set(name for part in slices for name in part)))

    def test_bad_shard_spec_is_rejected(self):
        for spec in ("3/3", "-1/3", "0/0"):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                recent.department_shard(spec, DEPARTMENTS)


class DepartmentShardRunTests(unittest.TestCase):
    def run_shard(self, names, crawl=None, process=None, **overrides):
        calls = {"crawl": [], "process": []}

        def fake_crawl(name, args):
            calls["crawl"].append(name)
            if crawl:
                crawl(name)

        def fake_process(datasets, started_at, args):
            calls["process"].append(list(datasets))
            if process:
                process(datasets[0])

        with tempfile.TemporaryDirectory() as tmp:
            completed = Path(tmp) / "completed.txt"
            args = shard_args(completed_file=completed, **overrides)
            with patch.object(recent, "crawl_dataset", side_effect=fake_crawl),                  patch.object(recent, "process_recent", side_effect=fake_process),                  patch.object(recent.time, "sleep") as sleep:
                try:
                    recent.run_department_shard(names, args)
                    error = None
                except RuntimeError as raised:
                    error = raised
            done = completed.read_text(encoding="utf-8").split() if completed.exists() else []
        return calls, done, error, sleep

    def test_each_department_is_loaded_before_the_next_is_crawled(self):
        calls, done, error, sleep = self.run_shard(["chem", "me"])
        self.assertEqual([["chem"], ["me"]], calls["process"])
        self.assertEqual(["chem", "me"], done)
        self.assertIsNone(error)
        self.assertEqual(1, sleep.call_count)

    def test_a_broken_site_is_not_recorded_and_does_not_stop_the_shard(self):
        def crawl(name):
            if name == "english":
                raise subprocess.CalledProcessError(1, ["engine"])

        calls, done, error, _ = self.run_shard(["chem", "english", "me"], crawl=crawl)
        self.assertEqual(["chem", "english", "me"], calls["crawl"])
        self.assertEqual(["chem", "me"], done)
        self.assertIn("english", str(error))

    def test_a_failed_load_is_not_recorded(self):
        def process(name):
            if name == "chem":
                raise RuntimeError("db down")

        _, done, error, _ = self.run_shard(["chem", "me"], process=process)
        self.assertEqual(["me"], done)
        self.assertIn("chem", str(error))

    def test_a_run_of_failures_stops_before_hammering_the_server(self):
        def crawl(name):
            raise subprocess.CalledProcessError(1, ["engine"])

        calls, done, _, _ = self.run_shard(["a", "b", "c", "d", "e"], crawl=crawl)
        self.assertEqual(["a", "b", "c"], calls["crawl"])
        self.assertEqual([], done)

    def test_time_budget_marks_unvisited_departments_as_incomplete(self):
        clock = iter([0.0, 0.0, 61.0, 61.0])
        with patch.object(recent.time, "monotonic", side_effect=lambda: next(clock)):
            calls, done, error, _ = self.run_shard(["chem", "me", "stat"], time_budget_minutes=1)
        self.assertEqual(["chem"], calls["crawl"])
        self.assertEqual(["chem"], done)
        self.assertIn("department(s) failed", str(error))

    def test_skipping_database_loading_never_acknowledges_crawl_state(self):
        _, done, error, _ = self.run_shard(["chem"], skip_load=True)
        self.assertEqual([], done)
        self.assertIsNone(error)


class FixedDailySetTests(unittest.TestCase):
    def test_the_fixed_daily_set_still_fails_fast(self):
        with patch.object(recent, "crawl_dataset", side_effect=subprocess.CalledProcessError(1, ["x"])):
            with self.assertRaises(subprocess.CalledProcessError):
                recent.crawl_datasets(["ce", "pknu_notice"], shard_args(department_shard=None))


class StudentLifeSpecialPagesTests(unittest.TestCase):
    # 2026-11-13: 학사일정·전공제도 had never reached the DB; only the full weekly run adds them.
    def run_mode(self, mode):
        args = SimpleNamespace(student_life_mode=mode, student_life_limit=None)
        with patch.object(recent, "run_command") as run:
            recent.crawl_dataset("pknu_student_life", args)
        return [call.args[0] for call in run.call_args_list]

    def test_full_run_also_collects_special_student_life_pages(self):
        from scripts.crawlers.main.categories.student_life import SPECIAL_PAGE_IDS
        commands = self.run_mode("all")
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[1][1:4], ["-m", "scripts.crawlers.main.run", "--page-ids"])
        self.assertEqual(commands[1][4:], [str(page_id) for page_id in SPECIAL_PAGE_IDS])
        self.assertIn("31", commands[1])  # 학사일정
        self.assertNotIn("434", commands[1])  # the guide is collected by --mode guide

    def test_daily_guide_run_is_unchanged(self):
        self.assertEqual(len(self.run_mode("guide")), 1)


class DailyCoverageTests(unittest.TestCase):
    def test_plan_uses_enabled_categories_and_includes_every_department_partition_each_day(self):
        from scripts.vectorization.daily_update import build_matrix
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            department_file = root / "scripts/crawlers/departments/registry.json"
            pages_file = root / "scripts/crawlers/main/pages.json"
            department_file.parent.mkdir(parents=True)
            pages_file.parent.mkdir(parents=True)
            department_file.write_text(json.dumps({"departments": [
                {"dataset": name, "enabled": True, "sections": [{"enabled": True}]}
                for name in DEPARTMENTS
            ]}), encoding="utf-8")
            pages_file.write_text(json.dumps({"pages": [
                {"page_id": 1, "enabled": True, "category_path": ["student", "guide"]},
                {"page_id": 2, "enabled": True, "category_path": ["community", "notice"]},
                {"page_id": 3, "enabled": True, "category_path": ["community", "notice"]},
                {"page_id": 4, "enabled": False, "category_path": ["excluded"]},
            ]}), encoding="utf-8")
            units = build_matrix(root)["include"]
        partitions = [unit["partition"] for unit in units if unit["scope"] == "department"]
        self.assertCountEqual(DEPARTMENTS, [name for spec in partitions
                                           for name in recent.department_shard(spec, DEPARTMENTS)])
        self.assertEqual({"community", "student"}, {u["category"] for u in units if u["scope"] == "main"})
        self.assertEqual(1, sum(u["scope"] == "rule" for u in units))
        self.assertTrue(all(u["scope"] != "pknu_syllabus" for u in units))

    def test_failed_main_scope_cannot_stage_its_shared_state(self):
        from scripts.vectorization.daily_update import state_paths
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            for name in ("pknu_notice", "pknu_student_life", "rule", "pknu_syllabus"):
                (root / "state" / (name + ".json")).write_text("{}", encoding="utf-8")
            self.assertEqual([], state_paths("main", [], root))
            self.assertEqual({"pknu_notice.json", "pknu_student_life.json"},
                             {p.name for p in state_paths("main", ["pknu_main"], root)})

    def test_rule_defaults_do_not_use_smoke_limits(self):
        args = recent.parse_args(["--dataset", "rule"])
        with patch.object(recent, "run_command") as run:
            recent.crawl_dataset("rule", args)
        self.assertNotIn("--max-law-items", run.call_args.args[0])
        self.assertNotIn("--max-bylaw-pages", run.call_args.args[0])

    def test_main_category_routes_only_enabled_pages_and_keeps_canonical_dataset(self):
        from scripts.crawlers.main.routes import MainRoute
        routes = {1: MainRoute(1, "notice", ("커뮤니티", "공지")),
                  2: MainRoute(2, "static", ("대학생활", "안내"))}
        with patch("scripts.crawlers.main.routes.ROUTES", routes):
            args = recent.parse_args(["--dataset", "pknu_main", "--main-category", "커뮤니티"])
            with patch.object(recent, "run_command") as run:
                recent.crawl_dataset("pknu_main", args)
        command = run.call_args.args[0]
        selected = command[command.index("--page-ids") + 1:command.index("--board-pages")]
        self.assertEqual(["1"], selected)
        self.assertIn("--fail-on-partial", command)

    def test_priorities_can_be_deferred_without_skipping_ingestion(self):
        args = SimpleNamespace(load_batch_size=200, skip_priority_refresh=True)
        with patch.object(recent, "load_to_supabase", return_value=1) as load:
            recent.load_recent(["pknu_main"], args)
        self.assertEqual("pknu_main", load.call_args.kwargs["dataset"])
        self.assertFalse(load.call_args.kwargs["refresh_priorities"])

    def test_vector_failure_is_not_acknowledged_as_success(self):
        args = SimpleNamespace(dry_run=False, vector_batch_size=2)
        with patch.object(recent, "make_recent_embedder", return_value=object()), \
             patch.object(recent, "run_vectorization", return_value={"num_files_failed": 1}):
            with self.assertRaisesRegex(RuntimeError, "state must not advance"):
                recent.vectorize_recent(["pknu_main"], {"pknu_main": [Path("document.json")]}, args)


if __name__ == "__main__":
    unittest.main()
