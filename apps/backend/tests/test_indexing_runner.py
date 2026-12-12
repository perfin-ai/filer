import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from filer_backend.indexing import runner
from filer_backend.storage.db import Base


class ReindexTests(unittest.TestCase):
    def test_rehash_only_when_size_or_mtime_changes(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        with (
            TemporaryDirectory() as directory,
            patch.object(runner, "get_session", sessionmaker(engine)),
            patch.object(runner, "_index_content"),
            patch.object(runner.vectors, "ensure_fts_index"),
            patch.object(runner, "hash_file", wraps=runner.hash_file) as digest,
        ):
            root = Path(directory)
            path = root / "note.txt"
            path.write_bytes(b"one")
            runner.run_index(root, "first")
            digest.reset_mock()

            # Each run opens a fresh session and reads the stored timestamp.
            runner.run_index(root, "unchanged")
            digest.assert_not_called()

            later = path.stat().st_mtime_ns + 2_000_000_000
            path.write_bytes(b"two")
            os.utime(path, ns=(later, later))
            runner.run_index(root, "new-mtime")
            digest.assert_called_once_with(path)
            digest.reset_mock()

            path.write_bytes(b"three")
            os.utime(path, ns=(later, later))
            runner.run_index(root, "new-size")
            digest.assert_called_once_with(path)
