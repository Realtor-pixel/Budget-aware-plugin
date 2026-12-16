import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from noteshelf import report, settings
from noteshelf.__main__ import main


class NoteshelfTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"NOTESHELF_PATH": os.path.join(tmp.name, "n.json")})
        env.start()
        self.addCleanup(env.stop)

    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(list(argv))
        return out.getvalue().splitlines()

    def test_add_then_list(self):
        self.run_main("add", "Buy milk", "--tag", "home")
        self.run_main("add", "Call Ada")
        self.assertEqual(self.run_main("list"), ["1. Buy milk #home", "2. Call Ada"])

    def test_long_lists_are_cut(self):
        notes = [{"id": i, "text": "n", "tags": []} for i in (1, 2, 3)]
        self.assertEqual(report.lines(notes, 2), ["1. n", "2. n", "(1 more)"])

    def test_bad_page_size_is_ignored(self):
        with mock.patch.dict(os.environ, {"NOTESHELF_PAGE_SIZE": "lots"}):
            self.assertEqual(settings.page_size(), 20)


if __name__ == "__main__":
    unittest.main()
