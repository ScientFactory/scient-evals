"""Offline checks of the safety and parsing rules: python -m unittest discover -s tests"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import rangeparquet as rp
from download import download, folder_problems, text_only
from unittest.mock import patch
from safepaths import package_problem, path_problem
from texinspect import inspect

BODY = "Real text. " * 400


def paper(preamble="", title="A Study of Things", body=BODY):
    return (f"\\documentclass[11pt]{{article}}\n{preamble}\n\\title{{{title}}}\n\\begin{{document}}\n{body}\\end{{document}}").encode()


class Paths(unittest.TestCase):
    def test_unsafe(self):
        for path in ("/etc/passwd", "../x.tex", "a/../../x", "a\\b.tex", "a//b", "C:/x", "nul.tex", "a/COM1", "x.", "a\x00b", "a\u202eb", ".git/config", "a" * 200):
            self.assertIsNotNone(path_problem(path), path)

    def test_safe(self):
        for path in ("main.tex", "Figures/Plot 1.pdf", "sections/é.tex", ".latexmkrc"):
            self.assertIsNone(path_problem(path), path)

    def test_collisions(self):
        self.assertIsNotNone(package_problem(["Fig/a.pdf", "fig/b.pdf"]))
        self.assertIsNotNone(package_problem(["a", "a/b"]))
        self.assertIsNone(package_problem(["Fig/a.pdf", "Fig/b.pdf"]))


class Roots(unittest.TestCase):
    def test_supplement_is_not_primary(self):
        result = inspect({"supplement.tex": paper(body=BODY * 3), "ms.tex": paper()}, "A Study of Things")
        self.assertEqual(result["primary_root"], "ms.tex")

    def test_declared_root_wins(self):
        result = inspect({"a.tex": paper(), "b.tex": paper(), "00README.XXX": b"b.tex toplevelfile\n"}, "Other")
        self.assertEqual((result["primary_root"], result["root_method"]), ("b.tex", "declared-in-00readme"))

    def test_included_body_counts(self):
        result = inspect({"main.tex": paper(body="\\input{sec/one}\n\\input{gone}"), "sec/one.tex": BODY.encode()}, "x")
        self.assertEqual(result["roots"][0]["included_files"], ["sec/one.tex"])
        self.assertEqual(result["roots"][0]["missing_inputs"], ["gone"])

    def test_rejects(self):
        self.assertEqual(inspect({"a.tex": b"%\\documentclass{article}\n\\input harvmac"}, "x")["reject"], "no-latex-root")
        self.assertEqual(inspect({"a.tex": paper(body="Withdrawn.")}, "x")["reject"], "root-body-too-short")

    def test_licence_text(self):
        self.assertEqual(inspect({"a.tex": paper("\\setcopyright{acmlicensed}")}, "x")["licence_conflicts"], ["acm-permission-block"])
        self.assertEqual(inspect({"a.tex": paper("% All rights reserved")}, "x")["licence_conflicts"], [])


class Corpus(unittest.TestCase):
    def test_folder_comparison(self):
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            (folder / "main.tex").write_bytes(b"x")
            listing = [{"path": "main.tex", "size": 1, "sha256": rp.sha256(b"x")}]
            self.assertEqual(folder_problems(folder, listing), [])
            (folder / "main.tex").write_bytes(b"y")
            (folder / "main.aux").write_bytes(b"")
            (folder / "link").symlink_to("/etc")
            self.assertEqual(sorted(p.split(":")[0] for p in folder_problems(folder, listing)), ["changed file", "extra file", "symlink"])

    def test_resume_without_removing_existing_files(self):
        paper = {"source_dir": "example", "segments": [
            {"file": "dummy", "compressed_bytes": 5, "frame_offset": 1}]}
        listing = [{"path": "main.tex", "size": 1, "sha256": rp.sha256(b"x"),
                    "segment": 0, "page_offset": 0}]
        with tempfile.TemporaryDirectory() as name:
            dest = pathlib.Path(name)
            old = dest / "example.partial"
            old.mkdir()
            (old / "keep").write_bytes(b"mine")
            with patch.object(rp, "read_page_prefix", return_value=((1).to_bytes(4, "little") + b"x", 5)) as fetch:
                self.assertEqual(download(paper, listing, dest), "ok")
                self.assertEqual(download(paper, listing, dest), "ok")
                self.assertEqual(fetch.call_count, 1)
            self.assertEqual((old / "keep").read_bytes(), b"mine")
            self.assertEqual((dest / "example/main.tex").read_bytes(), b"x")

    def test_text_only_skips_figures_and_their_downloads(self):
        paper = {"source_dir": "example", "segments": [
            {"file": "figures", "compressed_bytes": 5, "frame_offset": 1}, {"file": "text", "compressed_bytes": 5, "frame_offset": 1}]}
        listing = [{"path": "plot.pdf", "size": 1, "sha256": rp.sha256(b"y"), "segment": 0, "page_offset": 0},
                   {"path": "Main.TEX", "size": 1, "sha256": rp.sha256(b"x"), "segment": 1, "page_offset": 0}]
        with tempfile.TemporaryDirectory() as name:
            with patch.object(rp, "read_page_prefix", return_value=((1).to_bytes(4, "little") + b"x", 5)) as fetch:
                self.assertEqual(download(paper, text_only(listing), pathlib.Path(name)), "ok")
            self.assertEqual([call.args[0] for call in fetch.call_args_list], ["text"])
            self.assertEqual([p.name for p in pathlib.Path(name, "example").iterdir()], ["Main.TEX"])

    def test_slice_checks_length(self):
        page = (3).to_bytes(4, "little") + b"abc"
        self.assertEqual(rp.slice_value(page, 0, 3), b"abc")
        with self.assertRaises(rp.FetchError):
            rp.slice_value(page, 0, 2)


if __name__ == "__main__":
    unittest.main()
