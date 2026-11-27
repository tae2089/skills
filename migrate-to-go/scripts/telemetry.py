#!/usr/bin/env python3
"""Telemetry & Executive Infographic Generator for the migrate-to-go Skill.

Adapted from google/skills `skills/developers/migrate-to-rust/scripts/telemetry.py`
(Apache-2.0). Modified for Go targets: Go census, lint/race metrics, unsafe/cgo
audit, runnable Example counts, and Go PGO benchmark stages.

Tracks real wall-clock time across migration task buckets, performs automated
Before/After codebase censuses (LOC, modularity, comment/doc density, cognitive
complexity, legacy memory/state hazards vs. Go unsafe/cgo usages), logs test/parity
self-healing iterations and PGO benchmark staircases, computes the 8-dimension
Executive Scorecard from measured values, and renders a self-contained HTML
infographic from references/infographic_template.html.
"""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import sys
import time

BUCKET_META = {
    "discovery": ("Discovery & Baseline Capture", "bg-sky-400"),
    "blueprint": ("Deep Audit & 6-Section Blueprint", "bg-indigo-400"),
    "rewrite": ("Idiomatic Go Rewrite & Modularization", "bg-emerald-400"),
    "test_heal": ("Test Generation & Self-Healing Loop", "bg-amber-400"),
    "parity": ("A/B Differential Parity Verification", "bg-cyan-400"),
    "pgo_bench": ("pprof Profiling & Go PGO Benchmarks", "bg-violet-400"),
}

STAGE_LABELS = {
    "legacy_baseline": "1. Legacy Baseline Binary",
    "idiomatic_go": "2. Initial Idiomatic Go Port",
    "optimized_go": "3. pprof-Guided Allocation & Concurrency Tuning",
    "pgo": "4. Go Profile-Guided Optimization (default.pgo)",
}

LEGACY_EXTS = {
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".f",
    ".f90",
    ".f95",
    ".for",
    ".py",
    ".java",
    ".sh",
    ".bash",
    ".r",
    ".kt",
    ".kts",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
}
GO_EXTS = {".go"}


class TelemetryError(Exception):
  """Actionable error raised when telemetry input or files are invalid."""


def grade_from_score(score: int | None) -> str:
  if score is None:
    return "N/A"
  if score >= 95:
    return "A+"
  if score >= 90:
    return "A"
  if score >= 85:
    return "A-"
  if score >= 80:
    return "B+"
  if score >= 75:
    return "B"
  if score >= 65:
    return "C"
  if score >= 50:
    return "D"
  return "F"


def clamp_score(val: float, low: int = 0, high: int = 100) -> int:
  return max(low, min(high, int(round(val))))


def load_telemetry(path: Path) -> dict:
  if not path.exists():
    raise TelemetryError(
        f"Telemetry file not found: '{path}'. Run 'telemetry.py init"
        f" --telemetry {path} --project-name <name> --legacy-lang <lang>'"
        " first."
    )
  try:
    with path.open("r", encoding="utf-8") as f:
      data = json.load(f)
  except json.JSONDecodeError as exc:
    raise TelemetryError(
        f"Malformed JSON in telemetry file '{path}': {exc}. Re-initialize with"
        " 'telemetry.py init' or fix the JSON syntax."
    ) from exc
  except OSError as exc:
    raise TelemetryError(
        f"Unable to read telemetry file '{path}': {exc}"
    ) from exc
  if not isinstance(data, dict):
    raise TelemetryError(
        f"Telemetry file '{path}' must contain a top-level JSON object."
    )
  return data


def save_telemetry(path: Path, data: dict) -> None:
  try:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
      json.dump(data, f, indent=2)
  except OSError as exc:
    raise TelemetryError(
        f"Unable to write telemetry file '{path}': {exc}"
    ) from exc


def resolve_effective_model(
    cli_model: str | None, existing_model: str | None
) -> str | None:
  """Resolve the active model name from CLI flags, existing telemetry, or environment."""
  for candidate in (
      cli_model,
      existing_model,
      os.environ.get("MIGRATE_TO_GO_MODEL"),
  ):
    if candidate and candidate.strip():
      cleaned = candidate.strip()
      if cleaned.lower() not in {"none", "unspecified", "unknown"}:
        return cleaned
  return None


def close_active_bucket(data: dict, now: float) -> None:
  active = data.get("_active_bucket")
  if isinstance(active, dict) and active.get("name"):
    bname = active["name"]
    elapsed_sec = max(0.0, now - float(active.get("started_at", now)))
    buckets = data.setdefault("_bucket_seconds", {})
    buckets[bname] = buckets.get(bname, 0.0) + elapsed_sec
    data["_active_bucket"] = None


def cmd_init(args: argparse.Namespace) -> None:
  out_path = Path(args.telemetry)
  if out_path.exists() and not getattr(args, "force", False):
    raise TelemetryError(
        f"Telemetry file '{out_path}' already exists. Resume with the existing"
        " file instead of re-running init, pass a new --telemetry path for a"
        " separate run, or pass --force to discard the recorded history."
    )
  now = time.time()
  user = getattr(args, "user", None) or os.environ.get("USER", "developer")
  model = resolve_effective_model(getattr(args, "model", None), None)
  data = {
      "project_name": args.project_name,
      "legacy_language": args.legacy_lang,
      "user": user,
      "model": model,
      "source_url": getattr(args, "source_url", None) or "",
      "scope_summary": getattr(args, "scope_summary", None) or "",
      "started_at_epoch": now,
      "completed_at": None,
      "_active_bucket": None,
      "_bucket_seconds": {k: 0.0 for k in BUCKET_META},
      "story": {
          "headline": "",
          "intro": "",
          "ch1_narrative": "",
          "ch2_narrative": "",
          "ch3_narrative": "",
          "ch4_narrative": "",
          "ch5_narrative": "",
      },
      "census": {
          "before": {
              "scanned": False,
              "files": 0,
              "code_loc": 0,
              "comment_loc": 0,
              "comment_pct": None,
              "max_file_loc": 0,
              "avg_file_loc": 0,
              "files_under_400_pct": None,
              "doc_tests": 0,
              "max_nesting_depth": None,
              "avg_fn_loc": None,
              "hazards_count": None,
              "latent_bugs_found": None,
          },
          "after": {
              "scanned": False,
              "files": 0,
              "code_loc": 0,
              "comment_loc": 0,
              "comment_pct": None,
              "max_file_loc": 0,
              "avg_file_loc": 0,
              "files_under_400_pct": None,
              "doc_tests": 0,
              "max_nesting_depth": None,
              "avg_fn_loc": None,
              "unsafe_usages": None,
              "unsafe_free": False,
              "coverage_pct": None,
              "lint_warnings": None,
              "race_failures": None,
          },
      },
      "opportunities": [],
      "test_iterations": [],
      "parity_iterations": [],
      "benchmarks": [],
      "time_buckets": [],
      "scorecard": [],
      "roi": {},
      "spotlight": {
          "explanation": "",
          "legacy_file": "",
          "legacy_code": "",
          "go_file": "",
          "go_code": "",
      },
  }
  save_telemetry(out_path, data)
  print(
      f"[telemetry] Initialized {out_path} for '{args.project_name}'"
      f" ({args.legacy_lang})."
  )


def cmd_start_bucket(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  now = time.time()
  close_active_bucket(data, now)
  data["_active_bucket"] = {"name": args.bucket, "started_at": now}
  save_telemetry(path, data)
  print(f"[telemetry] Started timer for bucket '{args.bucket}'.")


def cmd_end_bucket(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  active = data.get("_active_bucket")
  active_name = active.get("name") if isinstance(active, dict) else None
  if active_name and active_name != args.bucket:
    raise TelemetryError(
        f"Active bucket is '{active_name}', not '{args.bucket}'. Run"
        f" 'end-bucket --bucket {active_name}' first."
    )
  if not active_name and args.minutes is None:
    raise TelemetryError(
        f"No active bucket to end. Run 'start-bucket --bucket {args.bucket}'"
        " first, or pass '--minutes' to record the duration directly."
    )
  now = time.time()
  close_active_bucket(data, now)
  if args.minutes is not None:
    data.setdefault("_bucket_seconds", {})[args.bucket] = (
        float(args.minutes) * 60.0
    )
  save_telemetry(path, data)
  print(f"[telemetry] Ended timer for bucket '{args.bucket}'.")


_STRING_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`[^`]*`')
_BACKTICK_SCAN = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`[^`]*`|//|(`)'
)
# JS/TS template literals honor backslash escapes; Go raw strings do not.
_BACKTICK_SCAN_TS = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|//|(`)'
)
_TEMPLATE_CLOSE_TS = re.compile(r"(?:\\.|[^`\\])*`")
_EXAMPLE_OUTPUT = re.compile(r"^\s*//\s*(?:unordered\s+)?output:", re.IGNORECASE)


def code_only(line: str, comment_marker: str | None) -> str:
  """Blank single-line string literals, then cut the trailing comment."""
  text = _STRING_LITERAL.sub('""', line)
  if comment_marker:
    text = text.split(comment_marker, 1)[0]
  return text


def count_verified_examples(lines: list[str], example_pattern: re.Pattern) -> int:
  """Count Example functions with an Output comment; go test runs only those."""
  count = 0
  in_example = False
  verified = False
  for line in lines:
    if example_pattern.match(line):
      in_example, verified = True, False
      continue
    if in_example:
      if _EXAMPLE_OUTPUT.match(line):
        verified = True
      if line.startswith("}"):
        count += int(verified)
        in_example = False
  return count


def analyze_directory(root_dir: Path, is_go: bool) -> dict:
  if not root_dir.exists():
    raise TelemetryError(
        f"Directory to scan does not exist: '{root_dir}'. Pass a valid"
        " source directory to 'scan-codebase --dir'."
    )
  exts = GO_EXTS if is_go else LEGACY_EXTS
  skip_dirs = {
      ".git",
      "target",
      "build",
      "dist",
      "out",
      "vendor",
      "testdata",
      "node_modules",
      ".gradle",
      ".venv",
      "__pycache__",
  }

  files_loc = []
  total_code = 0
  total_comments = 0
  examples = 0
  max_nesting = 0
  fn_count = 0
  hazards = 0
  unsafe_usages = 0

  fn_pattern_go = re.compile(r"^func\s+(?:\([^)]*\)\s*)?\w+")
  example_pattern_go = re.compile(r"^func\s+Example\w*\s*\(\s*\)")
  fn_pattern_legacy = re.compile(
      r"^\s*(?:[\w:<>~*&\s]+)\s+\w+\s*\([^;]*\)\s*(?:const)?\s*\{|"
      r"^\s*(?:async\s+)?def\s+\w+\s*\(|"
      r"^\s*(?:export\s+)?(?:async\s+)?function\s+\w+|"
      r"^\s*(?:(?:private|public|internal|protected|override|suspend)\s+)*fun\s+\w+|"
      r"^\s*(?:subroutine|function)\s+\w+",
      re.IGNORECASE,
  )
  # TS/JS methods with return types and arrow functions; keywords excluded.
  fn_pattern_ts = re.compile(
      r"^\s*(?:(?:export|default|public|private|protected|static|async|"
      r"readonly|override|abstract)\s+)*"
      r"(?!(?:if|for|while|switch|catch|return|function)\b)\w+\s*(?:<[^>]*>)?"
      r"\s*\([^)]*\)\s*(?::\s*[^{=]+)?\{|"
      r"^\s*(?:export\s+)?(?:const|let|var)\s+\w+\s*(?::[^=]+)?=\s*"
      r"(?:async\s+)?(?:\([^)]*\)|\w+)\s*(?::\s*[^=]+)?=>"
  )
  ts_suffixes = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
  # Per-language hazards: constructs that hide memory, shared-state, or type
  # risks. Ordinary allocation (Java/TS "new") and constants are not hazards.
  c_hazards = re.compile(
      r"\b(?:malloc|calloc|realloc|free|delete|memcpy|memset|goto)\b|"
      r"\bnew\s+\w+\s*\[|(?:^|[;{}]\s*)\*+\s*\w+\s*=(?!=)|->\w+|"
      r"\bstatic\s+(?!const\b|inline\b|void\b)\w+\s+\w+\s*[=;\[]"
  )
  hazard_patterns = {
      ".c": c_hazards, ".h": c_hazards, ".cc": c_hazards, ".cpp": c_hazards,
      ".cxx": c_hazards, ".hpp": c_hazards, ".hh": c_hazards,
      ".f": re.compile(r"\b(?:COMMON|EQUIVALENCE|GOTO|goto)\b"),
      # Builtin eval/exec only: model.eval() or session.exec() is a method.
      ".py": re.compile(
          r"(?<![.\w])(?:eval|exec)\s*\(|\b(?:global|nonlocal)\b"
      ),
      ".java": re.compile(
          r"\b(?:synchronized|volatile)\b|"
          r"\bstatic\s+(?!final\b)(?:[\w<>\[\],?]+\s+)+\w+\s*[=;]"
      ),
      ".kt": re.compile(r"\b(?:lateinit|synchronized)\b|@Volatile\b|\w!!"),
      ".ts": re.compile(r"\bas\s+any\b|\beval\s*\("),
  }
  for alias, base in {
      ".f90": ".f", ".f95": ".f", ".for": ".f", ".kts": ".kt",
      ".tsx": ".ts", ".js": ".ts", ".jsx": ".ts", ".mjs": ".ts", ".cjs": ".ts",
  }.items():
    hazard_patterns[alias] = hazard_patterns[base]
  # Go escape hatches that bypass memory or type safety.
  # One count per escape hatch: each unsafe.X reference, a dot import of
  # "unsafe" (its uses are unqualified), the cgo import "C", each
  # //go:linkname directive, and each assembly (.s) file. A plain
  # import "unsafe" is not counted, so it does not double the unsafe.X uses.
  # Comment lines count only //go:linkname, so prose about unsafe is ignored.
  # unsafe.X, or alias.X after import alias "unsafe".
  unsafe_ref_go = re.compile(r"\b(\w+)\.\w+")
  unsafe_alias_go = re.compile(
      r'^(?:import\s+)?(?:(?!import\b)(\w+)\s+)?"unsafe"'
  )
  py_doc_start = re.compile(r'^[rRuUbBfF]{0,2}("""|\'\'\')')
  unsafe_import_go = re.compile(
      r'^(?:import\s+)?(?:\.\s+"unsafe"|"C")\s*\)?\s*(?://.*)?$'
  )
  linkname_pattern_go = re.compile(r"^//go:linkname\b")

  for dirpath, dirnames, filenames in os.walk(root_dir):
    dirnames[:] = [d for d in dirnames if d not in skip_dirs]
    for fname in filenames:
      fpath = Path(dirpath) / fname
      if is_go and fpath.suffix.lower() == ".s":
        unsafe_usages += 1
        continue
      if fpath.suffix.lower() not in exts:
        continue
      try:
        lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
      except OSError:
        continue

      is_go_test = is_go and fname.endswith("_test.go")
      if is_go_test:
        # Test files count runnable examples only; they are not production LOC.
        examples += count_verified_examples(lines, example_pattern_go)
        continue

      file_code = 0
      file_comment = 0
      in_block_comment = False
      in_py_doc = None
      brace_depth = 0
      unsafe_aliases = set()
      in_import_block = False
      suffix = fpath.suffix.lower()
      is_py = suffix == ".py"
      if suffix in {".py", ".sh", ".bash", ".r"}:
        comment_marker = "#"
      elif suffix in {".f", ".f90", ".f95", ".for"}:
        comment_marker = "!"
      else:
        comment_marker = "//"
      # Go raw strings and JS template literals can span lines.
      tracks_backticks = is_go or suffix in ts_suffixes
      backtick_scan = _BACKTICK_SCAN if is_go else _BACKTICK_SCAN_TS
      # Only C-family languages have /* */ block comments.
      has_block_comments = comment_marker == "//"
      in_backtick = False

      for line in lines:
        stripped = line.strip()
        if not stripped:
          continue

        # Lines inside a multi-line backtick string are code, but their
        # content is data: skip comment, nesting, and pattern checks until the
        # closing backtick, then parse any trailing code on the closing line.
        code_source = None
        if in_backtick:
          if is_go:
            close_idx = stripped.find("`")
          else:
            close = _TEMPLATE_CLOSE_TS.match(stripped)
            close_idx = close.end() - 1 if close else -1
          if close_idx == -1:
            file_code += 1
            continue
          in_backtick = False
          remainder = stripped[close_idx + 1 :].strip()
          if not remainder:
            file_code += 1
            continue
          code_source = remainder

        if code_source is None:
          # Python docstrings are documentation, not code.
          if in_py_doc:
            file_comment += 1
            if in_py_doc in stripped:
              in_py_doc = None
            continue
          if is_py:
            doc = py_doc_start.match(stripped)
            if doc:
              file_comment += 1
              if doc.group(1) not in stripped[doc.end():]:
                in_py_doc = doc.group(1)
              continue

          # Block comment handling
          if in_block_comment:
            file_comment += 1
            if "*/" in stripped:
              in_block_comment = False
            continue

          if has_block_comments and stripped.startswith("/*"):
            file_comment += 1
            if "*/" not in stripped[2:]:
              in_block_comment = True
            continue

          if is_go:
            if stripped.startswith("//"):
              file_comment += 1
              if linkname_pattern_go.match(stripped):
                unsafe_usages += 1
              continue
          else:
            if stripped.startswith(comment_marker):
              file_comment += 1
              continue
          code_source = stripped

        # Count code line. A trailing comment does not make it a comment line:
        # "//" also appears in URLs and Python floor division.
        file_code += 1
        if tracks_backticks:
          for m in backtick_scan.finditer(code_source):
            if m.group(0) == "//":
              break
            if m.group(1):
              in_backtick = True
              code_source = code_source[: m.start()]
              break
        code_text = code_only(code_source, comment_marker)

        # Nesting depth estimation
        if fpath.suffix.lower() == ".py":
          expanded = line.expandtabs(4)
          indent = len(expanded) - len(expanded.lstrip(" "))
          depth = indent // 4
          max_nesting = max(max_nesting, depth)
        else:
          brace_depth += code_text.count("{") - code_text.count("}")
          brace_depth = max(0, brace_depth)
          max_nesting = max(max_nesting, brace_depth)

        if is_go:
          if fn_pattern_go.match(line):
            fn_count += 1
          if stripped.startswith("import ("):
            in_import_block = True
          elif in_import_block and stripped.startswith(")"):
            in_import_block = False
          in_import = in_import_block or stripped.startswith("import ")
          alias_match = in_import and unsafe_alias_go.match(stripped)
          if alias_match:
            unsafe_aliases.add(alias_match.group(1) or "unsafe")
          code_part = code_text
          unsafe_usages += sum(
              1 for q in unsafe_ref_go.findall(code_part) if q in unsafe_aliases
          )
          if unsafe_import_go.match(stripped):
            unsafe_usages += 1
        else:
          if fn_pattern_legacy.match(line) or (
              suffix in ts_suffixes and fn_pattern_ts.match(line)
          ):
            fn_count += 1
          pattern = hazard_patterns.get(fpath.suffix.lower())
          if pattern is not None:
            hazards += len(pattern.findall(code_text))

      file_total_loc = file_code + file_comment
      if file_total_loc > 0:
        files_loc.append(file_total_loc)
        total_code += file_code
        total_comments += file_comment

  num_files = len(files_loc)
  max_loc = max(files_loc) if files_loc else 0
  avg_loc = int(round(sum(files_loc) / num_files)) if num_files else 0
  under_400 = (
      round((sum(1 for x in files_loc if x <= 400) / num_files) * 100.0, 1)
      if num_files
      else None
  )
  comment_pct = (
      round((total_comments / max(1, total_code)) * 100.0, 1)
      if total_code > 0
      else None
  )
  avg_fn_loc = (
      int(round(total_code / max(1, fn_count))) if total_code > 0 else None
  )
  measured_nesting = (
      max(1, min(max_nesting, 15)) if num_files > 0 else None
  )

  if is_go:
    return {
        "scanned": num_files > 0,
        "files": num_files,
        "code_loc": total_code,
        "comment_loc": total_comments,
        "comment_pct": comment_pct,
        "max_file_loc": max_loc,
        "avg_file_loc": avg_loc,
        "files_under_400_pct": under_400,
        "doc_tests": examples,
        "max_nesting_depth": measured_nesting,
        "avg_fn_loc": avg_fn_loc,
        "unsafe_usages": unsafe_usages if num_files > 0 else None,
        "unsafe_free": num_files > 0 and unsafe_usages == 0,
    }
  return {
      "scanned": num_files > 0,
      "files": num_files,
      "code_loc": total_code,
      "comment_loc": total_comments,
      "comment_pct": comment_pct,
      "max_file_loc": max_loc,
      "avg_file_loc": avg_loc,
      "files_under_400_pct": under_400,
      "doc_tests": 0,
      "max_nesting_depth": measured_nesting,
      "avg_fn_loc": avg_fn_loc,
      "hazards_count": hazards if num_files > 0 else None,
  }


def cmd_scan_codebase(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  target_dir = Path(args.dir)
  is_go = args.phase == "after"
  stats = analyze_directory(target_dir, is_go=is_go)

  census = data.setdefault("census", {})
  before_c = census.setdefault("before", {})
  after_c = census.setdefault("after", {})

  if is_go:
    if args.coverage_pct is not None:
      stats["coverage_pct"] = round(float(args.coverage_pct), 1)
    else:
      stats["coverage_pct"] = after_c.get("coverage_pct")
    if args.lint_warnings is not None:
      stats["lint_warnings"] = int(args.lint_warnings)
    else:
      stats["lint_warnings"] = after_c.get("lint_warnings")
    if args.race_failures is not None:
      stats["race_failures"] = int(args.race_failures)
    else:
      stats["race_failures"] = after_c.get("race_failures")
    after_c.update(stats)
  else:
    existing_latent = before_c.get("latent_bugs_found")
    if existing_latent is None:
      existing_latent = sum(
          1
          for o in data.get("opportunities", [])
          if o.get("category") == "latent_bug"
      )
    stats["latent_bugs_found"] = existing_latent
    before_c.update(stats)

  save_telemetry(path, data)
  print(
      f"[telemetry] Scanned '{args.phase}' codebase at {target_dir}:"
      f" {json.dumps(stats)}"
  )


def cmd_log_opportunity(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  entry = {
      "category": args.category,
      "title": args.title,
      "file": args.file or "",
      "description": args.description,
  }
  data.setdefault("opportunities", []).append(entry)
  if args.category == "latent_bug":
    latent = sum(
        1 for o in data["opportunities"] if o.get("category") == "latent_bug"
    )
    data.setdefault("census", {}).setdefault("before", {})[
        "latent_bugs_found"
    ] = latent
  save_telemetry(path, data)
  print(f"[telemetry] Logged {args.category}: {args.title}")


def cmd_log_test_run(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  cov_val = (
      round(float(args.coverage_pct), 1)
      if args.coverage_pct is not None
      else None
  )
  lint_val = (
      int(args.lint_warnings) if args.lint_warnings is not None else None
  )
  race_val = (
      int(args.race_failures) if args.race_failures is not None else None
  )
  entry = {
      "iteration": args.iteration,
      "total": args.total,
      "passed": args.passed,
      "failed": args.failed,
      "coverage_pct": cov_val,
      "lint_warnings": lint_val,
      "race_failures": race_val,
      "failures_summary": args.failures_summary,
      "fix_applied": args.fix_applied,
  }
  runs = data.setdefault("test_iterations", [])
  runs = [r for r in runs if r.get("iteration") != args.iteration]
  runs.append(entry)
  runs.sort(key=lambda r: r["iteration"])
  data["test_iterations"] = runs
  after_c = data.setdefault("census", {}).setdefault("after", {})
  latest = runs[-1]
  if latest.get("coverage_pct") is not None:
    after_c["coverage_pct"] = latest["coverage_pct"]
  if latest.get("lint_warnings") is not None:
    after_c["lint_warnings"] = latest["lint_warnings"]
  if latest.get("race_failures") is not None:
    after_c["race_failures"] = latest["race_failures"]
  save_telemetry(path, data)
  print(
      f"[telemetry] Logged test iteration #{args.iteration}:"
      f" {args.passed}/{args.total} passed."
  )


def cmd_log_parity_run(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  entry = {
      "iteration": args.iteration,
      "seeds_tested": args.seeds_tested,
      "seeds_passed": args.seeds_passed,
      "max_abs_error": args.max_abs_error,
      "divergence_cause": args.divergence_cause,
      "fix_applied": args.fix_applied,
  }
  runs = data.setdefault("parity_iterations", [])
  runs = [r for r in runs if r.get("iteration") != args.iteration]
  runs.append(entry)
  runs.sort(key=lambda r: r["iteration"])
  data["parity_iterations"] = runs
  save_telemetry(path, data)
  print(
      f"[telemetry] Logged parity iteration #{args.iteration}:"
      f" {args.seeds_passed}/{args.seeds_tested} seeds matched."
  )


def cmd_log_benchmark(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  benches = data.setdefault("benchmarks", [])
  benches = [b for b in benches if b.get("stage") != args.stage]

  entry = {
      "stage": args.stage,
      "label": args.label or STAGE_LABELS.get(args.stage, args.stage),
      "wall_time_ms": round(float(args.wall_time_ms), 2),
      "peak_rss_mb": round(float(args.peak_rss_mb), 2),
      "speedup": None,
      "notes": args.notes or "",
  }
  benches.append(entry)
  stage_order = ["legacy_baseline", "idiomatic_go", "optimized_go", "pgo"]
  benches.sort(
      key=lambda b: stage_order.index(b["stage"])
      if b["stage"] in stage_order
      else 99
  )

  # Speedups are relative to the legacy baseline only; unknown without it.
  base = next((b for b in benches if b["stage"] == "legacy_baseline"), None)
  for b in benches:
    b["speedup"] = (
        round(
            max(0.001, float(base["wall_time_ms"]))
            / max(0.001, float(b["wall_time_ms"])),
            2,
        )
        if base
        else None
    )

  data["benchmarks"] = benches
  save_telemetry(path, data)
  print(
      f"[telemetry] Logged benchmark '{args.stage}': {entry['wall_time_ms']} ms"
      + (
          f" ({entry['speedup']}x)."
          if entry["speedup"] is not None
          else " (speedup pending: log legacy_baseline)."
      )
  )


def cmd_log_spotlight(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  legacy_code = args.legacy_code or ""
  if args.legacy_code_file:
    lpath = Path(args.legacy_code_file)
    if not lpath.exists():
      raise TelemetryError(f"Legacy spotlight code file not found: '{lpath}'")
    legacy_code = lpath.read_text(encoding="utf-8", errors="ignore")
  go_code = args.go_code or ""
  if args.go_code_file:
    gpath = Path(args.go_code_file)
    if not gpath.exists():
      raise TelemetryError(f"Go spotlight code file not found: '{gpath}'")
    go_code = gpath.read_text(encoding="utf-8", errors="ignore")

  data["spotlight"] = {
      "explanation": args.explanation,
      "legacy_file": args.legacy_file,
      "legacy_code": legacy_code,
      "go_file": args.go_file,
      "go_code": go_code,
  }
  save_telemetry(path, data)
  print("[telemetry] Updated Before/After code spotlight.")


def cmd_set_story(args: argparse.Namespace) -> None:
  path = Path(args.telemetry)
  data = load_telemetry(path)
  story = data.setdefault("story", {})
  for field in [
      "headline",
      "intro",
      "ch1_narrative",
      "ch2_narrative",
      "ch3_narrative",
      "ch4_narrative",
      "ch5_narrative",
  ]:
    val = getattr(args, field, None)
    if val:
      story[field] = val
  save_telemetry(path, data)
  print("[telemetry] Updated first-person AI narrative chapters.")


def compute_derived_metrics(data: dict) -> None:
  now = time.time()
  close_active_bucket(data, now)

  # 1. Time buckets (measured wall-clock time; 0 minutes when a bucket was not run)
  sec_map = data.get("_bucket_seconds", {})
  time_buckets = []
  total_minutes = 0
  active_buckets_count = 0
  for bkey, (blabel, bcolor) in BUCKET_META.items():
    secs = float(sec_map.get(bkey, 0.0))
    if secs > 0.0:
      mins = max(1, int(round(secs / 60.0)))
      active_buckets_count += 1
    else:
      mins = 0
    total_minutes += mins
    time_buckets.append({
        "bucket": bkey,
        "label": blabel,
        "minutes": mins,
        "color": bcolor,
    })
  data["time_buckets"] = time_buckets

  # 2. Measured Agent Execution Time (no synthetic human-effort multiplier)
  total_ai_hours = round(total_minutes / 60.0, 2)
  data["roi"] = {
      "total_ai_minutes": total_minutes,
      "total_ai_hours": total_ai_hours,
      "active_buckets_count": active_buckets_count,
  }

  # 3. Compute the 8 Scorecard Dimensions strictly from measured values
  census = data.get("census") or {}
  before_c = census.get("before") or {}
  after_c = census.get("after") or {}

  benches = data.get("benchmarks") or []
  base_b = next(
      (b for b in benches if b.get("stage") == "legacy_baseline"), None
  )
  go_benches = [b for b in benches if b.get("stage") != "legacy_baseline"]
  final_b = go_benches[-1] if go_benches else None
  has_benches = base_b is not None and final_b is not None
  if has_benches:
    base_ms = max(0.001, float(base_b.get("wall_time_ms", 0.0)))
    final_ms = max(0.001, float(final_b.get("wall_time_ms", 0.0)))
    speedup = round(base_ms / final_ms, 2)
    speed_before_score = clamp_score(100.0 / max(1.0, speedup), 0, 100)
    speed_after_score = clamp_score(
        60.0 * speedup
        if speedup < 1.0
        else 60.0 + min(40.0, (speedup - 1.0) * 15.0),
        0,
        100,
    )
    speed_before_label = f"{base_b['wall_time_ms']} ms (1.0x)"
    speed_after_label = f"{final_b['wall_time_ms']} ms ({speedup:.2f}x)"
    speed_delta = (
        f"{speedup:.2f}x Faster"
        if speedup >= 1.0
        else f"{1.0 / max(speedup, 0.001):.2f}x Slower"
    )

    rss_before = max(0.001, float(base_b.get("peak_rss_mb", 0.0)))
    rss_after = max(0.001, float(final_b.get("peak_rss_mb", 0.0)))
    rss_drop_pct = round((1.0 - rss_after / rss_before) * 100.0, 1)
    mem_before_score = clamp_score(100.0 - max(0.0, rss_drop_pct), 0, 100)
    mem_after_score = clamp_score(70.0 + rss_drop_pct * 0.3, 0, 100)
    mem_before_label = f"{base_b['peak_rss_mb']} MB Peak RSS"
    mem_after_label = f"{final_b['peak_rss_mb']} MB Peak RSS"
    mem_delta = (
        f"-{rss_drop_pct:.1f}% RAM"
        if rss_drop_pct >= 0
        else f"+{abs(rss_drop_pct):.1f}% RAM"
    )

    compute_saved_pct = int(round((1.0 - final_ms / base_ms) * 100.0))
    cost_before_score = None
    cost_after_score = clamp_score(50.0 + compute_saved_pct * 0.5, 0, 100)
    cost_before_label = "Not measured"
    cost_after_label = f"{final_b['wall_time_ms']} ms per Workload Run"
    cost_delta = (
        f"-{compute_saved_pct}% Workload Time"
        if compute_saved_pct >= 0
        else f"+{abs(compute_saved_pct)}% Workload Time"
    )
  else:
    speedup = None
    speed_before_score = None
    speed_after_score = None
    speed_before_label = (
        f"{base_b['wall_time_ms']} ms" if base_b else "Not measured"
    )
    speed_after_label = "Not measured"
    speed_delta = "Not measured"

    mem_before_score = None
    mem_after_score = None
    mem_before_label = (
        f"{base_b['peak_rss_mb']} MB" if base_b else "Not measured"
    )
    mem_after_label = "Not measured"
    mem_delta = "Not measured"

    cost_before_score = None
    cost_after_score = None
    cost_before_label = "Not measured"
    cost_after_label = "Not measured"
    cost_delta = "Not measured"

  hazards = before_c.get("hazards_count")
  unsafe_cnt = after_c.get("unsafe_usages")
  if hazards is not None:
    safety_before_score = clamp_score(80.0 - float(hazards) * 2.5, 0, 100)
    safety_before_label = f"{int(hazards)} Pointer/State Hazards"
  else:
    safety_before_score = None
    safety_before_label = "Not measured"

  if unsafe_cnt is not None:
    unsafe_int = int(unsafe_cnt)
    safety_after_score = (
        100
        if unsafe_int == 0
        else clamp_score(90.0 - unsafe_int * 10.0, 0, 100)
    )
    safety_after_label = f"{unsafe_int} unsafe/cgo Usages"
    safety_delta = (
        "No unsafe/cgo" if unsafe_int == 0 else f"{unsafe_int} unsafe/cgo"
    )
  else:
    safety_after_score = None
    safety_after_label = "Not measured"
    safety_delta = "Not measured"

  parity_runs = data.get("parity_iterations") or []
  if parity_runs:
    last_p = parity_runs[-1]
    seeds_t = max(1, int(last_p.get("seeds_tested", 0)))
    seeds_p = int(last_p.get("seeds_passed", 0))
    parity_pct = round((seeds_p / seeds_t) * 100.0, 1)
    parity_before_score = None
    parity_after_score = clamp_score(parity_pct, 0, 100)
    parity_before_label = "Not measured"
    parity_after_label = f"{parity_pct}% across {seeds_t} Seeds"
    parity_delta = f"{parity_pct}% Verified"
    parity_expl = (
        "Automated A/B differential harness verified output equivalence"
        f" across {seeds_t} deterministic seeds."
    )
  else:
    parity_before_score = None
    parity_after_score = None
    parity_before_label = "Not measured"
    parity_after_label = "Not measured"
    parity_delta = "Not measured"
    parity_expl = (
        "No A/B parity runs were logged. Run 'telemetry.py log-parity-run' to"
        " record seed comparisons."
    )

  cov_raw = after_c.get("coverage_pct")
  lint_raw = after_c.get("lint_warnings")
  race_raw = after_c.get("race_failures")
  if cov_raw is not None and lint_raw is not None:
    cov_pct = round(float(cov_raw), 1)
    lint_w = int(lint_raw)
    race_f = int(race_raw) if race_raw is not None else 0
    qual_before_score = None
    qual_after_score = clamp_score(
        cov_pct - lint_w * 3.0 - race_f * 10.0, 0, 100
    )
    qual_before_label = "Not measured"
    qual_after_label = f"{cov_pct}% Coverage"
    race_txt = (
        f" • {race_f} Races" if race_raw is not None else " • Race not run"
    )
    qual_delta = f"{lint_w} Lint{race_txt} • {cov_pct}% Cov"
  else:
    qual_before_score = None
    qual_after_score = None
    qual_before_label = "Not measured"
    qual_after_label = "Not measured"
    qual_delta = "Not measured"

  doc_before = before_c.get("comment_pct")
  doc_after = after_c.get("comment_pct")
  u400_before = before_c.get("files_under_400_pct")
  u400_after = after_c.get("files_under_400_pct")
  if doc_before is not None and u400_before is not None:
    hygiene_before_score = clamp_score(
        float(u400_before) * 0.6 + min(40.0, float(doc_before) * 1.8), 0, 100
    )
    hygiene_before_label = (
        f"{doc_before}% Comments • {before_c.get('max_file_loc', 0)} Max LOC"
    )
  else:
    hygiene_before_score = None
    hygiene_before_label = "Not measured"

  if doc_after is not None and u400_after is not None:
    hygiene_after_score = clamp_score(
        float(u400_after) * 0.6 + min(40.0, float(doc_after) * 1.8), 0, 100
    )
    hygiene_after_label = (
        f"{doc_after}% Docs • {after_c.get('max_file_loc', 0)} Max LOC"
    )
    if doc_before is not None and float(doc_before) > 0:
      doc_inc = int(
          round(
              ((float(doc_after) - float(doc_before)) / float(doc_before))
              * 100.0
          )
      )
      hygiene_delta = (
          f"+{doc_inc}% Docs" if doc_inc >= 0 else f"{doc_inc}% Docs"
      )
    else:
      hygiene_delta = f"{doc_after}% Docs"
  else:
    hygiene_after_score = None
    hygiene_after_label = "Not measured"
    hygiene_delta = "Not measured"

  nest_b = before_c.get("max_nesting_depth")
  fn_b = before_c.get("avg_fn_loc")
  nest_a = after_c.get("max_nesting_depth")
  fn_a = after_c.get("avg_fn_loc")

  if nest_b is not None and fn_b is not None:
    simp_before_score = clamp_score(
        100.0 - max(0, int(nest_b) - 2) * 4.0 - max(0, int(fn_b) - 20) * 0.4,
        0,
        100,
    )
    simp_before_label = f"Depth {int(nest_b)} • {int(fn_b)} LOC/Fn"
  else:
    simp_before_score = None
    simp_before_label = "Not measured"

  if nest_a is not None and fn_a is not None:
    simp_after_score = clamp_score(
        100.0 - max(0, int(nest_a) - 2) * 4.0 - max(0, int(fn_a) - 20) * 0.4,
        0,
        100,
    )
    simp_after_label = f"Depth {int(nest_a)} • {int(fn_a)} LOC/Fn"
    if fn_b is not None and int(fn_b) > 0:
      fn_drop = int(round(((int(fn_b) - int(fn_a)) / int(fn_b)) * 100.0))
      simp_delta = (
          f"-{fn_drop}% Fn Size"
          if fn_drop >= 0
          else f"+{abs(fn_drop)}% Fn Size"
      )
    else:
      simp_delta = f"{int(fn_a)} LOC/Fn"
  else:
    simp_after_score = None
    simp_after_label = "Not measured"
    simp_delta = "Not measured"

  data["scorecard"] = [
      {
          "id": "speed",
          "title": "Speed & PGO Throughput",
          "icon": "⚡",
          "before_score": speed_before_score,
          "before_grade": grade_from_score(speed_before_score),
          "before_label": speed_before_label,
          "after_score": speed_after_score,
          "after_grade": grade_from_score(speed_after_score),
          "after_label": speed_after_label,
          "delta_badge": speed_delta,
          "explanation": (
              "Wall-clock runtime comparison across legacy baseline,"
              " idiomatic Go, pprof-guided tuning, and Go Profile-Guided"
              " Optimization (PGO)."
          ),
      },
      {
          "id": "memory",
          "title": "Memory Efficiency (RSS)",
          "icon": "💾",
          "before_score": mem_before_score,
          "before_grade": grade_from_score(mem_before_score),
          "before_label": mem_before_label,
          "after_score": mem_after_score,
          "after_grade": grade_from_score(mem_after_score),
          "after_label": mem_after_label,
          "delta_badge": mem_delta,
          "explanation": (
              "Peak resident memory footprint after escape-analysis and"
              " allocation tuning in hot paths."
          ),
      },
      {
          "id": "safety",
          "title": "Memory Safety (unsafe/cgo Audit)",
          "icon": "🛡️",
          "before_score": safety_before_score,
          "before_grade": grade_from_score(safety_before_score),
          "before_label": safety_before_label,
          "after_score": safety_after_score,
          "after_grade": grade_from_score(safety_after_score),
          "after_label": safety_after_label,
          "delta_badge": safety_delta,
          "explanation": (
              "Garbage-collected, bounds-checked Go with unsafe, cgo, and"
              " go:linkname usages audited to zero or documented."
          ),
      },
      {
          "id": "parity",
          "title": "Output Parity & Determinism",
          "icon": "🎯",
          "before_score": parity_before_score,
          "before_grade": grade_from_score(parity_before_score),
          "before_label": parity_before_label,
          "after_score": parity_after_score,
          "after_grade": grade_from_score(parity_after_score),
          "after_label": parity_after_label,
          "delta_badge": parity_delta,
          "explanation": parity_expl,
      },
      {
          "id": "quality",
          "title": "Code Quality & Test Coverage",
          "icon": "✅",
          "before_score": qual_before_score,
          "before_grade": grade_from_score(qual_before_score),
          "before_label": qual_before_label,
          "after_score": qual_after_score,
          "after_grade": grade_from_score(qual_after_score),
          "after_label": qual_after_label,
          "delta_badge": qual_delta,
          "explanation": (
              "Table-driven, fuzz, and Example tests run under go test -race,"
              " with go vet and linter verification."
          ),
      },
      {
          "id": "hygiene",
          "title": "Code Hygiene & Documentation",
          "icon": "📚",
          "before_score": hygiene_before_score,
          "before_grade": grade_from_score(hygiene_before_score),
          "before_label": hygiene_before_label,
          "after_score": hygiene_after_score,
          "after_grade": grade_from_score(hygiene_after_score),
          "after_label": hygiene_after_label,
          "delta_badge": hygiene_delta,
          "explanation": (
              "Exported identifiers documented with godoc comments and"
              " runnable Example functions, targeting <=400 LOC per file."
          ),
      },
      {
          "id": "simplicity",
          "title": "Cognitive Simplicity",
          "icon": "🧩",
          "before_score": simp_before_score,
          "before_grade": grade_from_score(simp_before_score),
          "before_label": simp_before_label,
          "after_score": simp_after_score,
          "after_grade": grade_from_score(simp_after_score),
          "after_label": simp_after_label,
          "delta_badge": simp_delta,
          "explanation": (
              "Decomposed deeply nested monolithic functions and mutable"
              " globals into small, composable functions."
          ),
      },
      {
          "id": "cost",
          "title": "Workload Run Time",
          "icon": "☁️",
          "before_score": cost_before_score,
          "before_grade": grade_from_score(cost_before_score),
          "before_label": cost_before_label,
          "after_score": cost_after_score,
          "after_grade": grade_from_score(cost_after_score),
          "after_label": cost_after_label,
          "delta_badge": cost_delta,
          "explanation": (
              "Wall-clock time of the fixed benchmark workload. It is not a"
              " measure of per-node capacity or total compute hours."
          ),
      },
  ]


def render_infographic_from_template(tpl_path: Path, data: dict) -> str:
  """Render an interactive HTML infographic from infographic_template.html and telemetry dict."""
  try:
    html = tpl_path.read_text(encoding="utf-8")
  except OSError as exc:
    raise TelemetryError(
        f"Unable to read infographic template '{tpl_path}': {exc}"
    ) from exc
  json_payload = json.dumps(data, indent=2).replace("</", "<\\/")
  return html.replace('"__TELEMETRY_JSON_PLACEHOLDER__"', json_payload)


def cmd_render_infographic(args: argparse.Namespace) -> None:
  tpath = Path(args.telemetry)
  data = load_telemetry(tpath)
  if args.complete and not ((data.get("census") or {}).get("after") or {}).get("scanned"):
    raise TelemetryError("Run scan-codebase --phase after before rendering a completed report.")
  data["completed_at"] = (
      datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
      if args.complete else None
  )
  if getattr(args, "user", None):
    data["user"] = args.user
  data["model"] = resolve_effective_model(
      getattr(args, "model", None), data.get("model")
  )
  if getattr(args, "source_url", None):
    data["source_url"] = args.source_url
  if getattr(args, "scope_summary", None):
    data["scope_summary"] = args.scope_summary
  if getattr(args, "run_id", None):
    data["run_id"] = args.run_id

  compute_derived_metrics(data)

  script_dir = Path(__file__).parent.resolve()
  default_tpl = script_dir.parent / "references" / "infographic_template.html"
  tpl_path = Path(args.template) if args.template else default_tpl

  if not tpl_path.exists():
    raise TelemetryError(
        f"Infographic template not found at '{tpl_path}'. Pass a valid path"
        " via '--template'."
    )

  html_out = render_infographic_from_template(tpl_path, data)

  out_path = Path(args.out)
  try:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
  except OSError as exc:
    raise TelemetryError(
        f"Unable to write HTML infographic to '{out_path}': {exc}"
    ) from exc
  save_telemetry(tpath, data)
  print(f"[telemetry] Rendered interactive HTML infographic to {out_path}")


def build_parser() -> argparse.ArgumentParser:
  p = argparse.ArgumentParser(
      description="migrate-to-go Migration Telemetry & Infographic CLI"
  )
  sub = p.add_subparsers(dest="cmd", required=True)

  p_init = sub.add_parser("init", help="Initialize migration_telemetry.json")
  p_init.add_argument(
      "--telemetry", required=True, help="Path to migration_telemetry.json"
  )
  p_init.add_argument(
      "--project-name", required=True, help="Human-readable project name"
  )
  p_init.add_argument(
      "--legacy-lang",
      required=True,
      help="Detected legacy language (e.g. C++14, Fortran90, Python)",
  )
  p_init.add_argument(
      "--model",
      default=None,
      help="Optional AI model identifier",
  )
  p_init.add_argument("--user", default=None, help="Developer username")
  p_init.add_argument(
      "--source-url", default=None, help="Source GitHub URL or repository path"
  )
  p_init.add_argument(
      "--scope-summary", default=None, help="Brief summary of migrated scope"
  )
  p_init.add_argument(
      "--force",
      action="store_true",
      help="Overwrite an existing telemetry file and discard its history",
  )
  p_init.set_defaults(func=cmd_init)

  p_sb = sub.add_parser(
      "start-bucket", help="Start wall-clock timer for a task bucket"
  )
  p_sb.add_argument("--telemetry", required=True)
  p_sb.add_argument("--bucket", required=True, choices=list(BUCKET_META.keys()))
  p_sb.set_defaults(func=cmd_start_bucket)

  p_eb = sub.add_parser(
      "end-bucket", help="End wall-clock timer for a task bucket"
  )
  p_eb.add_argument("--telemetry", required=True)
  p_eb.add_argument("--bucket", required=True, choices=list(BUCKET_META.keys()))
  p_eb.add_argument(
      "--minutes",
      type=float,
      default=None,
      help="Optional explicit minutes override",
  )
  p_eb.set_defaults(func=cmd_end_bucket)

  p_scan = sub.add_parser(
      "scan-codebase",
      help="Scan Before (legacy) or After (Go) codebase metrics",
  )
  p_scan.add_argument("--telemetry", required=True)
  p_scan.add_argument("--phase", required=True, choices=["before", "after"])
  p_scan.add_argument("--dir", required=True, help="Directory to scan")
  p_scan.add_argument("--coverage-pct", type=float, default=None)
  p_scan.add_argument("--lint-warnings", type=int, default=None)
  p_scan.add_argument("--race-failures", type=int, default=None)
  p_scan.set_defaults(func=cmd_scan_codebase)

  p_opp = sub.add_parser(
      "log-opportunity",
      help="Log an architectural opportunity or latent legacy bug",
  )
  p_opp.add_argument("--telemetry", required=True)
  p_opp.add_argument(
      "--category",
      required=True,
      choices=[
          "latent_bug",
          "performance",
          "safety",
          "hygiene",
          "architecture",
      ],
  )
  p_opp.add_argument("--title", required=True)
  p_opp.add_argument("--file", default="")
  p_opp.add_argument("--description", required=True)
  p_opp.set_defaults(func=cmd_log_opportunity)

  p_tr = sub.add_parser(
      "log-test-run", help="Log a test execution & self-healing iteration"
  )
  p_tr.add_argument("--telemetry", required=True)
  p_tr.add_argument("--iteration", type=int, required=True)
  p_tr.add_argument("--total", type=int, required=True)
  p_tr.add_argument("--passed", type=int, required=True)
  p_tr.add_argument("--failed", type=int, required=True)
  p_tr.add_argument("--coverage-pct", type=float, default=None)
  p_tr.add_argument("--lint-warnings", type=int, default=None)
  p_tr.add_argument("--race-failures", type=int, default=None)
  p_tr.add_argument("--failures-summary", required=True)
  p_tr.add_argument("--fix-applied", required=True)
  p_tr.set_defaults(func=cmd_log_test_run)

  p_pr = sub.add_parser(
      "log-parity-run", help="Log an A/B differential parity iteration"
  )
  p_pr.add_argument("--telemetry", required=True)
  p_pr.add_argument("--iteration", type=int, required=True)
  p_pr.add_argument("--seeds-tested", type=int, required=True)
  p_pr.add_argument("--seeds-passed", type=int, required=True)
  p_pr.add_argument("--max-abs-error", required=True)
  p_pr.add_argument("--divergence-cause", required=True)
  p_pr.add_argument("--fix-applied", required=True)
  p_pr.set_defaults(func=cmd_log_parity_run)

  p_bm = sub.add_parser(
      "log-benchmark", help="Log a benchmark stage on the 4-stage PGO staircase"
  )
  p_bm.add_argument("--telemetry", required=True)
  p_bm.add_argument(
      "--stage",
      required=True,
      choices=["legacy_baseline", "idiomatic_go", "optimized_go", "pgo"],
  )
  p_bm.add_argument("--label", default="")
  p_bm.add_argument("--wall-time-ms", type=float, required=True)
  p_bm.add_argument("--peak-rss-mb", type=float, required=True)
  p_bm.add_argument("--notes", default="")
  p_bm.set_defaults(func=cmd_log_benchmark)

  p_sp = sub.add_parser(
      "log-spotlight", help="Record Before/After code snippet spotlight"
  )
  p_sp.add_argument("--telemetry", required=True)
  p_sp.add_argument("--explanation", required=True)
  p_sp.add_argument("--legacy-file", required=True)
  p_sp.add_argument("--legacy-code", default="")
  p_sp.add_argument("--legacy-code-file", default="")
  p_sp.add_argument("--go-file", required=True)
  p_sp.add_argument("--go-code", default="")
  p_sp.add_argument("--go-code-file", default="")
  p_sp.set_defaults(func=cmd_log_spotlight)

  p_st = sub.add_parser(
      "set-story", help="Set first-person AI story narrative fields"
  )
  p_st.add_argument("--telemetry", required=True)
  p_st.add_argument("--headline", default=None)
  p_st.add_argument("--intro", default=None)
  p_st.add_argument("--ch1-narrative", dest="ch1_narrative", default=None)
  p_st.add_argument("--ch2-narrative", dest="ch2_narrative", default=None)
  p_st.add_argument("--ch3-narrative", dest="ch3_narrative", default=None)
  p_st.add_argument("--ch4-narrative", dest="ch4_narrative", default=None)
  p_st.add_argument("--ch5-narrative", dest="ch5_narrative", default=None)
  p_st.set_defaults(func=cmd_set_story)

  p_ri = sub.add_parser(
      "render-infographic",
      help="Compute final scorecard and render HTML infographic",
  )
  p_ri.add_argument("--telemetry", required=True)
  p_ri.add_argument(
      "--out",
      required=True,
      help="Output HTML file path",
  )
  p_ri.add_argument(
      "--template", default=None, help="Optional custom template path"
  )
  p_ri.add_argument(
      "--complete", action="store_true",
      help="Mark the report complete after verifying the Definition of Done",
  )
  p_ri.add_argument(
      "--model",
      default=None,
      help="Optional AI model identifier",
  )
  p_ri.add_argument("--user", default=None, help="Developer username")
  p_ri.add_argument(
      "--source-url", default=None, help="Source GitHub URL or repository path"
  )
  p_ri.add_argument(
      "--scope-summary", default=None, help="Brief summary of migrated scope"
  )
  p_ri.add_argument(
      "--run-id", default=None, help="Optional explicit run ID slug"
  )
  p_ri.set_defaults(func=cmd_render_infographic)

  return p


def main(argv: list[str] | None = None) -> int:
  parser = build_parser()
  args = parser.parse_args(argv)
  try:
    args.func(args)
  except TelemetryError as exc:
    print(f"[telemetry] ERROR: {exc}", file=sys.stderr)
    return 1
  except KeyError as exc:
    print(
        f"[telemetry] ERROR: Missing required telemetry key {exc}. Ensure"
        " 'telemetry.py init' was run on this file.",
        file=sys.stderr,
    )
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
