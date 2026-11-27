import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telemetry  # noqa: E402


class ReportCompletionTest(unittest.TestCase):
  def test_only_explicit_final_render_marks_completion(self):
    with tempfile.TemporaryDirectory() as directory:
      root = Path(directory)
      ledger = root / 'telemetry.json'
      report = root / 'report.html'
      self.assertEqual(telemetry.main([
          'init', '--telemetry', str(ledger), '--project-name', 'fixture',
          '--legacy-lang', 'Python',
      ]), 0)
      render = ['render-infographic', '--telemetry', str(ledger), '--out', str(report)]
      self.assertEqual(telemetry.main([*render, '--complete']), 1)
      self.assertFalse(report.exists())

      (root / 'main.go').write_text('package main\nfunc main() {}\n')
      self.assertEqual(telemetry.main([
          'scan-codebase', '--telemetry', str(ledger), '--phase', 'after',
          '--dir', str(root),
      ]), 0)
      self.assertEqual(telemetry.main(render), 0)
      self.assertIsNone(json.loads(ledger.read_text())['completed_at'])

      self.assertEqual(telemetry.main([*render, '--complete']), 0)
      self.assertTrue(json.loads(ledger.read_text())['completed_at'])

      self.assertEqual(telemetry.main(render), 0)
      self.assertIsNone(json.loads(ledger.read_text())['completed_at'])
