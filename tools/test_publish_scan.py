import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("publish_scan.py").resolve()
NAME = "baleti"
EMAIL = "baleti@users.noreply.github.com"


class PublishScanTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.patterns = Path(scratch.name) / "forbidden.txt"
        self.patterns.write_text("# fixture\n\nFakePublishMarker\n", encoding="utf-8")
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": NAME,
            "GIT_AUTHOR_EMAIL": EMAIL,
            "GIT_COMMITTER_NAME": NAME,
            "GIT_COMMITTER_EMAIL": EMAIL,
            "RVT_SCAN_PATTERNS": str(self.patterns),
        }
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-qm", "Initial commit")

    def run_command(self, *args, **kwargs):
        kwargs.setdefault("env", self.env)
        return subprocess.run(args, cwd=self.repo, capture_output=True, text=True, **kwargs)

    def git(self, *args, **kwargs):
        return self.run_command("git", *args, check=True, **kwargs).stdout.strip()

    def scan(self, *args, patterns=True):
        options = ["--patterns", str(self.patterns)] if patterns else []
        return self.run_command(sys.executable, str(SCRIPT), *options, *args)

    def stage(self, content):
        (self.repo / "file.txt").write_text(content + "\n", encoding="utf-8")
        self.git("add", "file.txt")

    def assert_caught(self, result, secret, location):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(location, result.stdout)
        self.assertIn("***", result.stdout)
        self.assertNotIn(secret, result.stdout + result.stderr)

    def test_range_flags_each_kind_of_added_content(self):
        for secret, patterns in (
            ("FAKEPUBLISHMARKER", True),
            ("172.31.4.5", False),
            ("someone@example.com", False),
        ):
            with self.subTest(secret=secret):
                self.stage(f"Added {secret}")
                self.git("commit", "-qm", "Update file")
                self.assert_caught(
                    self.scan("--range", "HEAD^..HEAD", patterns=patterns), secret, "file.txt:1:"
                )

    def test_clean_commit_passes(self):
        self.stage("baleti@users.noreply.github.com, reader@example.invalid, 172.32.4.5")
        self.git("commit", "-qm", "Clean commit")
        result = self.scan("--range", "HEAD^..HEAD")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "Findings: 0")

    def test_commit_message_and_identity_are_redacted(self):
        self.git(
            "commit", "--allow-empty", "-qm", "FakePublishMarker",
            env={**self.env, "GIT_COMMITTER_NAME": "Unexpected Name"},
        )
        result = self.scan("--range", "HEAD^..HEAD")
        self.assert_caught(result, "FakePublishMarker", "/message:1:")
        self.assert_caught(result, "Unexpected Name", "/committer:1:")
        self.assertIn("Findings: 2", result.stdout)

    def test_staged_scans_additions_only_and_tree_skips_binary(self):
        self.stage("10.1.2.3")
        self.git("commit", "-qm", "Baseline")
        self.stage("ordinary text")
        (self.repo / "binary").write_bytes(b"\0FakePublishMarker")
        self.git("add", "binary")
        self.assertEqual(self.scan("--staged").returncode, 0)
        self.assertEqual(self.scan("--tree", ".").returncode, 0)
        self.stage("192." + "168.1.2")
        for mode in (("--staged",), ("--tree", ".")):
            self.assert_caught(self.scan(*mode), "192." + "168.1.2", "file.txt:1:")

    def test_pre_push_blocks_new_branch_and_allows_deletion(self):
        installed = self.scan("--install-hook")
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        self.stage("FakePublishMarker")
        self.git("commit", "-qm", "Update file")
        head = self.git("rev-parse", "HEAD")
        ref = "refs/heads/topic"
        zero = "0" * len(head)
        hook = str(self.repo / ".git/hooks/pre-push")
        blocked = self.run_command(hook, input=f"{ref} {head} {ref} {zero}\n")
        self.assertEqual(blocked.returncode, 1, blocked.stderr)
        self.assertIn("file.txt:1: ***", blocked.stderr)
        self.assertIn("Push blocked", blocked.stderr)
        deletion = self.run_command(hook, input=f"(delete) {zero} {ref} {head}\n")
        self.assertEqual(deletion.returncode, 0, deletion.stderr)


if __name__ == "__main__":
    unittest.main()
