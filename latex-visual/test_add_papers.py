"""Offline: python3 -B -m unittest discover -s latex-visual"""
import gzip
import io
import tarfile
import unittest

import add_papers as ap


def package(members):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in members:
            info = tarfile.TarInfo(name)
            if data is None:
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class Unpack(unittest.TestCase):
    def test_archive_and_single_file(self):
        self.assertEqual(ap.unpack(package([("./main.tex", b"a"), ("fig/x.pdf", b"b")])), {"main.tex": b"a", "fig/x.pdf": b"b"})
        self.assertEqual(ap.unpack(gzip.compress(b"\\documentclass{article}")), {"main.tex": b"\\documentclass{article}"})

    def test_refuses_unsafe_packages(self):
        for members in ([("../x.tex", b"a")], [("/etc/x", b"a")], [("link", None)], [("a.tex", b"1"), ("A.tex", b"2")]):
            with self.assertRaises(ValueError):
                ap.unpack(package(members))
        with self.assertRaises(ValueError):
            ap.unpack(b"%PDF-1.5")

    def test_ids_need_a_version(self):
        for good in ("2401.01234v1", "hep-th/9901001v2", "math.AG/0301001v1"):
            self.assertTrue(ap.ID.fullmatch(good))
        for bad in ("2401.01234", "2401.01234v0", "../x", "2401.01234v1/.."):
            self.assertFalse(ap.ID.fullmatch(bad))


if __name__ == "__main__":
    unittest.main()
