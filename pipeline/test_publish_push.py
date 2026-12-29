"""publish_push.sh against real local git repos: no network, no Airtable."""
import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).with_name("publish_push.sh")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def clone(tmp_path, name):
    git(tmp_path, "clone", "-q", "origin.git", name)
    d = tmp_path / name
    git(d, "config", "user.name", "t")
    git(d, "config", "user.email", "t@example.org")
    return d


def push_file(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    git(repo, "add", path)
    git(repo, "commit", "-q", "-m", f"write {path}")
    git(repo, "push", "-q", "origin", "HEAD:main")


def setup(tmp_path):
    git(tmp_path, "init", "-q", "--bare", "-b", "main", "origin.git")
    push_file(clone(tmp_path, "seed"), "bookings/a/data.js", "old\n")
    return clone(tmp_path, "run"), clone(tmp_path, "other")


def publish(tmp_path, run, *regen):
    out = tmp_path / "out"
    env = {**os.environ, "GITHUB_OUTPUT": str(out), "PUSH_BACKOFF": "0"}
    r = subprocess.run(["bash", str(SCRIPT), "bookings/", "Publish", *regen],
                       cwd=run, env=env, capture_output=True, text=True)
    return r, (out.read_text() if out.exists() else "")


def on_main(tmp_path, path):
    return git(tmp_path / "origin.git", "show", f"main:{path}")


def test_another_booking_pushed_first(tmp_path):
    run, other = setup(tmp_path)
    (run / "bookings/a/data.js").write_text("mine\n")
    push_file(other, "bookings/b/data.js", "theirs\n")
    r, out = publish(tmp_path, run, "false")
    assert r.returncode == 0 and "pushed=true" in out, r.stdout + r.stderr
    assert on_main(tmp_path, "bookings/a/data.js") == "mine\n"
    assert on_main(tmp_path, "bookings/b/data.js") == "theirs\n"


def test_conflict_regenerates_on_new_main(tmp_path):
    run, other = setup(tmp_path)
    (run / "bookings/a/data.js").write_text("stale\n")
    push_file(other, "bookings/a/data.js", "theirs\n")
    r, out = publish(tmp_path, run, "bash", "-c", "echo regenerated > bookings/a/data.js")
    assert r.returncode == 0 and "pushed=true" in out, r.stdout + r.stderr
    assert on_main(tmp_path, "bookings/a/data.js") == "regenerated\n"


def test_failed_regeneration_leaves_main_alone(tmp_path):
    run, other = setup(tmp_path)
    (run / "bookings/a/data.js").write_text("stale\n")
    push_file(other, "bookings/a/data.js", "theirs\n")
    r, out = publish(tmp_path, run, "false")
    assert r.returncode == 1 and "pushed=true" not in out
    assert on_main(tmp_path, "bookings/a/data.js") == "theirs\n"


def test_nothing_to_publish(tmp_path):
    run, _ = setup(tmp_path)
    r, out = publish(tmp_path, run, "false")
    assert r.returncode == 0 and "pushed=false" in out
