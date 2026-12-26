"""Check the archive linked from the README against the generated demo."""
import unittest
from pathlib import Path
from zipfile import ZipFile


class DownloadTests(unittest.TestCase):
    def test_offline_archive_contains_the_published_demo(self):
        root = Path(__file__).resolve().parents[1]
        with ZipFile(root / "downloads" / "TrialFrontier.zip") as archive:
            self.assertEqual(archive.namelist(), ["TrialFrontier.html"])
            self.assertEqual(archive.read("TrialFrontier.html"),
                             (root / "demo" / "TrialFrontier.html").read_bytes())


if __name__ == "__main__":
    unittest.main()
