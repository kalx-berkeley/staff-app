"""Tests for install.py: Node updates, settings, and what happens on failure."""

import datetime
import hashlib
import io
import json
import os
import sqlite3
import tarfile
import urllib.error
from pathlib import Path

import pytest

import install
from conftest import write_env
from deploy_common import get_environment, read_state


def fake_node(home: Path, version: str) -> Path:
    """Make an installed Node directory."""
    directory = home / "opt" / f"node-{version}-linux-x64"
    (directory / "bin").mkdir(parents=True)
    (directory / "bin" / "node").write_text("")
    return directory


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class NodeIndex:
    """A fake nodejs.org release list, and the requests made for it."""

    def __init__(self) -> None:
        self.releases = [
            {"version": "v28.0.0", "files": ["linux-x64"]},
            {"version": "v26.2.1", "files": ["linux-x64"]},
            {"version": "v26.2.0", "files": ["linux-x64"]},
        ]
        self.offline = False
        self.requests: list[str] = []


@pytest.fixture
def node_index(monkeypatch: pytest.MonkeyPatch) -> NodeIndex:
    """Serve a Node release list, and record installs instead of downloading."""
    index = NodeIndex()

    def urlopen(request, timeout=None):
        index.requests.append(request.full_url)
        if index.offline:
            raise urllib.error.URLError("offline")
        return FakeResponse(json.dumps(index.releases).encode())

    monkeypatch.setattr(install.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(install.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(
        install, "install_node", lambda version: fake_node(Path.home(), version)
    )
    return index


def test_ensure_node_installs_the_newest_of_the_major(home, node_index):
    assert install.ensure_node(26) == home / "opt" / "node-v26.2.1-linux-x64" / "bin"


def test_ensure_node_checks_at_most_once_a_day(home, node_index):
    install.ensure_node(26)
    install.ensure_node(26)
    assert len(node_index.requests) == 1


def test_ensure_node_keeps_two_versions(home, node_index):
    for version in ("v26.0.0", "v26.1.0", "v26.2.0"):
        fake_node(home, version)
    install.ensure_node(26)
    assert sorted(path.name for path in (home / "opt").glob("node-*")) == [
        "node-v26.2.0-linux-x64",
        "node-v26.2.1-linux-x64",
    ]


def test_ensure_node_uses_what_is_installed_when_offline(home, node_index):
    fake_node(home, "v26.1.0")
    node_index.offline = True
    assert install.ensure_node(26) == home / "opt" / "node-v26.1.0-linux-x64" / "bin"


def test_ensure_node_fails_offline_with_nothing_installed(home, node_index):
    node_index.offline = True
    with pytest.raises(RuntimeError, match="No Node 26 is installed"):
        install.ensure_node(26)


def test_install_node_rejects_a_bad_checksum(home, monkeypatch):
    (home / "opt").mkdir()
    name = "node-v26.2.1-linux-x64"
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        info = tarfile.TarInfo(f"{name}/bin/node")
        archive.addfile(info, io.BytesIO(b""))
    good = hashlib.sha256(payload.getvalue()).hexdigest()

    def download(url: str, destination: Path) -> None:
        if url.endswith("SHASUMS256.txt"):
            destination.write_text(f"{checksum}  {name}.tar.gz\n")
        else:
            destination.write_bytes(payload.getvalue())

    monkeypatch.setattr(install, "download", download)
    checksum = "0" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        install.install_node("v26.2.1")
    assert not (home / "opt" / name).exists()

    checksum = good
    assert install.install_node("v26.2.1") == home / "opt" / name
    assert (home / "opt" / name / "bin" / "node").exists()


def test_set_app_version_replaces_only_that_line(home):
    path = write_env(
        home, "staging", "WEBMASTER_EMAIL=web@example.com\nAPP_VERSION=old\nX=1\n"
    )
    install.set_app_version(get_environment("staging"), "new")
    assert path.read_text() == "WEBMASTER_EMAIL=web@example.com\nAPP_VERSION=new\nX=1\n"
    assert path.stat().st_mode & 0o777 == 0o600


def test_set_app_version_adds_a_missing_line(home):
    path = write_env(home, "staging", "X=1\n")
    install.set_app_version(get_environment("staging"), "new")
    assert path.read_text() == "X=1\nAPP_VERSION=new\n"


def test_backup_database_copies_the_data(home):
    data = home / "staff-app-production" / "backend" / "data"
    data.mkdir(parents=True)
    with sqlite3.connect(data / "staff-app.db") as connection:
        connection.execute("create table shows (name text)")
        connection.execute("insert into shows values ('Rhye')")
    backup = install.backup_database(get_environment("production"))
    with sqlite3.connect(backup) as connection:
        assert connection.execute("select name from shows").fetchall() == [("Rhye",)]


def make_backups(data: Path, *names: str) -> None:
    data.mkdir(parents=True, exist_ok=True)
    for name in names:
        (data / name).write_text("")


NOW = datetime.datetime(2026, 11, 11, 4, 0, 0)


def test_prune_backups_keeps_recent_backups_and_deletes_old_ones(tmp_path):
    data = tmp_path / "data"
    make_backups(
        data,
        "backup_20261110_035100.db",
        "backup_20261105_035100.db",
        "backup_20261001_035100.db",
        "backup_20260901_035100.db",
    )
    deleted = install.prune_backups(data, install.BackupRetention(days=7, minimum=1), NOW)
    assert sorted(p.name for p in deleted) == [
        "backup_20260901_035100.db",
        "backup_20261001_035100.db",
    ]
    assert sorted(p.name for p in data.iterdir()) == [
        "backup_20261105_035100.db",
        "backup_20261110_035100.db",
    ]


def test_prune_backups_keeps_the_newest_however_old(tmp_path):
    data = tmp_path / "data"
    make_backups(
        data,
        "backup_20260101_035100.db",
        "backup_20260201_035100.db",
        "backup_20260301_035100.db",
    )
    install.prune_backups(data, install.BackupRetention(days=7, minimum=2), NOW)
    assert sorted(p.name for p in data.iterdir()) == [
        "backup_20260201_035100.db",
        "backup_20260301_035100.db",
    ]


def test_prune_backups_leaves_other_files_alone(tmp_path):
    data = tmp_path / "data"
    make_backups(
        data,
        "staff-app.db",
        "staff-app.db-wal",
        "backup_20200101_000000.db.gz",
        "backup_old.db",
        "backup_20201301_000000.db",
        "backup_20200101_000000.db",
    )
    deleted = install.prune_backups(data, install.BackupRetention(days=7, minimum=0), NOW)
    assert [p.name for p in deleted] == ["backup_20200101_000000.db"]
    assert (data / "staff-app.db").exists()
    assert (data / "backup_20201301_000000.db").exists()


def test_prune_backups_uses_the_name_not_the_file_time(tmp_path):
    data = tmp_path / "data"
    # Copying the folder gives every file a new modification time
    make_backups(data, "backup_20200101_000000.db")
    install.prune_backups(data, install.BackupRetention(days=7, minimum=0), NOW)
    assert list(data.iterdir()) == []


def test_backup_database_deletes_old_backups_but_keeps_the_new_one(home):
    data = home / "staff-app-staging" / "backend" / "data"
    make_backups(data, *(f"backup_2020010{day}_000000.db" for day in range(1, 8)))
    with sqlite3.connect(data / "staff-app.db") as connection:
        connection.execute("create table shows (name text)")
    backup = install.backup_database(get_environment("staging"))
    backups = sorted(p.name for p in data.glob("backup_*.db"))
    minimum = install.BACKUP_RETENTION["staging"].minimum
    assert len(backups) == minimum
    assert backup.name in backups


def test_backup_database_carries_on_when_pruning_fails(home, monkeypatch):
    data = home / "staff-app-production" / "backend" / "data"
    data.mkdir(parents=True)
    sqlite3.connect(data / "staff-app.db").close()

    def broken(*args):
        raise PermissionError("read-only")

    monkeypatch.setattr(install, "prune_backups", broken)
    assert install.backup_database(get_environment("production")).exists()


def test_every_environment_has_a_backup_retention():
    assert set(install.BACKUP_RETENTION) == {"staging", "production"}
    for retention in install.BACKUP_RETENTION.values():
        assert retention.minimum >= 1  # a rollback needs the newest


def test_production_installs_its_own_units_and_the_shared_templates():
    assert install.units_for(get_environment("production")) == [
        "staff-app-backend-production.service",
        "staff-app-deploy-production.timer",
        "staff-app-deploy@.service",
        "staff-app-deploy-failed@.service",
    ]
    assert install.units_for(get_environment("staging")) == [
        "staff-app-backend-staging.service",
        "staff-app-deploy-staging.timer",
    ]


def test_every_installed_unit_exists_in_the_repo():
    systemd = Path(__file__).resolve().parents[2] / "systemd"
    for environment in ("staging", "production"):
        for name in install.units_for(get_environment(environment)):
            assert (systemd / name).exists(), name


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace each install step with a recorder."""
    calls: list[str] = []
    monkeypatch.setattr(install, "fetch_lfs_files", lambda *a: calls.append("lfs"))
    monkeypatch.setattr(install, "build_frontend", lambda *a: calls.append("build"))
    monkeypatch.setattr(install, "backup_database", lambda *a: calls.append("backup"))
    monkeypatch.setattr(
        install,
        "take_snapshot",
        lambda *a: calls.append("snapshot") or install.Snapshot(Path()),
    )
    monkeypatch.setattr(install, "install", lambda *a: calls.append("install"))
    monkeypatch.setattr(
        install, "rollback", lambda *a: calls.append("rollback") or "Rolled back fine."
    )
    monkeypatch.setattr(install, "finish", lambda *a: calls.append("finish"))
    monkeypatch.setattr(install.os, "chmod", lambda *a: None)
    return calls


def run_install(environment: str) -> int:
    return install.main([environment, "--version", "v2", "--previous", "v1"])


def test_production_install_runs_every_step(steps):
    assert run_install("production") == 0
    assert steps == ["lfs", "build", "backup", "snapshot", "install", "finish"]


def test_staging_takes_no_snapshot(steps):
    assert run_install("staging") == 0
    assert steps == ["lfs", "build", "backup", "install", "finish"]


def test_a_failed_production_install_rolls_back(steps, monkeypatch):
    def broken(*args):
        steps.append("install")
        raise RuntimeError("alembic exploded")

    monkeypatch.setattr(install, "install", broken)
    assert run_install("production") == 1
    assert steps == ["lfs", "build", "backup", "snapshot", "install", "rollback"]
    reason = read_state(get_environment("production"), "last-failure")
    assert "alembic exploded" in reason and "Rolled back fine." in reason


def test_a_failed_staging_install_is_left_as_it_is(steps, monkeypatch):
    def broken(*args):
        steps.append("install")
        raise RuntimeError("alembic exploded")

    monkeypatch.setattr(install, "install", broken)
    assert run_install("staging") == 1
    assert "rollback" not in steps
    assert "left as it is" in read_state(get_environment("staging"), "last-failure")


def test_a_failed_build_changes_nothing(steps, monkeypatch):
    def broken(*args):
        raise RuntimeError("npm ci failed")

    monkeypatch.setattr(install, "build_frontend", broken)
    assert run_install("production") == 1
    assert steps == ["lfs"]
    reason = read_state(get_environment("production"), "last-failure")
    assert "nothing was changed and v1 is still live" in reason
    assert "building the frontend" in reason


def test_finish_records_the_version_and_updates_the_stable_scripts(home, monkeypatch):
    emails = []
    monkeypatch.setattr(install, "send_email", lambda *args: emails.append(args[1]))
    source = Path(__file__).resolve().parents[2]
    install.finish(source, get_environment("production"), "v2")
    assert (home / "staff-app-production" / "DEPLOYED_VERSION").read_text() == "v2\n"
    for name in install.STABLE_FILES:
        assert (home / "staff-app-deploy" / "production" / name).exists()
    assert emails == ["[KALX Staff App] v2 deployed to production"]


def test_today_is_used_for_the_daily_node_check(home, node_index):
    install.ensure_node(26)
    assert (home / "opt" / ".checked-node-26").read_text().strip() == (
        datetime.date.today().isoformat()
    )


def test_a_snapshot_of_a_new_environment_is_empty(home):
    snapshot = install.take_snapshot(get_environment("production"))
    assert list((snapshot.directory / "backend").iterdir()) == []
    assert list((snapshot.directory / "dist").iterdir()) == []
    assert list((snapshot.directory / "guide").iterdir()) == []
    assert snapshot.units == []


def test_rsync_removes_folders_left_holding_only_caches(tmp_path):
    source = tmp_path / "source"
    (source / "app" / "common").mkdir(parents=True)
    (source / "app" / "common" / "users.py").write_text("")
    live = tmp_path / "live"
    for path in (
        "app/routers/__pycache__/old.cpython-312.pyc",
        "app/common/__pycache__/users.cpython-312.pyc",
        "venv/bin/python",
        "data/staff-app.db",
        ".env",
    ):
        (live / path).parent.mkdir(parents=True, exist_ok=True)
        (live / path).write_text("keep?")
    install.rsync(source, live, install.BACKEND_RSYNC_FILTERS)
    assert not (live / "app" / "routers").exists()
    for kept in ("venv/bin/python", "data/staff-app.db", ".env", "app/common/users.py"):
        assert (live / kept).exists(), kept


def test_a_failed_lfs_download_changes_nothing(steps, monkeypatch):
    def broken(*args):
        raise RuntimeError("GitHub's LFS has no download")

    monkeypatch.setattr(install, "fetch_lfs_files", broken)
    assert run_install("production") == 1
    assert steps == []
    reason = read_state(get_environment("production"), "last-failure")
    assert "nothing was changed and v1 is still live" in reason
    assert "LFS has no download" in reason


def lfs_pointer(content: bytes) -> bytes:
    """The pointer file git archive leaves for an LFS file."""
    return (
        b"version https://git-lfs.github.com/spec/v1\n"
        b"oid sha256:" + hashlib.sha256(content).hexdigest().encode() + b"\n"
        b"size " + str(len(content)).encode() + b"\n"
    )


class LfsServer:
    """A fake GitHub LFS batch API and download host, and the requests made."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.batches: list[list[str]] = []
        self.downloads: list[str] = []
        # Served in place of a file's content, to test the checksum
        self.corrupt: set[str] = set()

    def add(self, content: bytes) -> bytes:
        self.files[hashlib.sha256(content).hexdigest()] = content
        return lfs_pointer(content)

    def urlopen(self, request, timeout=None):
        url = request.full_url
        if url.endswith("/info/lfs/objects/batch"):
            assert request.get_method() == "POST"
            asked = json.loads(request.data)["objects"]
            self.batches.append([o["oid"] for o in asked])
            objects = []
            for o in asked:
                if o["oid"] in self.files:
                    href = f"https://lfs.example/{o['oid']}"
                    objects.append(
                        {**o, "actions": {"download": {"href": href, "header": {"X": "1"}}}}
                    )
                else:
                    objects.append(
                        {**o, "error": {"code": 404, "message": "Object does not exist"}}
                    )
            return FakeResponse(json.dumps({"objects": objects}).encode())
        oid = url.rsplit("/", 1)[-1]
        assert request.get_header("X") == "1"
        self.downloads.append(oid)
        return FakeResponse(b"not the clip" if oid in self.corrupt else self.files[oid])


@pytest.fixture
def lfs(monkeypatch: pytest.MonkeyPatch) -> LfsServer:
    """Serve LFS files from memory instead of GitHub."""
    server = LfsServer()
    monkeypatch.setattr(install.urllib.request, "urlopen", server.urlopen)
    monkeypatch.setattr(install, "repo_slug", lambda: "kalx-berkeley/staff-app")
    return server


def make_build(home: Path, files: dict[str, bytes]) -> Path:
    """Make a build directory holding some files."""
    source = home / "staff-app-build" / "staging"
    for name, content in files.items():
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_bytes(content)
    return source


def test_find_lfs_pointers_finds_only_pointer_files(home):
    source = make_build(
        home,
        {
            "guide/public/clips/a/desktop.mp4": lfs_pointer(b"a video"),
            "guide/README.md": b"version https://git-lfs.github.com/spec/v1 is mentioned",
            "frontend/big.bin": lfs_pointer(b"x") + b" " * 2000,
        },
    )
    pointers = install.find_lfs_pointers(source)
    assert [p.path for p in pointers] == [source / "guide/public/clips/a/desktop.mp4"]
    assert pointers[0].size == len(b"a video")


def test_fetch_lfs_files_puts_each_file_in_place(home, lfs):
    source = make_build(
        home,
        {
            "guide/public/clips/a/desktop.mp4": lfs.add(b"video a"),
            "guide/public/clips/b/desktop.mp4": lfs.add(b"video b"),
            # The same file twice is downloaded once
            "guide/public/clips/b/phone.mp4": lfs.add(b"video b"),
            "guide/src/index.md": b"# Not LFS",
        },
    )
    install.fetch_lfs_files(source)
    clips = source / "guide/public/clips"
    assert (clips / "a/desktop.mp4").read_bytes() == b"video a"
    assert (clips / "b/desktop.mp4").read_bytes() == b"video b"
    assert (clips / "b/phone.mp4").read_bytes() == b"video b"
    assert (source / "guide/src/index.md").read_bytes() == b"# Not LFS"
    assert len(lfs.batches) == 1 and len(lfs.downloads) == 2


def test_fetch_lfs_files_downloads_each_file_once_for_both_environments(home, lfs):
    pointer = lfs.add(b"video a")
    install.fetch_lfs_files(make_build(home, {"a.mp4": pointer}))
    production = home / "staff-app-build" / "production"
    production.mkdir()
    (production / "a.mp4").write_bytes(pointer)
    install.fetch_lfs_files(production)
    assert (production / "a.mp4").read_bytes() == b"video a"
    assert len(lfs.downloads) == 1 and len(lfs.batches) == 1


def test_fetch_lfs_files_asks_github_in_batches(home, lfs, monkeypatch):
    monkeypatch.setattr(install, "LFS_BATCH_SIZE", 2)
    source = make_build(
        home, {f"{n}.mp4": lfs.add(f"video {n}".encode()) for n in range(5)}
    )
    install.fetch_lfs_files(source)
    assert [len(batch) for batch in lfs.batches] == [2, 2, 1]
    assert (source / "4.mp4").read_bytes() == b"video 4"


def test_fetch_lfs_files_makes_no_request_without_pointers(home, lfs):
    install.fetch_lfs_files(make_build(home, {"a.txt": b"hello"}))
    assert lfs.batches == [] and not install.lfs_cache().exists()


def test_fetch_lfs_files_rejects_a_bad_checksum(home, lfs):
    pointer = lfs.add(b"video a")
    lfs.corrupt.add(hashlib.sha256(b"video a").hexdigest())
    source = make_build(home, {"a.mp4": pointer})
    with pytest.raises(ValueError, match="SHA-256"):
        install.fetch_lfs_files(source)
    assert [p.name for p in install.lfs_cache().iterdir()] == [".lock"]
    assert (source / "a.mp4").read_bytes() == pointer


def test_fetch_lfs_files_fails_when_github_has_no_file(home, lfs):
    source = make_build(home, {"guide/a.mp4": lfs_pointer(b"never pushed")})
    with pytest.raises(RuntimeError, match=r"a\.mp4 \(Object does not exist\)"):
        install.fetch_lfs_files(source)


def test_prune_lfs_cache_deletes_only_files_unused_for_a_month(tmp_path):
    cache = tmp_path / "lfs-cache"
    cache.mkdir()

    old = time_ago(install.LFS_CACHE_DAYS + 1)
    recent = time_ago(install.LFS_CACHE_DAYS - 1)
    for name, when in (
        ("a" * 64, old),
        ("b" * 64, recent),
        (".download-x", old),
        (".lock", old),
        ("notes.txt", old),
    ):
        (cache / name).write_text("")
        os.utime(cache / name, (when, when))
    deleted = install.prune_lfs_cache(cache)
    assert sorted(p.name for p in deleted) == [".download-x", "a" * 64]
    assert sorted(p.name for p in cache.iterdir()) == [".lock", "b" * 64, "notes.txt"]


def time_ago(days: int) -> float:
    return (datetime.datetime.now() - datetime.timedelta(days=days)).timestamp()
