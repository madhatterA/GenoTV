import hashlib
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tool.audit_release_artifact import verify_native


class NativeProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.payload = b"staged native payload"
        self.commit = "a" * 40
        self.recipe = "b" * 64

    def archive(self, source_commit, recipe_tree=None):
        archive_path = self.root / "native.tar.gz"
        manifest = {
            "platform": "android",
            "label": "v0.4-alpha",
            "source_commit": source_commit,
            "recipe_tree_sha256": recipe_tree or self.recipe,
            "files": {"native/libexample.so": hashlib.sha256(self.payload).hexdigest()},
        }
        with tarfile.open(archive_path, "w:gz") as archive:
            import io

            for name, data in (
                ("MANIFEST.json", json.dumps(manifest).encode()),
                ("native/libexample.so", self.payload),
            ):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        Path(f"{archive_path}.sha256").write_text(
            f"{hashlib.sha256(archive_path.read_bytes()).hexdigest()}  {archive_path.name}\n"
        )
        return archive_path

    @patch("tool.audit_release_artifact.ensure_git_commit")
    @patch("tool.audit_release_artifact.recipe_tree_sha256")
    def test_transitive_reupload_uses_manifest_source_recipe(self, recipe_tree, ensure_commit):
        archive = self.archive(self.commit)
        recipe_tree.return_value = self.recipe

        verify_native(archive, "android", "v0.4-alpha", "", allow_android_recipe_delta=True)

        ensure_commit.assert_called_once_with(self.commit)
        recipe_tree.assert_any_call(self.commit)

    @patch("tool.audit_release_artifact.ensure_git_commit")
    @patch("tool.audit_release_artifact.recipe_tree_sha256")
    def test_rejects_transitive_manifest_with_unmatched_recipe(self, recipe_tree, ensure_commit):
        archive = self.archive(self.commit, "c" * 64)
        recipe_tree.return_value = self.recipe

        with self.assertRaisesRegex(RuntimeError, "producer recipe tree does not match its source commit"):
            verify_native(archive, "android", "v0.4-alpha", "", allow_android_recipe_delta=True)

        ensure_commit.assert_called_once_with(self.commit)

    def test_rejects_manifest_source_that_differs_from_producer_run(self):
        archive = self.archive(self.commit)

        with self.assertRaisesRegex(RuntimeError, "source commit does not match its producer run"):
            verify_native(archive, "android", "v0.4-alpha", "d" * 40)

    def test_rejects_forged_manifest_source_commit(self):
        archive = self.archive("not-a-commit")

        with self.assertRaisesRegex(RuntimeError, "native artifact source commit is invalid"):
            verify_native(archive, "android", "v0.4-alpha", "", allow_android_recipe_delta=True)


if __name__ == "__main__":
    unittest.main()
