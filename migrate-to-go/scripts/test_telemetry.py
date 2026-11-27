#!/usr/bin/env python3
"""Regression tests for migrate-to-go telemetry.py."""

import json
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
      # 7 code lines / 2 functions -> avg_fn_loc == 4
      self.assertEqual(stats["avg_fn_loc"], 4)

  def test_go_multiline_raw_string_skips_inner_unsafe(self) -> None:
    with tempfile.TemporaryDirectory() as d:
      root = pathlib.Path(d)
      (root / "main.go").write_text(
          "package main\n"
          "func f() string {\n"
          "\ts := `http://example.com\n"
          "unsafe.Pointer(nil)\n"
          "`\n"
          "\treturn s\n"
          "}\n",
          encoding="utf-8",
      )
      stats = telemetry.analyze_directory(root, is_go=True)
      self.assertEqual(stats["unsafe_usages"], 0)
      self.assertTrue(stats["unsafe_free"])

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


if __name__ == "__main__":
  unittest.main()
