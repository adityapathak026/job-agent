import os

from app.browser.session import profile_pids, reclaim_profile


def test_reclaim_removes_stale_lock_files_and_finds_no_processes(tmp_path):
    prof = tmp_path / "browser"
    prof.mkdir()
    (prof / "SingletonLock").symlink_to("host-999999")
    (prof / "SingletonSocket").write_text("")
    (prof / "SingletonCookie").write_text("1")
    assert profile_pids(prof) == []
    assert reclaim_profile(prof) == 0
    assert not (prof / "SingletonLock").exists() and not (prof / "SingletonSocket").exists() and not (prof / "SingletonCookie").exists()


def test_profile_pids_never_returns_self(tmp_path):
    assert os.getpid() not in profile_pids(tmp_path / "nope")
