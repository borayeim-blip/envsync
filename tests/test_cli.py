import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from envsync.cli import main, parse


class EnvSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = self.root / ".env"
        self.example = self.root / ".env.example"

    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def check(self, *args):
        return self.run_cli("check", "--env", str(self.env),
                            "--example", str(self.example), *args)

    def write(self, env, example=""):
        self.env.write_text(env, encoding="utf-8")
        self.example.write_text(example, encoding="utf-8")

    def test_clean(self):
        self.write("export KEY = secret-value # comment\nPORT=80\n", "KEY=\nPORT=\n")
        code, stdout, stderr = self.check("--format", "json")
        self.assertEqual(code, 0)
        self.assertNotIn("secret-value", stdout + stderr)
        self.assertEqual(json.loads(stdout)["empty"], [])

    def test_reports_all_categories_without_values(self):
        self.write("KEY=SECRET-ONE\nKEY=''\nONLY_LOCAL=bare\nBAD SECRET-TWO\n", 
                   "KEY=\nKEY=\nNEEDED=\n!!SECRET-THREE\n")
        code, stdout, stderr = self.check("--format", "json")
        self.assertEqual(code, 1)
        r = json.loads(stdout)
        self.assertEqual(r["missing"], ["NEEDED"])
        self.assertEqual(r["extra"], ["ONLY_LOCAL"])
        self.assertEqual(r["empty"], ["KEY"])
        self.assertEqual(r["duplicates"], {"env":{"KEY":[1,2]}, "example":{"KEY":[1,2]}})
        self.assertEqual(r["malformed"], {"env":[4], "example":[4]})
        self.assertNotIn("SECRET-", stdout + stderr)

    def test_markdown(self):
        self.write("ONE=secret-value\n", "TWO=\n")
        code, stdout, stderr = self.check("--format", "markdown")
        self.assertEqual(code, 1)
        self.assertIn("## Missing", stdout)
        self.assertNotIn("secret-value", stdout + stderr)

    def test_bom_comments_quotes(self):
        self.env.write_bytes(b'\xef\xbb\xbf# comment\r\nexport EMPTY = "" # c\r\nHASH="#secret"\r\nLITERAL=#comment\r\nTOKEN=abc#def\r\n')
        result = parse(self.env)
        self.assertEqual(result.empty, {"EMPTY", "LITERAL"})
        self.assertEqual(result.malformed, [])
        self.assertEqual(set(result.keys), {"EMPTY", "HASH", "LITERAL", "TOKEN"})

    def test_bad_quotes_and_duplicate(self):
        self.write("KEY='abc\n", "KEY=\n")
        self.assertEqual(parse(self.env).malformed, [1])

    def test_multiline_fail_closed(self):
        self.write('KEY="secret\nSECRET_FRAGMENT=more-secret\n"\nOTHER=not-a-secret\n', "KEY=\n")
        code, stdout, stderr = self.check("--format", "json")
        self.assertEqual(code, 1)
        self.assertNotIn("SECRET_FRAGMENT", stdout + stderr)
        self.assertEqual(json.loads(stdout)["malformed"]["env"], [1, 2, 3, 4])

    def test_template(self):
        self.write("Z=secret-value\nA=123\n")
        target = self.root / "new.example"
        code, stdout, stderr = self.run_cli("template", "--env", str(self.env), "--output", str(target))
        self.assertEqual(code, 0)
        self.assertTrue(target.read_text().endswith("Z=\nA=\n"))
        self.assertNotIn("secret-value", target.read_text() + stdout + stderr)

    def test_template_no_overwrite(self):
        self.write("KEY=secret-value\n", "ORIGINAL=preserved")
        code, *_ = self.run_cli("template", "--env", str(self.env), "--output", str(self.example))
        self.assertEqual(code, 2)
        self.assertEqual(self.example.read_text(), "ORIGINAL=preserved")

    def test_template_refuses_invalid_input(self):
        self.write("KEY=one\nKEY=two\n")
        target = self.root / "new.example"
        code, *_ = self.run_cli("template", "--env", str(self.env), "--output", str(target))
        self.assertEqual(code, 1)
        self.assertFalse(target.exists())

    def test_unreadable_and_encoding_error(self):
        self.assertEqual(self.check()[0], 2)
        self.env.write_bytes(b"KEY=\xff")
        self.assertEqual(self.check()[0], 2)

    def test_bad_argument_not_echoed(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as status:
            main(["secret-argument"])
        self.assertEqual(status.exception.code, 2)
        self.assertNotIn("secret-argument", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
