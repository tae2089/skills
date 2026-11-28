#!/usr/bin/env python3
"""Regression tests for migrate-to-go telemetry.py."""

import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import telemetry  # noqa: E402


class TestAnalyzeDirectory(unittest.TestCase):
  """Tests for language-aware comment, backtick, and hazard scanning."""

  def test_cpp_preprocessor_counted_as_code_and_hazard(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "main.cpp").write_text(
          "#include <stdio.h>\n"
          "#define ALLOC(n) malloc(n)\n"
          "int main() { return 0; }\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=False)
      self.assertEqual(stats["code_loc"], 3)
      self.assertEqual(stats["comment_loc"], 0)
      self.assertEqual(stats["hazards_count"], 1)

  def test_js_private_field_counted_as_code(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "counter.ts").write_text(
          "export class Counter {\n"
          "  #count = 0;\n"
          "  inc() { this.#count++; }\n"
          "}\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=False)
      self.assertEqual(stats["code_loc"], 4)
      self.assertEqual(stats["comment_loc"], 0)

  def test_go_trailing_comment_backtick_does_not_swallow_file(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "main.go").write_text(
          'package main\n'
          'import "unsafe"\n'
          "func f() {\n"
          "\tx := 1 // see `foo\n"
          "\t_ = unsafe.Pointer(&x)\n"
          "}\n"
          "func g() {}\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=True)
      self.assertEqual(stats["unsafe_usages"], 1)
      self.assertFalse(stats["unsafe_free"])
      # f spans 4 lines and g spans 1: 5 function lines / 2 functions -> 3
      self.assertEqual(stats["avg_fn_loc"], 3)

  def test_go_multiline_raw_string_skips_inner_unsafe(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "main.go").write_text(
          "package main\n"
          'import "unsafe"\n'
          "func f() string {\n"
          "\ts := `http://example.com\n"
          "unsafe.Pointer(nil)\n"
          "`\n"
          "\t_ = unsafe.Sizeof(0)\n"
          "\treturn s\n"
          "}\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=True)
      self.assertEqual(stats["unsafe_usages"], 1)

  def test_ts_multiline_backtick_start_line_skips_hazards(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "a.ts").write_text(
          'const doc = `example: eval("1+1") and x as any\nline2`;\n',
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=False)
      self.assertEqual(stats["hazards_count"], 0)

  def test_go_multiline_backtick_closing_line_parses_trailing_code(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "a.go").write_text(
          "package main\n"
          'import "unsafe"\n'
          "func f() {\n"
          "\ts := `line1\n"
          "line2`; _ = unsafe.Pointer(nil) }\n"
          "func g() {\n"
          "\tx := 1\n"
          "\t_ = x\n"
          "}\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=True)
      self.assertEqual(stats["unsafe_usages"], 1)
      self.assertFalse(stats["unsafe_free"])
      self.assertEqual(stats["max_nesting_depth"], 1)

  def _scan(self, files: dict, is_go: bool) -> dict:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
      return telemetry.analyze_directory(root, is_go=is_go)

  def test_hash_comment_languages_do_not_open_block_comments(self) -> None:
    stats = self._scan(
        {"a.py": "x = 1\n/* not a comment\ny = eval('1')\n"}, is_go=False
    )
    self.assertEqual(stats["code_loc"], 3)
    self.assertEqual(stats["comment_loc"], 0)
    self.assertEqual(stats["hazards_count"], 1)

  def test_ts_escaped_backtick_does_not_close_template_literal(self) -> None:
    stats = self._scan(
        {"a.ts": "const s = `a \\` b\neval(x)\n`;\nconst t = 1;\n"},
        is_go=False,
    )
    self.assertEqual(stats["hazards_count"], 0)

  def test_ts_escaped_backtick_in_single_line_literal_stays_closed(self) -> None:
    stats = self._scan(
        {"a.ts": "const s = `a \\` b`;\nconst t = eval(x);\n"}, is_go=False
    )
    self.assertEqual(stats["hazards_count"], 1)

  def test_go_unsafe_identifier_without_import_is_not_counted(self) -> None:
    stats = self._scan(
        {"a.go": "package main\nfunc f(unsafe T) { _ = unsafe.Field }\n"},
        is_go=True,
    )
    self.assertEqual(stats["unsafe_usages"], 0)

  def test_go_unsafe_counted_after_grouped_import(self) -> None:
    stats = self._scan(
        {"a.go": 'package main\nimport (\n\t"fmt"\n\t"unsafe"\n)\n'
                 "func f() { _ = unsafe.Pointer(nil); fmt.Println() }\n"},
        is_go=True,
    )
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_go_unsafe_string_outside_import_does_not_enable_alias(self) -> None:
    stats = self._scan(
        {"a.go": 'package main\nvar names = []string{\n\t"unsafe",\n}\n'
                 'var s = []string{\n"unsafe"\n}\n'
                 "func f(unsafe T) { _ = unsafe.Field }\n"},
        is_go=True,
    )
    self.assertEqual(stats["unsafe_usages"], 0)

  def test_python_eval_method_call_is_not_hazard(self) -> None:
    stats = self._scan(
        {"a.py": "model.eval()\nsession.exec(q)\nexec(code)\n"}, is_go=False
    )
    self.assertEqual(stats["hazards_count"], 1)

  def test_legacy_test_files_are_excluded(self) -> None:
    stats = self._scan(
        {
            "app.py": "x = 1\n",
            "test_app.py": "y = 2\nz = 3\n",
            "app_test.py": "y = 2\n",
            "util.ts": "const a = 1;\n",
            "util.test.ts": "const b = 2;\n",
            "util.spec.js": "const c = 3;\n",
            "AppTest.java": "class AppTest {}\n",
        },
        is_go=False,
    )
    self.assertEqual(stats["code_loc"], 2)

  def test_max_nesting_depth_cap_is_symmetric(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      go_dir = root / "go"
      c_dir = root / "c"
      go_dir.mkdir()
      c_dir.mkdir()
      opens = "".join("{\n" for _ in range(16))
      closes = "".join("}\n" for _ in range(16))
      (go_dir / "deep.go").write_text(
          f"package main\nfunc f() {opens}x := 1\n_ = x\n{closes}",
          encoding="utf-8",
      )
      (c_dir / "deep.c").write_text(
          f"void f() {opens}int x = 1;\n{closes}",
          encoding="utf-8",
      )
      go_stats = telemetry.analyze_directory(go_dir, is_go=True)
      legacy_stats = telemetry.analyze_directory(c_dir, is_go=False)
      self.assertEqual(go_stats["max_nesting_depth"], 15)
      self.assertEqual(
          go_stats["max_nesting_depth"], legacy_stats["max_nesting_depth"]
      )


class TestTelemetryCommands(unittest.TestCase):
  """Tests for telemetry CLI state transitions."""

  def _init_file(self, tpath: pathlib.Path) -> None:
    telemetry.main([
        "init",
        "--telemetry",
        str(tpath),
        "--project-name",
        "demo",
        "--legacy-lang",
        "Python",
    ])

  def test_log_test_run_keeps_latest_iteration_in_after_census(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = pathlib.Path(d) / "telemetry.json"
      self._init_file(tpath)

      telemetry.main([
          "log-test-run",
          "--telemetry",
          str(tpath),
          "--iteration",
          "1",
          "--total",
          "10",
          "--passed",
          "7",
          "--failed",
          "3",
          "--coverage-pct",
          "70.0",
          "--lint-warnings",
          "3",
          "--race-failures",
          "1",
          "--failures-summary",
          "3 failed",
          "--fix-applied",
          "fixed",
      ])
      telemetry.main([
          "log-test-run",
          "--telemetry",
          str(tpath),
          "--iteration",
          "2",
          "--total",
          "10",
          "--passed",
          "10",
          "--failed",
          "0",
          "--coverage-pct",
          "92.0",
          "--lint-warnings",
          "0",
          "--race-failures",
          "0",
          "--failures-summary",
          "none",
          "--fix-applied",
          "none",
      ])
      # Re-log iteration 1 out of order; census.after should remain synced to iteration 2.
      telemetry.main([
          "log-test-run",
          "--telemetry",
          str(tpath),
          "--iteration",
          "1",
          "--total",
          "10",
          "--passed",
          "8",
          "--failed",
          "2",
          "--coverage-pct",
          "75.0",
          "--lint-warnings",
          "2",
          "--race-failures",
          "1",
          "--failures-summary",
          "2 failed",
          "--fix-applied",
          "fixed",
      ])

      data = json.loads(tpath.read_text(encoding="utf-8"))
      after = data["census"]["after"]
      self.assertEqual(after["coverage_pct"], 92.0)
      self.assertEqual(after["lint_warnings"], 0)
      self.assertEqual(after["race_failures"], 0)

  def test_render_infographic_closes_active_bucket(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      tpath = root / "telemetry.json"
      out_html = root / "report.html"
      self._init_file(tpath)
      telemetry.main([
          "start-bucket",
          "--telemetry",
          str(tpath),
          "--bucket",
          "discovery",
      ])
      rc = telemetry.main([
          "render-infographic",
          "--telemetry",
          str(tpath),
          "--out",
          str(out_html),
      ])
      self.assertEqual(rc, 0)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      self.assertIsNone(data["_active_bucket"])
      html = out_html.read_text(encoding="utf-8")
      self.assertIn('"project_name": "demo"', html)

  def test_scorecard_hygiene_and_simplicity_are_symmetric(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = pathlib.Path(d) / "telemetry.json"
      self._init_file(tpath)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      for phase in ("before", "after"):
        data["census"][phase].update({
            "scanned": True,
            "comment_pct": 15.0,
            "files_under_400_pct": 100.0,
            "max_nesting_depth": 2,
            "avg_fn_loc": 20,
        })
      telemetry.compute_derived_metrics(data)
      by_id = {item["id"]: item for item in data["scorecard"]}
      self.assertEqual(
          by_id["hygiene"]["before_score"], by_id["hygiene"]["after_score"]
      )
      self.assertEqual(
          by_id["simplicity"]["before_score"],
          by_id["simplicity"]["after_score"],
      )


  def _scorecard(self, mutate) -> dict:
    with tempfile.TemporaryDirectory() as d:
      tpath = pathlib.Path(d) / "telemetry.json"
      self._init_file(tpath)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      mutate(data)
      telemetry.compute_derived_metrics(data)
      return {item["id"]: item for item in data["scorecard"]}

  def test_quality_score_penalizes_remaining_test_failures(self) -> None:
    def mutate(data: dict) -> None:
      data["census"]["after"].update(
          {"coverage_pct": 100.0, "lint_warnings": 0, "race_failures": 0}
      )
      data["test_iterations"] = [
          {"iteration": 5, "total": 10, "passed": 8, "failed": 2}
      ]
    quality = self._scorecard(mutate)["quality"]
    self.assertLess(quality["after_score"], 60)
    self.assertIn("2 Failed", quality["delta_badge"])

  def test_parity_with_zero_seeds_reports_not_measured(self) -> None:
    def mutate(data: dict) -> None:
      data["parity_iterations"] = [
          {"iteration": 1, "seeds_tested": 0, "seeds_passed": 0}
      ]
    parity = self._scorecard(mutate)["parity"]
    self.assertIsNone(parity["after_score"])
    self.assertIn("Not measured", parity["after_label"])


class TestReviewRegressions(unittest.TestCase):
  """Regressions found by external review rounds."""

  def _scan(self, files: dict, is_go: bool) -> dict:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      for name, body in files.items():
        (root / name).write_text(body, encoding="utf-8")
      return telemetry.analyze_directory(root, is_go=is_go)

  def _ledger(self, d: str) -> pathlib.Path:
    tpath = pathlib.Path(d) / "telemetry.json"
    telemetry.main(["init", "--telemetry", str(tpath), "--project-name",
                    "demo", "--legacy-lang", "Python"])
    return tpath

  def test_go_unspaced_grouped_import_counts_unsafe(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport(\n\t"unsafe"\n)\n'
                        "func f() { _ = unsafe.Sizeof(0) }\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_go_single_line_grouped_import_counts_unsafe_and_cgo(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport ("unsafe")\n'
                        "func f() { _ = unsafe.Sizeof(0) }\n",
                        "b.go": 'package main\nimport ("C")\n'
                        "func g() { fmt.Println(1) }\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_go_c_string_literal_outside_import_is_not_cgo(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport "fmt"\nfunc f() {\n'
                        '\tfmt.Println(\n\t\t"C")\n}\n'}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 0)
    self.assertTrue(stats["unsafe_free"])

  def test_legacy_control_flow_is_not_a_function(self) -> None:
    stats = self._scan({"a.c": "void f(int x) {\n  if (x == 1) {\n  }\n"
                        "  else if (x == 2) {\n  }\n"
                        "  while (x) {\n  }\n}\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 8)

  def test_ts_escaped_backtick_single_line_hides_inner_hazard(self) -> None:
    stats = self._scan({"a.ts": "const s = `a \\` eval(x) b`;\n"}, is_go=False)
    self.assertEqual(stats["hazards_count"], 0)

  def test_latest_test_run_without_measurements_clears_census(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      base = ["log-test-run", "--telemetry", str(tpath), "--total", "1",
              "--passed", "1", "--failed", "0", "--failures-summary", "none",
              "--fix-applied", "none"]
      telemetry.main([*base, "--iteration", "1", "--coverage-pct", "99",
                      "--lint-warnings", "0", "--race-failures", "0"])
      telemetry.main([*base, "--iteration", "2"])
      after = json.loads(tpath.read_text())["census"]["after"]
      self.assertIsNone(after["coverage_pct"])
      self.assertIsNone(after["lint_warnings"])
      self.assertIsNone(after["race_failures"])

  def test_non_finite_benchmark_is_rejected(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      base = ["log-benchmark", "--telemetry", str(tpath)]
      self.assertEqual(telemetry.main([*base, "--stage", "legacy_baseline",
                                       "--wall-time-ms", "20",
                                       "--peak-rss-mb", "10"]), 0)
      for wall, rss in (("inf", "10"), ("nan", "10"), ("0", "10"),
                        ("10", "inf"), ("10", "-1")):
        self.assertEqual(telemetry.main([*base, "--stage", "pgo",
                                         "--wall-time-ms", wall,
                                         "--peak-rss-mb", rss]), 1)
      out = pathlib.Path(d) / "r.html"
      self.assertEqual(telemetry.main(["render-infographic", "--telemetry",
                                       str(tpath), "--out", str(out)]), 0)

  def test_render_refuses_out_path_equal_to_telemetry(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      self.assertEqual(telemetry.main(["render-infographic", "--telemetry",
                                       str(tpath), "--out", str(tpath)]), 1)
      self.assertIsInstance(json.loads(tpath.read_text()), dict)

  def test_measured_time_is_not_inflated_by_per_bucket_rounding(self) -> None:
    data = {"_bucket_seconds": {k: 10.0 for k in telemetry.BUCKET_META}}
    telemetry.compute_derived_metrics(data)
    self.assertEqual(data["roi"]["total_ai_minutes"], 1)
    total = sum(b["minutes"] for b in data["time_buckets"])
    self.assertAlmostEqual(total, 1.0, places=2)
    self.assertEqual(data["roi"]["active_buckets_count"], len(telemetry.BUCKET_META))

  def test_slowdown_label_uses_unrounded_ratio(self) -> None:
    for final_ms, label in ((30.0, "3.00x Slower"), (2500.0, "250.00x Slower")):
      data = {"benchmarks": [
          {"stage": "legacy_baseline", "wall_time_ms": 10.0, "peak_rss_mb": 1.0},
          {"stage": "pgo", "wall_time_ms": final_ms, "peak_rss_mb": 1.0}]}
      telemetry.compute_derived_metrics(data)
      speed = {i["id"]: i for i in data["scorecard"]}["speed"]
      self.assertEqual(speed["delta_badge"], label)

  def test_spotlight_directory_path_is_a_cli_error(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      rc = telemetry.main(["log-spotlight", "--telemetry", str(tpath),
                           "--explanation", "x", "--legacy-file", "a",
                           "--go-file", "b", "--legacy-code-file", d])
      self.assertEqual(rc, 1)

  def test_rendered_payload_cannot_open_script_markup(self) -> None:
    tpl = pathlib.Path(telemetry.__file__).parent.parent / "references" / "infographic_template.html"
    snippet = "<!-- <script> </script>"
    html = telemetry.render_infographic_from_template(
        tpl, {"spotlight": {"legacy_code": snippet}})
    self.assertEqual(html.count("</script>"),
                     tpl.read_text(encoding="utf-8").count("</script>"))
    start = html.index("const RAW_INJECTED = ") + len("const RAW_INJECTED = ")
    payload, _ = json.JSONDecoder().raw_decode(html[start:])
    self.assertEqual(payload["spotlight"]["legacy_code"], snippet)

  def test_go_code_around_block_comment_is_scanned(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport "unsafe"\n'
                        "func f() {\n"
                        "\t/* note */ _ = unsafe.Sizeof(0)\n"
                        "\t/* multi\n"
                        "\t line */ _ = unsafe.Sizeof(1)\n"
                        "\t_ = 1 /* open\n"
                        "\t unsafe.Sizeof(2) */\n"
                        "}\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_python_mid_line_triple_quote_does_not_swallow_file(self) -> None:
    stats = self._scan({"a.py": 'SQL = """\nSELECT 1\n"""\n\n'
                        "def run(x):\n    return eval(x)\n"}, is_go=False)
    self.assertEqual(stats["hazards_count"], 1)
    self.assertEqual(stats["comment_loc"], 0)
    self.assertEqual(stats["code_loc"], 5)

  def test_scan_of_unreadable_file_is_an_error(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      f = pathlib.Path(d) / "a.py"
      f.write_text("x = 1\n", encoding="utf-8")
      f.chmod(0)
      try:
        try:
          f.read_text()
          self.skipTest("running with permission to read mode-0 files")
        except PermissionError:
          pass
        with self.assertRaises(telemetry.TelemetryError):
          telemetry.analyze_directory(pathlib.Path(d), is_go=False)
      finally:
        f.chmod(0o644)

  def test_scan_codebase_of_regular_file_is_an_error(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      src = pathlib.Path(d) / "main.py"
      src.write_text("x = 1\n", encoding="utf-8")
      rc = telemetry.main(["scan-codebase", "--telemetry", str(tpath),
                           "--phase", "before", "--dir", str(src)])
      self.assertEqual(rc, 1)

  def test_non_finite_or_out_of_range_cli_numbers_are_rejected(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      src = pathlib.Path(d) / "src"
      src.mkdir()
      (src / "a.go").write_text("package main\n", encoding="utf-8")
      for minutes in ("inf", "nan", "-1"):
        self.assertEqual(telemetry.main(
            ["end-bucket", "--telemetry", str(tpath), "--bucket",
             next(iter(telemetry.BUCKET_META)), "--minutes", minutes]), 1)
      run = ["log-test-run", "--telemetry", str(tpath), "--iteration", "1",
             "--total", "1", "--passed", "1", "--failed", "0",
             "--failures-summary", "none", "--fix-applied", "none"]
      scan = ["scan-codebase", "--telemetry", str(tpath), "--phase", "after",
              "--dir", str(src)]
      for cov in ("nan", "inf", "-1", "100.5"):
        self.assertEqual(telemetry.main([*run, "--coverage-pct", cov]), 1)
        self.assertEqual(telemetry.main([*scan, "--coverage-pct", cov]), 1)
      out = pathlib.Path(d) / "r.html"
      self.assertEqual(telemetry.main(["render-infographic", "--telemetry",
                                       str(tpath), "--out", str(out)]), 0)

  def test_sub_hundredth_ms_benchmarks_keep_speedup(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      base = ["log-benchmark", "--telemetry", str(tpath), "--peak-rss-mb", "1"]
      telemetry.main([*base, "--stage", "legacy_baseline", "--wall-time-ms", "0.004"])
      telemetry.main([*base, "--stage", "pgo", "--wall-time-ms", "0.002"])
      data = json.loads(tpath.read_text())
      self.assertEqual(data["benchmarks"][-1]["speedup"], 2.0)
      telemetry.compute_derived_metrics(data)
      speed = {i["id"]: i for i in data["scorecard"]}["speed"]
      self.assertEqual(speed["delta_badge"], "2.00x Faster")
      self.assertIn("0.002 ms", speed["after_label"])

  def test_scorecard_after_never_trails_before_on_gains(self) -> None:
    for (base_ms, base_mb), (final_ms, final_mb) in (
        ((140.0, 100.0), (100.0, 80.0)),
        ((100.0, 100.0), (100.0, 100.0)),
        ((100.0, 100.0), (200.0, 150.0))):
      data = {"benchmarks": [
          {"stage": "legacy_baseline", "wall_time_ms": base_ms, "peak_rss_mb": base_mb},
          {"stage": "pgo", "wall_time_ms": final_ms, "peak_rss_mb": final_mb}]}
      telemetry.compute_derived_metrics(data)
      by_id = {i["id"]: i for i in data["scorecard"]}
      for key, gain in (("speed", base_ms - final_ms), ("memory", base_mb - final_mb)):
        before, after = by_id[key]["before_score"], by_id[key]["after_score"]
        if gain > 0:
          self.assertGreater(after, before, key)
        elif gain == 0:
          self.assertEqual(after, before, key)
        else:
          self.assertLess(after, before, key)

  def test_template_without_single_marker_is_refused(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      out = pathlib.Path(d) / "r.html"
      marker = '"__TELEMETRY_JSON_PLACEHOLDER__"'
      for body in ("<html></html>", f"<script>{marker};{marker}</script>"):
        tpl = pathlib.Path(d) / "tpl.html"
        tpl.write_text(body, encoding="utf-8")
        before = tpath.read_text()
        rc = telemetry.main(["render-infographic", "--telemetry", str(tpath),
                             "--out", str(out), "--template", str(tpl)])
        self.assertEqual(rc, 1)
        self.assertFalse(out.exists())
        self.assertEqual(tpath.read_text(), before)

  def test_failed_ledger_write_keeps_previous_file(self) -> None:
    from unittest import mock
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      before = tpath.read_bytes()
      with mock.patch.object(telemetry.os, "replace",
                             side_effect=OSError("disk full")):
        rc = telemetry.main(["set-story", "--telemetry", str(tpath),
                             "--headline", "x"])
      self.assertEqual(rc, 1)
      self.assertEqual(tpath.read_bytes(), before)
      self.assertEqual(sorted(p.name for p in pathlib.Path(d).iterdir()),
                       ["telemetry.json"])

  def test_block_comment_opener_inside_raw_string_is_data(self) -> None:
    go = self._scan({"a.go": 'package main\nimport "unsafe"\n'
                     "var help = `SQL hints /*\nSome content\n`\n"
                     "func f() { _ = unsafe.Sizeof(0) }\n"}, is_go=True)
    self.assertEqual(go["unsafe_usages"], 1)
    ts = self._scan({"a.ts": "const sql = `/* query\nSELECT 1 */`;\n"
                     "const x = eval(y);\n"}, is_go=False)
    self.assertEqual(ts["hazards_count"], 1)

  def test_python_open_triple_quote_text_is_not_scanned(self) -> None:
    stats = self._scan({"a.py": 'SQL = """SELECT eval(x)\nFROM t\n"""\n'},
                       is_go=False)
    self.assertEqual(stats["hazards_count"], 0)

  def test_impossible_run_counts_are_rejected(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      run = ["log-test-run", "--telemetry", str(tpath), "--iteration", "1",
             "--failures-summary", "none", "--fix-applied", "none"]
      for total, passed, failed in (("1", "2", "0"), ("2", "1", "-1"),
                                    ("1", "1", "1"), ("-1", "0", "0")):
        self.assertEqual(telemetry.main([*run, "--total", total, "--passed",
                                         passed, "--failed", failed]), 1)
      par = ["log-parity-run", "--telemetry", str(tpath), "--iteration", "1",
             "--max-abs-error", "0", "--divergence-cause", "none",
             "--fix-applied", "none"]
      for tested, passed in (("10", "12"), ("-1", "0"), ("1", "-1")):
        self.assertEqual(telemetry.main([*par, "--seeds-tested", tested,
                                         "--seeds-passed", passed]), 1)
      data = json.loads(tpath.read_text())
      self.assertEqual(data.get("test_iterations", []), [])
      self.assertEqual(data.get("parity_iterations", []), [])

  def test_small_slowdown_is_not_labeled_faster(self) -> None:
    for final_ms, word in ((100.1, "Slower"), (99.9, "Faster")):
      data = {"benchmarks": [
          {"stage": "legacy_baseline", "wall_time_ms": 100.0, "peak_rss_mb": 1.0},
          {"stage": "pgo", "wall_time_ms": final_ms, "peak_rss_mb": 1.0}]}
      telemetry.compute_derived_metrics(data)
      speed = {i["id"]: i for i in data["scorecard"]}["speed"]
      self.assertIn(word, speed["delta_badge"])
      # Integer scores may tie on a 0.1% change, but never invert.
      if word == "Slower":
        self.assertLessEqual(speed["after_score"], speed["before_score"])
      else:
        self.assertGreaterEqual(speed["after_score"], speed["before_score"])
    data = {"benchmarks": [
        {"stage": "legacy_baseline", "wall_time_ms": 100.0, "peak_rss_mb": 1.0},
        {"stage": "pgo", "wall_time_ms": 100.0, "peak_rss_mb": 1.0}]}
    telemetry.compute_derived_metrics(data)
    speed = {i["id"]: i for i in data["scorecard"]}["speed"]
    self.assertNotIn("Faster", speed["delta_badge"])
    self.assertNotIn("Slower", speed["delta_badge"])
    memory = {i["id"]: i for i in data["scorecard"]}["memory"]
    self.assertEqual(memory["delta_badge"], "No Change")

  def test_function_size_ignores_top_level_code(self) -> None:
    body = "package main\n" + "".join(f"var v{i} = {i}\n" for i in range(50))
    stats = self._scan({"a.go": body + "func main() {}\n"}, is_go=True)
    self.assertEqual(stats["avg_fn_loc"], 1)
    stats = self._scan({"a.go": "package main\nvar a = 1\n"}, is_go=True)
    self.assertIsNone(stats["avg_fn_loc"])
    stats = self._scan({"a.py": "X = 1\n\ndef f(a):\n    b = a\n"
                        "    return b\n\nY = 2\nZ = 3\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 3)

  def test_render_refuses_out_hard_linked_to_telemetry(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      out = pathlib.Path(d) / "report.html"
      import os
      os.link(tpath, out)
      self.assertEqual(telemetry.main(["render-infographic", "--telemetry",
                                       str(tpath), "--out", str(out)]), 1)
      self.assertIsInstance(json.loads(tpath.read_text()), dict)

  def test_go_import_whitespace_and_raw_path_count_unsafe(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport\t"unsafe"\n'
                        "func f() { _ = unsafe.Sizeof(0) }\n",
                        "b.go": "package main\nimport `unsafe`\n"
                        "func g() { _ = unsafe.Sizeof(0) }\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_render_refuses_out_equal_to_template(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      tpl = pathlib.Path(d) / "custom.html"
      src = pathlib.Path(telemetry.__file__).parent.parent / "references" / "infographic_template.html"
      tpl.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
      before = tpl.read_text(encoding="utf-8")
      rc = telemetry.main(["render-infographic", "--telemetry", str(tpath),
                           "--template", str(tpl), "--out", str(tpl)])
      self.assertEqual(rc, 1)
      self.assertEqual(tpl.read_text(encoding="utf-8"), before)

  def test_negative_lint_and_race_counts_are_rejected(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      src = pathlib.Path(d) / "src"
      src.mkdir()
      (src / "a.go").write_text("package main\n", encoding="utf-8")
      run = ["log-test-run", "--telemetry", str(tpath), "--iteration", "1",
             "--total", "1", "--passed", "1", "--failed", "0",
             "--failures-summary", "none", "--fix-applied", "none"]
      scan = ["scan-codebase", "--telemetry", str(tpath), "--phase", "after",
              "--dir", str(src)]
      for flags in (["--lint-warnings", "-1"], ["--race-failures", "-1"]):
        self.assertEqual(telemetry.main([*run, *flags]), 1)
        self.assertEqual(telemetry.main([*scan, *flags]), 1)

  def test_block_comment_after_closing_backtick_is_comment(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport "unsafe"\nfunc f() {\n'
                        "\ts := `line1\nline2` /* comment\n"
                        "\t_ = unsafe.Pointer(nil)\n*/\n\t_ = s\n}\n"},
                       is_go=True)
    self.assertEqual(stats["unsafe_usages"], 0)

  def test_python_multiline_signature_keeps_body_in_function(self) -> None:
    stats = self._scan({"a.py": "def f(\n    x: int,\n) -> int:\n"
                        "    y = x\n    return y\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 5)

  def test_multiline_braced_signature_keeps_body_in_function(self) -> None:
    go = self._scan({"a.go": "package main\nfunc wait(done chan struct{},\n"
                     "\tn int) {\n\t<-done\n\t_ = n\n}\n"}, is_go=True)
    self.assertEqual(go["avg_fn_loc"], 5)
    ts = self._scan({"a.ts": 'export function greet(name = "world",\n'
                     "  n = 1) {\n  return name;\n}\n"}, is_go=False)
    self.assertEqual(ts["avg_fn_loc"], 4)

  def test_python_single_line_triple_quote_hides_inner_text(self) -> None:
    stats = self._scan({"a.py": 'x = """say "eval(y)" ok"""\n'}, is_go=False)
    self.assertEqual(stats["hazards_count"], 0)

  def test_zero_seed_parity_is_not_verified(self) -> None:
    data = {"parity_iterations": [
        {"iteration": 1, "seeds_tested": 0, "seeds_passed": 0}]}
    telemetry.compute_derived_metrics(data)
    parity = {i["id"]: i for i in data["scorecard"]}["parity"]
    self.assertIsNone(parity["after_score"])
    self.assertNotIn("Verified", parity["delta_badge"])
    self.assertNotIn("verified", parity["explanation"])

  def test_unsafe_selector_split_by_block_comment_counts(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport "unsafe"\n'
                        "var n = unsafe. /* bytes */ Sizeof(0)\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_update_through_symlink_updates_target_ledger(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      link = pathlib.Path(d) / "latest.json"
      link.symlink_to(tpath)
      rc = telemetry.main(["set-story", "--telemetry", str(link),
                           "--headline", "via-link"])
      self.assertEqual(rc, 0)
      self.assertTrue(link.is_symlink())
      self.assertIn("via-link", tpath.read_text(encoding="utf-8"))

  def test_typescript_module_suffixes_are_scanned(self) -> None:
    for name in ("main.mts", "main.cts"):
      stats = self._scan({name: "export const f = (x) => eval(x);\n"},
                         is_go=False)
      self.assertTrue(stats["scanned"], name)
      self.assertEqual(stats["hazards_count"], 1, name)

  def test_go_struct_parameter_braces_keep_function_open(self) -> None:
    stats = self._scan({"a.go": "package main\nfunc f(\n  a struct {\n"
                        "    value int\n  },\n) {\n  _ = a\n}\n"},
                       is_go=True)
    self.assertEqual(stats["avg_fn_loc"], 7)

  def test_example_output_inside_raw_string_is_not_verified(self) -> None:
    stats = self._scan({"a_test.go": "package main\nfunc Example() {\n"
                        "\t_ = `\n// Output: ignored\n`\n}\n"}, is_go=True)
    self.assertEqual(stats["doc_tests"], 0)

  def test_quoted_triple_quotes_do_not_hide_code(self) -> None:
    stats = self._scan({"a.py": "if s.startswith('\"\"\"') and eval(x)"
                        " and s.endswith('\"\"\"'):\n    pass\n"},
                       is_go=False)
    self.assertEqual(stats["hazards_count"], 1)

  def test_closing_triple_quote_at_column_zero_keeps_function(self) -> None:
    stats = self._scan({"a.py": 'def query():\n    sql = """\nSELECT *\n'
                        'FROM items\n""".strip()\n    a = 1\n    b = 2\n'
                        "    c = 3\n    return sql\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 9)

  def test_go_import_without_space_counts_unsafe(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport"unsafe"\n'
                        "var _ = unsafe.Sizeof(0)\n",
                        "b.go": 'package main\nimport (."unsafe")\n'}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_failed_ledger_save_keeps_previous_report(self) -> None:
    from unittest import mock
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      out = pathlib.Path(d) / "report.html"
      out.write_text("old report", encoding="utf-8")
      with mock.patch.object(telemetry, "save_telemetry",
                             side_effect=telemetry.TelemetryError("disk")):
        rc = telemetry.main(["render-infographic", "--telemetry", str(tpath),
                             "--out", str(out)])
      self.assertEqual(rc, 1)
      self.assertEqual(out.read_text(encoding="utf-8"), "old report")
      self.assertEqual(sorted(p.name for p in pathlib.Path(d).iterdir()),
                       ["report.html", "telemetry.json"])

  def test_partial_parity_is_not_described_as_verified(self) -> None:
    data = {"parity_iterations": [
        {"iteration": 1, "seeds_tested": 100, "seeds_passed": 96}]}
    telemetry.compute_derived_metrics(data)
    parity = {i["id"]: i for i in data["scorecard"]}["parity"]
    self.assertNotIn("verified", parity["explanation"].lower())
    self.assertIn("96 of 100", parity["explanation"])
    self.assertIn("Matched", parity["delta_badge"])

  def test_example_output_inside_block_comment_is_not_verified(self) -> None:
    stats = self._scan({"a_test.go": "package main\nfunc Example() {\n"
                        "\t/*\n// Output: fake\n*/\n}\n"}, is_go=True)
    self.assertEqual(stats["doc_tests"], 0)

  def test_fixed_form_fortran_comment_cards_are_comments(self) -> None:
    stats = self._scan({"a.f": "C comment card\n* another\n"
                        "      PROGRAM P\n      END\n"}, is_go=False)
    self.assertEqual(stats["code_loc"], 2)
    self.assertEqual(stats["comment_loc"], 2)

  def test_multiline_signature_with_inline_body_closes(self) -> None:
    stats = self._scan({"a.go": "package main\nfunc add(\n  a int,\n"
                        "  b int,\n) int { return a + b }\nvar x1 = 1\n"
                        "var x2 = 2\nvar x3 = 3\nvar x4 = 4\nvar x5 = 5\n"},
                       is_go=True)
    self.assertEqual(stats["avg_fn_loc"], 4)

  def test_written_files_keep_umask_permissions(self) -> None:
    mask = os.umask(0o022)
    try:
      with tempfile.TemporaryDirectory() as d:
        tpath = self._ledger(d)
        out = pathlib.Path(d) / "report.html"
        telemetry.main(["render-infographic", "--telemetry", str(tpath),
                        "--out", str(out)])
        self.assertEqual(tpath.stat().st_mode & 0o777, 0o644)
        self.assertEqual(out.stat().st_mode & 0o777, 0o644)
    finally:
      os.umask(mask)

  def test_unsafe_selector_split_across_lines_counts(self) -> None:
    stats = self._scan({"a.go": 'package main\nimport "unsafe"\n'
                        "func f() { _ = unsafe.\nPointer(nil) }\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_directory_out_fails_without_completing_ledger(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      data["census"]["after"]["scanned"] = True
      tpath.write_text(json.dumps(data), encoding="utf-8")
      before = tpath.read_bytes()
      outdir = pathlib.Path(d) / "out"
      outdir.mkdir()
      rc = telemetry.main(["render-infographic", "--telemetry", str(tpath),
                           "--out", str(outdir), "--complete"])
      self.assertEqual(rc, 1)
      self.assertEqual(tpath.read_bytes(), before)

  def test_failed_publish_restores_ledger(self) -> None:
    from unittest import mock
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      before = tpath.read_bytes()
      out = pathlib.Path(d) / "report.html"
      real_replace = os.replace
      def flaky(src, dst):
        if str(dst) == str(out):
          raise OSError("publish failed")
        return real_replace(src, dst)
      with mock.patch.object(telemetry.os, "replace", side_effect=flaky):
        rc = telemetry.main(["render-infographic", "--telemetry", str(tpath),
                             "--out", str(out)])
      self.assertEqual(rc, 1)
      self.assertEqual(tpath.read_bytes(), before)
      self.assertFalse(out.exists())

  def test_discard_active_drops_stale_interval(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      data["_active_bucket"] = {"name": "rewrite", "started_at": 0.0}
      tpath.write_text(json.dumps(data), encoding="utf-8")
      rc = telemetry.main(["start-bucket", "--telemetry", str(tpath),
                           "--bucket", "discovery", "--discard-active"])
      self.assertEqual(rc, 0)
      data = json.loads(tpath.read_text(encoding="utf-8"))
      self.assertEqual(data.get("_bucket_seconds", {}).get("rewrite", 0.0), 0.0)
      self.assertEqual(data["_active_bucket"]["name"], "discovery")

  def test_non_utf8_ledger_and_template_are_reported(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      tpath = self._ledger(d)
      tpl = pathlib.Path(d) / "tpl.html"
      tpl.write_bytes("__TELEMETRY_JSON_PLACEHOLDER__ é".encode("utf-16"))
      self.assertEqual(telemetry.main(
          ["render-infographic", "--telemetry", str(tpath), "--template",
           str(tpl), "--out", str(pathlib.Path(d) / "r.html")]), 1)
      tpath.write_bytes(tpath.read_text(encoding="utf-8").encode("utf-16"))
      self.assertEqual(telemetry.main(
          ["start-bucket", "--telemetry", str(tpath), "--bucket",
           "discovery"]), 1)

  def test_lowercase_example_suffix_is_not_an_example(self) -> None:
    stats = self._scan({"a_test.go": "package main\nfunc Examplehelper() {\n"
                        "\t// Output:\n}\nfunc Example_ok() {\n"
                        "\t// Output:\n}\n"}, is_go=True)
    self.assertEqual(stats["doc_tests"], 1)

  def test_unspaced_dot_import_counts_unsafe(self) -> None:
    stats = self._scan({"a.go": 'package p\nimport."unsafe"\n'
                        "var _ = Sizeof(0)\n"}, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_zero_baseline_rss_has_no_relative_change(self) -> None:
    data = {"benchmarks": [
        {"stage": "legacy_baseline", "wall_time_ms": 10.0, "peak_rss_mb": 0.0},
        {"stage": "pgo", "wall_time_ms": 5.0, "peak_rss_mb": 20.0}]}
    telemetry.compute_derived_metrics(data)
    mem = {i["id"]: i for i in data["scorecard"]}["memory"]
    self.assertIsNone(mem["after_score"])
    self.assertNotIn("%", mem["delta_badge"])

  def test_escaped_triple_quote_does_not_close_python_string(self) -> None:
    stats = self._scan({"a.py": 'doc = """text\\"""\neval(1)\n"""\n'},
                       is_go=False)
    self.assertEqual(stats["hazards_count"], 0)

  def test_output_marker_must_be_final_comment_group(self) -> None:
    stats = self._scan({"a_test.go": "package main\nfunc Example() {\n"
                        "\t// Output: 1\n\tf()\n\n\t// trailing note\n}\n"
                        "func Example_ok() {\n\tf()\n\t// Output:\n\t// 1\n}\n"},
                       is_go=True)
    self.assertEqual(stats["doc_tests"], 1)

  def test_nested_functions_count_their_own_length(self) -> None:
    stats = self._scan({"a.py": "def outer():\n    def inner():\n"
                        "        return 1\n    return inner\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 3)

  def test_go_package_named_build_is_scanned(self) -> None:
    stats = self._scan({"a.go": "package main\n"}, is_go=True)
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "internal" / "build").mkdir(parents=True)
      (root / "internal" / "build" / "f.go").write_text(
          'package build\nimport "unsafe"\nvar _ = unsafe.Sizeof(0)\n',
          encoding="utf-8")
      stats = telemetry.analyze_directory(root, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 1)

  def test_escaped_and_semicolon_unsafe_imports_count(self) -> None:
    stats = self._scan({
        "a.go": 'package p\nimport "\\x75nsafe"\nvar _ = unsafe.Sizeof(0)\n',
        "b.go": 'package p\nimport "unsafe";\nvar _ = unsafe.Sizeof(0)\n',
    }, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_unmeasured_race_gets_no_quality_grade(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      data = json.loads(self._ledger(d).read_text(encoding="utf-8"))
    data["census"]["after"].update(
        {"coverage_pct": 100.0, "lint_warnings": 0, "race_failures": None})
    telemetry.compute_derived_metrics(data)
    quality = {i["id"]: i for i in data["scorecard"]}["quality"]
    self.assertIsNone(quality["after_score"])
    self.assertIn("Race not run", quality["delta_badge"])

  def test_one_line_function_with_call_closes(self) -> None:
    stats = self._scan({"a.go": 'package main\nfunc f() { println("ok") }\n'
                        "var a = 1\nvar b = 2\n"}, is_go=True)
    self.assertEqual(stats["avg_fn_loc"], 1)

  def test_example_output_rules_follow_final_comment_group(self) -> None:
    trailing = self._scan({"a_test.go": "package main\n"
                           "func Example_a() {\n\tf() // Output: ok\n}\n"},
                          is_go=True)
    self.assertEqual(trailing["doc_tests"], 1)
    block_after = self._scan({"a_test.go": "package main\n"
                              "func Example_b() {\n\tf()\n\t// Output: 1\n"
                              "\n\t/* trailing note */\n}\n"}, is_go=True)
    self.assertEqual(block_after["doc_tests"], 0)
    # Adjacent comments form one group, and block comments can hold output.
    grouped = self._scan({"a_test.go": "package main\n"
                          "func Example_c() {\n\tf()\n\t// Output: 1\n"
                          "\t/* 2 */\n}\n"
                          "func Example_d() {\n\tf()\n\t/* Output: ok */\n}\n"},
                         is_go=True)
    self.assertEqual(grouped["doc_tests"], 2)

  def test_non_ledger_json_is_not_mutated(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      pkg = pathlib.Path(d) / "package.json"
      pkg.write_text('{"name": "demo", "version": "1.0.0"}', encoding="utf-8")
      before = pkg.read_bytes()
      rc = telemetry.main(["start-bucket", "--telemetry", str(pkg),
                           "--bucket", "discovery"])
      self.assertEqual(rc, 1)
      self.assertEqual(pkg.read_bytes(), before)

  def test_unsafe_use_after_same_line_import_counts(self) -> None:
    stats = self._scan({
        "a.go": 'package p\nimport "unsafe"; var _ = unsafe.Sizeof(0)\n',
        "b.go": 'package p\nimport ("unsafe"); var _ = unsafe.Sizeof(0)\n',
    }, is_go=True)
    self.assertEqual(stats["unsafe_usages"], 2)

  def test_ts_template_interpolation_is_code(self) -> None:
    stats = self._scan({"a.ts": "declare const value: unknown;\n"
                        "const m = `Value: ${value as any}`;\n"
                        "const n = `as any ${'x'}`;\n"}, is_go=False)
    self.assertEqual(stats["hazards_count"], 1)

  def test_parenless_arrow_function_closes(self) -> None:
    stats = self._scan({"a.ts": "export const inc = x => x + 1;\n"
                        "const a = 3;\nconst b = 5;\n"}, is_go=False)
    self.assertEqual(stats["avg_fn_loc"], 1)

  def test_cpp_digit_separators_are_not_strings(self) -> None:
    stats = self._scan({"a.cpp": "int a = 1'000; void *p = malloc(a);"
                        " int b = 2'000;\n"}, is_go=False)
    self.assertEqual(stats["hazards_count"], 1)

if __name__ == "__main__":
  unittest.main()
