"""The manifest gate: an experiment may not touch data it cannot account for."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from rcf.manifest import ManifestError, load, require, summary, verify


def write_fixture(root: Path, payload: bytes = b"col\n1\n") -> dict:
    data = root / "data" / "dx"
    data.mkdir(parents=True)
    (data / "file.csv").write_bytes(payload)
    manifest = {
        "dx": {
            "name": "fixture",
            "licence": "test",
            "files": [
                {
                    "path": "data/dx/file.csv",
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            ],
        }
    }
    path = root / "data" / "manifest.json"
    path.write_text(json.dumps(manifest))
    return {"manifest": manifest, "path": path}


class Gate(unittest.TestCase):
    def test_require_refuses_an_unrecorded_dataset(self):
        with tempfile.TemporaryDirectory() as scratch:
            fixture = write_fixture(Path(scratch))
            self.assertEqual(require("dx", fixture["path"])["name"], "fixture")
            with self.assertRaises(ManifestError):
                require("dz", fixture["path"])

    def test_missing_manifest_says_how_to_make_one(self):
        with tempfile.TemporaryDirectory() as scratch:
            with self.assertRaises(ManifestError) as caught:
                load(Path(scratch) / "nope.json")
            self.assertIn("fetch_datasets", str(caught.exception))

    def test_matching_bytes_pass(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            fixture = write_fixture(root)
            self.assertEqual(verify(root, fixture["manifest"]), [])

    def test_changed_bytes_are_caught(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            fixture = write_fixture(root)
            (root / "data/dx/file.csv").write_bytes(b"col\n2\n")
            problems = verify(root, fixture["manifest"])
            self.assertEqual(len(problems), 1)
            self.assertIn("does not match", problems[0])

    def test_missing_file_is_caught(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            fixture = write_fixture(root)
            (root / "data/dx/file.csv").unlink()
            self.assertIn("missing", verify(root, fixture["manifest"])[0])

    def test_summary_lists_the_entry(self):
        with tempfile.TemporaryDirectory() as scratch:
            fixture = write_fixture(Path(scratch))
            text = summary(fixture["manifest"])
            self.assertIn("dx", text)
            self.assertIn("test", text)


if __name__ == "__main__":
    unittest.main()
