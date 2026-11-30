"""Check generated native-flow packaging without invoking a CAD license."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.cvw.professor_workspace import install_professor_flow, replace_once

ROOT = Path(__file__).resolve().parents[2]


class ProfessorWorkspaceTests(unittest.TestCase):
    def test_adaptation_refuses_changed_or_ambiguous_instructor_input(self):
        for text in ['changed script', 'old old']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                replace_once(text, 'old', 'new')

    @unittest.skipUnless((ROOT / '.deps/cvw/synthDC/scripts/wrapperGen.py').is_file(),
                         'pinned CV-Wally dependency not present')
    def test_native_flows_preserve_instructor_inputs_and_dry_run_with_common_constraints(self):
        originals = {p.name: p.read_bytes() for p in (ROOT / 'cad_scripts').iterdir() if p.is_file()}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            install_professor_flow(root, 'arch_project_rv64imc', 10.0)
            work = root / 'synthDC'
            provenance = json.loads((work / 'professor-provenance.json').read_text())
            for name, record in provenance.items():
                self.assertEqual(record['provided_sha256'], hashlib.sha256(originals[name]).hexdigest())
                adapted = work / name if name.startswith('.') else work / 'scripts' / name
                self.assertEqual(record['adapted_sha256'], hashlib.sha256(adapted.read_bytes()).hexdigest())
            for target, extra, marker in [('dc', ['TECH=saed32psyn'], '-topographical_mode'),
                                           ('rtlarch', [], 'rtl_shell -64bit')]:
                result = subprocess.run(['make', '-n', target, 'OUTPUTDIR=runs/test', *extra],
                                        cwd=work, env={**os.environ, 'WALLY': str(root)},
                                        capture_output=True, text=True, check=True)
                self.assertIn(marker, result.stdout)
                self.assertNotIn('| tee', result.stdout)
            for name in ['synth.tcl', 'synth_rtlarch.tcl']:
                text = (work / 'scripts' / name).read_text()
                self.assertIn('$::env(CAD_IO_DELAY_NS)', text)
                self.assertIn('$::env(CAD_UNCERTAINTY_NS)', text)
                self.assertNotIn('\nquit', text)
        for name, data in originals.items():
            self.assertEqual((ROOT / 'cad_scripts' / name).read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
