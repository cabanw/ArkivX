"""Tests for the parts of the GUI module that do not need a display.

Run from the repository root:
    python -m unittest discover -s tests -v
"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from arkivx import __version__, app, cli  # noqa: E402
from test_core import BaseTemporal  # noqa: E402


class TestHelpMenu(unittest.TestCase):
    def test_bug_report_goes_to_support_email(self):
        enlace = app.bug_report_mailto()
        self.assertTrue(enlace.startswith(f"mailto:{app.SUPPORT_EMAIL}?"))

    def test_bug_report_includes_version_but_no_user_paths(self):
        texto = unquote(app.bug_report_mailto())
        self.assertIn(__version__, texto)
        self.assertNotIn(str(Path.home()), texto)
        self.assertNotIn(str(Path.cwd()), texto)

    def test_links_use_https(self):
        for url in (app.URL_GUIDE, app.URL_PRIVACY, app.URL_SUPPORT):
            self.assertTrue(url.startswith("https://"), url)

    def test_dark_mode_check_never_raises(self):
        self.assertIsInstance(app.windows_dark_mode(), bool)


class TestPlural(unittest.TestCase):
    def test_singular_and_plural(self):
        self.assertEqual(app.count(1), "1 file")
        self.assertEqual(app.count(0), "0 files")
        self.assertEqual(app.count(3, "group"), "3 groups")
        self.assertEqual(cli._n(1), "1 file")


class TestCliHistory(BaseTemporal):
    def test_history_command_and_spanish_alias(self):
        for comando in ("history", "historial"):
            salida = io.StringIO()
            with redirect_stdout(salida):
                codigo = cli.main([comando])
            self.assertEqual(codigo, 0)
            self.assertIn("The history is empty.", salida.getvalue())

    def test_history_shows_session_type_in_english(self):
        self.escribir("foto.jpg", b"x")
        cli.main(["organize", str(self.trabajo), "--apply"])
        salida = io.StringIO()
        with redirect_stdout(salida):
            cli.main(["history"])
        self.assertIn("organize", salida.getvalue())
        self.assertNotIn("organizar", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
