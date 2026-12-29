"""self_test.py: the invented Sam goes the whole way in a temporary copy, and a step that fails says in plain words what helps."""
import contextlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import REPO, Folder, pymupdf  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import build_pdf  # noqa: E402
import self_test  # noqa: E402


@unittest.skipIf(pymupdf is None, "the package pymupdf is not installed")
class SelfTest(Folder):
    def run_it(self, *args, steps=None) -> tuple:
        said = io.StringIO()
        with mock.patch.object(self_test, "STEPS", steps or self_test.STEPS), contextlib.redirect_stdout(said):
            code = self_test.main(list(args))
        return code, said.getvalue()

    @unittest.skipIf(build_pdf.find_program("pdflatex") is None, "LaTeX is not installed on this computer")
    def test_the_whole_way(self):
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertEqual(len(re.findall(r"(?m)^ok ", said)), len(self_test.STEPS))
        self.assertIn("PASS: all", said)

    def test_a_step_that_fails(self):
        def bad(copy):
            copy.call("scripts/lib/day_queue.py", "set", "--url", "https://example.com/nothing", "--stage", "scored", helps="put the job into the queue first")
        code, said = self.run_it("--keep", steps=[("It works", lambda copy: None), ("It fails", bad), ("Never reached", lambda copy: 1 / 0)])
        self.assertEqual(code, 1)
        for says in ("ok    It works", "FAIL  It fails", "ended with 1 instead of 0", "add it first", "What helps: put the job into the queue first", "The copy stays in "):
            self.assertIn(says, said)
        self.assertNotIn("Never reached", said)
        kept = Path(said.split("The copy stays in ")[1].splitlines()[0])
        self.assertTrue((kept / self_test.PACK / "cv.tex").is_file())
        self.assertEqual(sorted(p.name for p in kept.iterdir() if p.is_dir()), [".claude", "cvs", "example", "knowledge", "master-cv", "scripts", "search-and-apply", "state", "templates"])
        self.assertEqual(self_test.safe_json.load(kept / "state/setup.json")["mail"], "none")
        self_test.shutil.rmtree(kept, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
