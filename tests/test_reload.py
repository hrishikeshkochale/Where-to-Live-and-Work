import os
import sys
import time

from wheretolive import design, reload


def test_process_start_is_in_the_past():
    assert reload.process_start() <= time.time()


def test_changed_files_are_reloaded_in_place(tmp_path):
    before = design.CSS
    pkg = sys.modules["wheretolive"]
    now = time.time()
    assert reload.stale_modules(since=now + 60) == []
    os.utime(design.__file__, (now + 120, now + 120))  # as if a deploy wrote the file after the process started
    try:
        pkg._reloaded_at = now + 60
        assert "design" in reload.stale_modules()
        assert reload.reload_if_changed() is True
        assert sys.modules["wheretolive.design"] is design  # same module object, so imported names stay valid
        assert design.CSS == before
        assert reload.stale_modules(since=now + 180) == []
    finally:
        os.utime(design.__file__, (now, now))
        pkg._reloaded_at = time.time()
