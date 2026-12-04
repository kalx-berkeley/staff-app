#!/usr/bin/env python3
"""
Install the code this file came with into an environment.

``fetch.py`` runs this from the build directory it has just filled, so an
install change takes effect on the deploy that ships it. It:

1. downloads the Git LFS files (the KALX Staff Guide's clips) that
   ``git archive`` left as pointers, makes sure Node is current, and builds the
   frontend and the KALX Staff Guide;
2. backs up the database, and deletes old backups;
3. copies the backend, frontend and guide into place, installs the backend's
   dependencies and runs the migrations;
4. sets ``APP_VERSION``, updates the systemd units and restarts the backend;
5. checks the backend is healthy, then records the new version.

Nothing on the server changes until step 2. If anything from step 3 on fails
in production, it rolls production back to what was live before. Staging is
left as it is for someone to look at.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from deploy_common import (
    BACKEND_RSYNC_FILTERS,
    Environment,
    config_home,
    env_file,
    get_environment,
    locked,
    record_failure,
    repo_slug,
    run,
    send_email,
    setup_logging,
    write_atomically,
)

logger = logging.getLogger("staff-app-deploy")

NODE_DIST = "https://nodejs.org/dist"
NODE_VERSION = re.compile(r"^node-v(\d+)\.(\d+)\.(\d+)-linux-x64$")
# Installed Node versions kept for each major: the newest and the one before
NODE_VERSIONS_KEPT = 2
# Files copied to ~/staff-app-deploy/<environment>/ for systemd to run
STABLE_FILES = ("fetch.py", "notify.py", "deploy_common.py")
HEALTH_WAIT_SECONDS = 60
BACKUP_NAME = re.compile(r"^backup_(\d{8}_\d{6})\.db$")
BACKUP_TIME_FORMAT = "%Y%m%d_%H%M%S"
# A Git LFS pointer file, which git archive leaves in place of each LFS file
# because the server has no git-lfs
LFS_POINTER = re.compile(
    rb"\Aversion https://git-lfs\.github\.com/spec/v1\n"
    rb"oid sha256:([0-9a-f]{64})\n"
    rb"size (\d+)\n\Z"
)
LFS_POINTER_MAX_BYTES = 1024
# GitHub answers at most this many objects per LFS batch request
LFS_BATCH_SIZE = 100
# Cached LFS files no deploy has used for this long are deleted
LFS_CACHE_DAYS = 30


@dataclass(frozen=True)
class BackupRetention:
    """How long an environment keeps its pre-deploy database backups."""

    # Backups newer than this are kept
    days: int
    # The newest this many are kept however old they are, so a long gap
    # between deploys never leaves no backups at all
    minimum: int


BACKUP_RETENTION = {
    "staging": BackupRetention(days=7, minimum=5),
    "production": BackupRetention(days=30, minimum=10),
}


@dataclass
class Snapshot:
    """What production had live before this deploy, for rolling back to."""

    directory: Path
    # systemd unit files that existed before, by name
    units: list[str] = field(default_factory=list)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """
    Read the command line.

    :param argv: The arguments, or None for ``sys.argv``
    :type argv: Sequence[str] | None
    :returns: The parsed arguments
    :rtype: argparse.Namespace
    """
    parser = argparse.ArgumentParser(description="Install this code into an environment.")
    parser.add_argument("environment", choices=["staging", "production"])
    parser.add_argument(
        "--version", required=True, help="the release tag or commit SHA being installed"
    )
    parser.add_argument(
        "--previous", required=True, help="the version live now, for rolling back to"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def node_versions(major: int) -> list[Path]:
    """
    List the installed Node versions for a major, oldest first.

    :param major: The Node major version, such as 26
    :type major: int
    :returns: Their directories under ``~/opt``
    :rtype: list[Path]
    """
    found = []
    for path in (Path.home() / "opt").glob(f"node-v{major}.*-linux-x64"):
        match = NODE_VERSION.match(path.name)
        if match and (path / "bin" / "node").exists():
            found.append((tuple(map(int, match.groups())), path))
    return [path for _, path in sorted(found)]


def download(url: str, destination: Path) -> None:
    """
    Download a file.

    :param url: Where it is
    :type url: str
    :param destination: Where to save it
    :type destination: Path
    :returns: None
    :rtype: None
    """
    request = urllib.request.Request(url, headers={"User-Agent": "kalx-staff-app-deploy"})
    with (
        urllib.request.urlopen(request, timeout=300) as response,
        destination.open("wb") as out,
    ):
        shutil.copyfileobj(response, out)


def install_node(version: str) -> Path:
    """
    Download, check and unpack one Node release into ``~/opt``.

    :param version: The release, such as ``v26.1.0``
    :type version: str
    :returns: The new version's directory
    :rtype: Path
    :raises ValueError: If the download doesn't match Node's published checksum
    """
    name = f"node-{version}-linux-x64"
    opt = Path.home() / "opt"
    with tempfile.TemporaryDirectory(dir=opt) as temporary:
        work = Path(temporary)
        tarball = work / f"{name}.tar.gz"
        download(f"{NODE_DIST}/{version}/{name}.tar.gz", tarball)
        download(f"{NODE_DIST}/{version}/SHASUMS256.txt", work / "SHASUMS256.txt")
        expected = next(
            (
                line.split()[0]
                for line in (work / "SHASUMS256.txt").read_text().splitlines()
                if line.endswith(f"  {tarball.name}")
            ),
            None,
        )
        actual = hashlib.sha256(tarball.read_bytes()).hexdigest()
        if expected != actual:
            raise ValueError(
                f"{tarball.name}'s SHA-256 is {actual}, but Node publishes {expected}"
            )
        with tarfile.open(tarball) as archive:
            archive.extractall(work / "unpacked", filter="data")
        (work / "unpacked" / name).rename(opt / name)
    logger.info("Installed Node %s in %s", version, opt / name)
    return opt / name


def ensure_node(major: int) -> Path:
    """
    Make sure the newest Node release of a major is installed, at most once a day.

    Node runs only to build the frontend, so keeping it current at build time
    is enough. If nodejs.org can't be reached, the newest installed version is
    used.

    :param major: The Node major version, from ``frontend/.node-version``
    :type major: int
    :returns: The ``bin`` directory to build with
    :rtype: Path
    :raises RuntimeError: If no Node is installed and none can be downloaded
    """
    if platform.machine() != "x86_64":
        raise RuntimeError(f"Node is only installed for x86_64, not {platform.machine()}")
    opt = Path.home() / "opt"
    opt.mkdir(parents=True, exist_ok=True)
    # Both environments may build at once, and share ~/opt
    with locked(opt / ".lock", wait=True):
        checked = opt / f".checked-node-{major}"
        today = datetime.date.today().isoformat()
        installed = node_versions(major)
        if not installed or not checked.exists() or checked.read_text().strip() != today:
            try:
                request = urllib.request.Request(
                    f"{NODE_DIST}/index.json",
                    headers={"User-Agent": "kalx-staff-app-deploy"},
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    releases = json.load(response)
                newest = next(
                    release["version"]
                    for release in releases
                    if release["version"].startswith(f"v{major}.")
                    and "linux-x64" in release.get("files", [])
                )
                if not (opt / f"node-{newest}-linux-x64" / "bin" / "node").exists():
                    install_node(newest)
                write_atomically(checked, today + "\n")
            except (
                urllib.error.URLError,
                OSError,
                ValueError,
                StopIteration,
                KeyError,
            ) as error:
                if not installed:
                    raise RuntimeError(
                        f"No Node {major} is installed, and installing it failed: {error}"
                    ) from error
                logger.warning(
                    "Couldn't check for a newer Node %s, so %s is used: %s",
                    major,
                    installed[-1].name,
                    error,
                )
            installed = node_versions(major)
            for old in installed[:-NODE_VERSIONS_KEPT]:
                shutil.rmtree(old)
                logger.info("Removed the old %s", old.name)
            installed = installed[-NODE_VERSIONS_KEPT:]
    return installed[-1] / "bin"


@dataclass(frozen=True)
class LfsPointer:
    """A Git LFS pointer file in the build directory, and the file it stands for."""

    path: Path
    oid: str
    size: int


def find_lfs_pointers(source: Path) -> list[LfsPointer]:
    """
    Find the Git LFS pointer files in the build directory.

    :param source: The build directory
    :type source: Path
    :returns: Every pointer file, sorted by path
    :rtype: list[LfsPointer]
    """
    pointers = []
    for path in sorted(source.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_size > LFS_POINTER_MAX_BYTES:
            continue
        match = LFS_POINTER.match(path.read_bytes())
        if match:
            pointers.append(LfsPointer(path, match.group(1).decode(), int(match.group(2))))
    return pointers


def lfs_cache() -> Path:
    """
    The folder of LFS files both environments share, named by SHA-256.

    :returns: ``~/staff-app-build/lfs-cache``
    :rtype: Path
    """
    return Path.home() / "staff-app-build" / "lfs-cache"


def lfs_download_urls(objects: Sequence[LfsPointer]) -> dict[str, tuple[str, dict]]:
    """
    Ask GitHub's LFS batch API where to download some files from.

    The repo is public, so this needs no token.

    :param objects: The files, at most ``LFS_BATCH_SIZE`` of them
    :type objects: Sequence[LfsPointer]
    :returns: Each file's download URL and the headers to send, by SHA-256
    :rtype: dict[str, tuple[str, dict]]
    :raises RuntimeError: If GitHub doesn't offer any of them
    """
    body = json.dumps(
        {
            "operation": "download",
            "transfers": ["basic"],
            "objects": [{"oid": o.oid, "size": o.size} for o in objects],
        }
    ).encode()
    request = urllib.request.Request(
        f"https://github.com/{repo_slug()}.git/info/lfs/objects/batch",
        data=body,
        method="POST",
        headers={
            "Accept": "application/vnd.git-lfs+json",
            "Content-Type": "application/vnd.git-lfs+json",
            "User-Agent": "kalx-staff-app-deploy",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        answer = json.load(response)
    urls = {}
    for item in answer.get("objects", []):
        download = item.get("actions", {}).get("download")
        if download and "href" in download:
            urls[item["oid"]] = (download["href"], download.get("header", {}))
    missing = [o for o in objects if o.oid not in urls]
    if missing:
        errors = {
            item["oid"]: item["error"].get("message", "")
            for item in answer.get("objects", [])
            if "error" in item
        }
        detail = ", ".join(
            f"{o.path.name} ({errors.get(o.oid) or 'no download offered'})"
            for o in missing[:5]
        )
        raise RuntimeError(
            f"GitHub's LFS has no download for {len(missing)} files: {detail}"
        )
    return urls


def download_lfs_object(url: str, headers: dict, pointer: LfsPointer, cache: Path) -> None:
    """
    Download one LFS file into the cache, checking its size and SHA-256.

    :param url: Where to download it from
    :type url: str
    :param headers: Headers GitHub said to send with it
    :type headers: dict
    :param pointer: The pointer, which gives its SHA-256 and size
    :type pointer: LfsPointer
    :param cache: The cache folder
    :type cache: Path
    :returns: None
    :rtype: None
    :raises ValueError: If what was downloaded isn't the file the pointer names
    """
    request = urllib.request.Request(
        url, headers={"User-Agent": "kalx-staff-app-deploy", **headers}
    )
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=cache, prefix=".download-", delete=False) as out:
        temporary = Path(out.name)
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                while chunk := response.read(1 << 20):
                    digest.update(chunk)
                    size += len(chunk)
                    out.write(chunk)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    if digest.hexdigest() != pointer.oid or size != pointer.size:
        temporary.unlink()
        raise ValueError(
            f"{pointer.path.name} downloaded from GitHub's LFS as {size} bytes with "
            f"SHA-256 {digest.hexdigest()}, but its pointer says {pointer.size} bytes "
            f"with {pointer.oid}"
        )
    temporary.rename(cache / pointer.oid)


def prune_lfs_cache(cache: Path, now: float | None = None) -> list[Path]:
    """
    Delete cached LFS files no deploy has used for ``LFS_CACHE_DAYS``.

    Each deploy touches the files it uses, so a file's modification time is
    when it was last used.

    :param cache: The cache folder
    :type cache: Path
    :param now: The current time as a timestamp, or None for now
    :type now: float | None
    :returns: The files deleted
    :rtype: list[Path]
    """
    cutoff = (now or time.time()) - LFS_CACHE_DAYS * 86400
    deleted = []
    for path in cache.iterdir():
        # The cached files, and any download a killed deploy left behind
        ours = re.fullmatch(r"[0-9a-f]{64}", path.name) or path.name.startswith(
            ".download-"
        )
        if ours and path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink()
            deleted.append(path)
    if deleted:
        logger.info("Deleted %d unused LFS files from %s", len(deleted), cache)
    return deleted


def fetch_lfs_files(source: Path) -> None:
    """
    Replace each Git LFS pointer file in the build directory with its file.

    The server has no git-lfs, so ``git archive`` leaves pointer files, such as
    for the KALX Staff Guide's clips. Their files are downloaded from GitHub's
    LFS once, into a cache both environments share, and each is checked
    against the SHA-256 and size its pointer gives.

    :param source: The build directory
    :type source: Path
    :returns: None
    :rtype: None
    :raises RuntimeError: If GitHub doesn't offer one of the files
    :raises ValueError: If a downloaded file doesn't match its pointer
    """
    pointers = find_lfs_pointers(source)
    if not pointers:
        return
    cache = lfs_cache()
    cache.mkdir(parents=True, exist_ok=True)
    # Both environments may build at once, and share the cache
    with locked(cache / ".lock", wait=True):
        needed: dict[str, LfsPointer] = {}
        for pointer in pointers:
            if not (cache / pointer.oid).exists():
                needed.setdefault(pointer.oid, pointer)
        missing = list(needed.values())
        for start in range(0, len(missing), LFS_BATCH_SIZE):
            batch = missing[start : start + LFS_BATCH_SIZE]
            urls = lfs_download_urls(batch)
            for pointer in batch:
                url, headers = urls[pointer.oid]
                download_lfs_object(url, headers, pointer, cache)
        if missing:
            logger.info("Downloaded %d files from GitHub's LFS", len(missing))
        for pointer in pointers:
            cached = cache / pointer.oid
            os.utime(cached)
            shutil.copyfile(cached, pointer.path)
        logger.info("Put %d LFS files in place of their pointers", len(pointers))
        try:
            prune_lfs_cache(cache)
        except OSError:
            logger.warning("Deleting unused LFS files failed", exc_info=True)


def build_frontend(source: Path, environment: Environment, version: str) -> None:
    """
    Build the frontend and the KALX Staff Guide in the build directory.

    TypeScript isn't checked here, because CI already did before this commit
    could be deployed.

    :param source: The build directory
    :type source: Path
    :param environment: The environment
    :type environment: Environment
    :param version: The release tag or commit SHA, which the build shows
    :type version: str
    :returns: None
    :rtype: None
    """
    frontend = source / "frontend"
    major = int((frontend / ".node-version").read_text().strip().lstrip("v").split(".")[0])
    node_bin = ensure_node(major)
    build_env = dict(
        os.environ, PATH=f"{node_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    )
    vite = [frontend / "node_modules" / ".bin" / "vite", "build"]
    if environment.name == "production":
        build_env["VITE_RELEASE_VERSION"] = version
    else:
        build_env["VITE_COMMIT_SHA"] = version
        vite += ["--mode", "staging"]
    # npm comes with Node, and is updated with it, so its notice to update
    # npm on its own is just noise in the log
    run(
        ["npm", "ci", "--no-audit", "--no-fund", "--no-update-notifier"],
        cwd=frontend,
        env=build_env,
    )
    run(vite, cwd=frontend, env=build_env)
    # The KALX Staff Guide (guide/), which Apache serves at /guide/. Its
    # recording tool (guide/capture/) has its own package.json, so this never
    # installs Playwright or ffmpeg.
    guide = source / "guide"
    run(
        ["npm", "ci", "--no-audit", "--no-fund", "--no-update-notifier"],
        cwd=guide,
        env=build_env,
    )
    # GUIDE_ENVIRONMENT picks the guide's favicon (guide/astro.config.ts)
    run(
        [guide / "node_modules" / ".bin" / "astro", "build"],
        cwd=guide,
        env=dict(build_env, GUIDE_ENVIRONMENT=environment.name),
    )


def backup_database(environment: Environment) -> Path | None:
    """
    Copy the database, consistently, before anything changes it.

    Then delete the backups older than the environment keeps (see
    ``prune_backups``).

    :param environment: The environment
    :type environment: Environment
    :returns: The backup, or None when there's no database yet
    :rtype: Path | None
    """
    data = environment.deploy_dir / "backend" / "data"
    database = data / "staff-app.db"
    if not database.exists():
        return None
    backup = data / f"backup_{datetime.datetime.now():{BACKUP_TIME_FORMAT}}.db"
    live = sqlite3.connect(database)
    copy = sqlite3.connect(backup)
    try:
        live.backup(copy)
    finally:
        copy.close()
        live.close()
    logger.info("Backed up the database to %s", backup)
    try:
        prune_backups(data, BACKUP_RETENTION[environment.name])
    except OSError:
        # A full disk of old backups shouldn't also stop the deploy
        logger.warning("Deleting old database backups failed", exc_info=True)
    return backup


def prune_backups(
    data: Path, retention: BackupRetention, now: datetime.datetime | None = None
) -> list[Path]:
    """
    Delete the database backups an environment no longer keeps.

    A backup is kept if it's newer than ``retention.days`` or among the newest
    ``retention.minimum``, so the one just taken, which a rollback needs, is
    always kept. Its age comes from the time in its name, not the file's
    modification time. Only files named like ``backup_20261111_035100.db`` are
    touched.

    :param data: The folder holding the database and its backups
    :type data: Path
    :param retention: How many backups to keep, and for how long
    :type retention: BackupRetention
    :param now: The current time, or None for now
    :type now: datetime.datetime | None
    :returns: The backups deleted
    :rtype: list[Path]
    """
    backups = []
    for path in data.iterdir():
        match = BACKUP_NAME.match(path.name)
        if not match or not path.is_file():
            continue
        try:
            taken = datetime.datetime.strptime(match.group(1), BACKUP_TIME_FORMAT)
        except ValueError:  # such as month 13
            continue
        backups.append((taken, path))
    backups.sort(reverse=True)
    cutoff = (now or datetime.datetime.now()) - datetime.timedelta(days=retention.days)
    deleted = []
    for taken, path in backups[retention.minimum :]:
        if taken < cutoff:
            path.unlink()
            deleted.append(path)
    if deleted:
        logger.info("Deleted %d old database backups from %s", len(deleted), data)
    return deleted


def units_for(environment: Environment) -> list[str]:
    """
    The systemd unit files this environment's deploy installs.

    Both environments share the deploy service templates, so only production
    installs them. A change to them reaches the server with a release, not
    with every push to ``main``.

    :param environment: The environment
    :type environment: Environment
    :returns: The unit file names, from the repo's ``systemd/`` folder
    :rtype: list[str]
    """
    units = [
        f"{environment.backend_service}.service",
        f"staff-app-deploy-{environment.name}.timer",
    ]
    if environment.name == "production":
        units += ["staff-app-deploy@.service", "staff-app-deploy-failed@.service"]
    return units


def rsync(source: Path, destination: Path, filters: Sequence[str] = ()) -> None:
    """
    Make a directory match another, deleting what isn't in the source.

    :param source: The directory to copy from
    :type source: Path
    :param destination: The directory to make match it
    :type destination: Path
    :param filters: rsync filter rules, such as ``- venv`` for files to leave
        alone in both
    :type filters: Sequence[str]
    :returns: None
    :rtype: None
    """
    destination.mkdir(parents=True, exist_ok=True)
    run(
        [
            "rsync",
            "--recursive",
            "--links",
            "--perms",
            "--times",
            "--delete",
            *(f"--filter={rule}" for rule in filters),
            f"{source}/",
            f"{destination}/",
        ]
    )


def take_snapshot(environment: Environment) -> Snapshot:
    """
    Copy what production has live, so a failed deploy can put it back.

    :param environment: The environment
    :type environment: Environment
    :returns: Where the copy is, and which unit files it has
    :rtype: Snapshot
    """
    snapshot = Snapshot(environment.snapshot_dir)
    for live, copy, filters in (
        (
            environment.deploy_dir / "backend",
            snapshot.directory / "backend",
            BACKEND_RSYNC_FILTERS,
        ),
        (environment.deploy_dir / "frontend" / "dist", snapshot.directory / "dist", ()),
        (environment.deploy_dir / "guide" / "dist", snapshot.directory / "guide", ()),
    ):
        if live.exists():
            rsync(live, copy, filters)
        else:
            # Nothing is live there yet, so rolling back means putting back nothing
            shutil.rmtree(copy, ignore_errors=True)
            copy.mkdir(parents=True)
    units = snapshot.directory / "systemd"
    shutil.rmtree(units, ignore_errors=True)
    units.mkdir()
    for name in units_for(environment):
        installed = config_home() / "systemd" / "user" / name
        if installed.exists():
            shutil.copy2(installed, units / name)
            snapshot.units.append(name)
    return snapshot


def set_app_version(environment: Environment, version: str) -> None:
    """
    Set ``APP_VERSION`` in the environment's ``.env``, leaving the rest alone.

    :param environment: The environment
    :type environment: Environment
    :param version: The release tag or commit SHA
    :type version: str
    :returns: None
    :rtype: None
    """
    path = env_file(environment)
    lines = path.read_text().splitlines() if path.exists() else []
    replaced = False
    for index, line in enumerate(lines):
        if line.strip().upper().startswith("APP_VERSION="):
            lines[index] = f"APP_VERSION={version}"
            replaced = True
    if not replaced:
        lines.append(f"APP_VERSION={version}")
    write_atomically(path, "\n".join(lines) + "\n", mode=0o600)


def install_python_packages(environment: Environment) -> None:
    """
    Install the backend's dependencies into its virtualenv.

    :param environment: The environment
    :type environment: Environment
    :returns: None
    :rtype: None
    """
    backend = environment.deploy_dir / "backend"
    run(["python3", "-m", "venv", "venv"], cwd=backend)
    run(["venv/bin/pip", "install", "--quiet", "--upgrade", "pip"], cwd=backend)
    run(["venv/bin/pip", "install", "--quiet", "-r", "requirements.txt"], cwd=backend)


def wait_until_healthy(environment: Environment) -> None:
    """
    Wait for the backend to be running and answering ``/health``.

    :param environment: The environment
    :type environment: Environment
    :returns: None
    :rtype: None
    :raises RuntimeError: If it isn't healthy within ``HEALTH_WAIT_SECONDS``
    """
    url = f"http://127.0.0.1:{environment.backend_port}/health"
    deadline = time.monotonic() + HEALTH_WAIT_SECONDS
    while time.monotonic() < deadline:
        active = (
            subprocess.run(
                ["systemctl", "--user", "is-active", "--quiet", environment.backend_service]
            ).returncode
            == 0
        )
        if active:
            try:
                with urllib.request.urlopen(url, timeout=5) as response:
                    if response.status == 200:
                        logger.info("The backend is healthy")
                        return
            except (urllib.error.URLError, OSError):
                pass
        time.sleep(2)
    subprocess.run(
        ["systemctl", "--user", "status", "--no-pager", environment.backend_service]
    )
    raise RuntimeError(
        f"{environment.backend_service} wasn't healthy within {HEALTH_WAIT_SECONDS} seconds"
    )


def systemctl(*arguments: str) -> None:
    """
    Run ``systemctl --user``.

    :param arguments: Its arguments
    :type arguments: str
    :returns: None
    :rtype: None
    """
    run(["systemctl", "--user", *arguments])


def install(source: Path, environment: Environment, version: str) -> None:
    """
    Put the new code in place and restart the backend.

    :param source: The build directory
    :type source: Path
    :param environment: The environment
    :type environment: Environment
    :param version: The release tag or commit SHA
    :type version: str
    :returns: None
    :rtype: None
    """
    backend = environment.deploy_dir / "backend"
    rsync(source / "backend", backend, BACKEND_RSYNC_FILTERS)
    (backend / "data").mkdir(exist_ok=True)
    rsync(source / "frontend" / "dist", environment.deploy_dir / "frontend" / "dist")
    rsync(source / "guide" / "dist", environment.deploy_dir / "guide" / "dist")
    install_python_packages(environment)
    run(["venv/bin/alembic", "upgrade", "head"], cwd=backend)
    set_app_version(environment, version)
    units = config_home() / "systemd" / "user"
    units.mkdir(parents=True, exist_ok=True)
    for name in units_for(environment):
        shutil.copy2(source / "systemd" / name, units / name)
    systemctl("daemon-reload")
    systemctl("enable", environment.backend_service)
    systemctl("enable", "--now", f"staff-app-deploy-{environment.name}.timer")
    systemctl("restart", environment.backend_service)
    wait_until_healthy(environment)


def rollback(
    environment: Environment, snapshot: Snapshot, backup: Path | None, previous: str
) -> str:
    """
    Put back what production had live before this deploy.

    :param environment: The environment
    :type environment: Environment
    :param snapshot: The copy taken before the deploy
    :type snapshot: Snapshot
    :param backup: The database backup taken before the deploy, if there was a
        database
    :type backup: Path | None
    :param previous: The version that was live
    :type previous: str
    :returns: A sentence saying how the rollback went, for the failure email
    :rtype: str
    """
    logger.warning("Rolling production back to %s", previous)
    try:
        subprocess.run(["systemctl", "--user", "stop", environment.backend_service])
        if backup:
            database = backup.parent / "staff-app.db"
            for leftover in ("-journal", "-wal", "-shm"):
                database.with_name(database.name + leftover).unlink(missing_ok=True)
            shutil.copy2(backup, database)
        backend = environment.deploy_dir / "backend"
        rsync(snapshot.directory / "backend", backend, BACKEND_RSYNC_FILTERS)
        rsync(snapshot.directory / "dist", environment.deploy_dir / "frontend" / "dist")
        rsync(snapshot.directory / "guide", environment.deploy_dir / "guide" / "dist")
        install_python_packages(environment)
        set_app_version(environment, previous)
        units = config_home() / "systemd" / "user"
        for name in snapshot.units:
            shutil.copy2(snapshot.directory / "systemd" / name, units / name)
        systemctl("daemon-reload")
        systemctl("start", environment.backend_service)
        wait_until_healthy(environment)
    except (
        Exception
    ) as error:  # noqa: BLE001 - any failure here means production may be down
        logger.exception("The rollback failed")
        return (
            f"Rolling back to {previous} also failed ({error}), so production may be down."
        )
    return f"Production was rolled back to {previous} and is up."


def finish(source: Path, environment: Environment, version: str) -> None:
    """
    Record the new version, update the stable scripts, and say so.

    :param source: The build directory
    :type source: Path
    :param environment: The environment
    :type environment: Environment
    :param version: The release tag or commit SHA now live
    :type version: str
    :returns: None
    :rtype: None
    """
    write_atomically(environment.deploy_dir / "DEPLOYED_VERSION", version + "\n")
    for name in STABLE_FILES:
        write_atomically(
            environment.stable_dir / name,
            (source / "deploy" / name).read_text(),
            mode=0o755,
        )
    logger.info("Deployed %s to %s", version, environment.name)
    if environment.name == "production":
        send_email(
            environment,
            f"[KALX Staff App] {version} deployed to production",
            f"{version} is now live in production.\n",
        )


def main(argv: Sequence[str] | None = None) -> int:
    """
    Install this code into an environment.

    :param argv: The arguments, or None for ``sys.argv``
    :type argv: Sequence[str] | None
    :returns: The exit status
    :rtype: int
    """
    args = parse_args(argv)
    setup_logging(args.verbose)
    environment = get_environment(args.environment)
    source = Path(__file__).resolve().parent.parent
    production = environment.name == "production"
    try:
        fetch_lfs_files(source)
        build_frontend(source, environment, args.version)
        os.chmod(Path.home(), 0o755)  # Apache serves frontend/dist and guide/dist from here
        backup = backup_database(environment)
        snapshot = take_snapshot(environment) if production else None
    except Exception as error:  # noqa: BLE001 - reported in the failure email
        logger.exception("Getting %s ready failed", args.version)
        record_failure(
            environment,
            f"Getting {args.version} ready for {environment.name} (downloading its "
            "LFS files, building the frontend, backing up the database or copying "
            "what's live) failed, so "
            f"nothing was changed and {args.previous} is still live: {error}",
        )
        return 1
    try:
        install(source, environment, args.version)
    except Exception as error:  # noqa: BLE001 - reported in the failure email
        logger.exception("Installing %s failed", args.version)
        if snapshot is None:
            record_failure(
                environment,
                f"Installing {args.version} on {environment.name} failed ({error}). "
                f"It was left as it is, and it isn't retried until main changes.",
            )
        else:
            outcome = rollback(environment, snapshot, backup, args.previous)
            record_failure(
                environment,
                f"Installing {args.version} on production failed ({error}). {outcome} "
                "The next nightly run tries the release again.",
            )
        return 1
    finish(source, environment, args.version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
