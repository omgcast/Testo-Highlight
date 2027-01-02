"""Opt-in installation of verified GitHub release assets; no game dependencies."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
from queue import Empty, Queue
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPSHandler, HTTPRedirectHandler, build_opener
import zipfile

from delivery import VERSION, ADDON

REPO = "omgcast/Testo-Highlight"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
EXE = "Testo Highlight.exe"
MAX_ARCHIVE = 512 * 1024 * 1024
MAX_METADATA = 1024 * 1024
ALLOWED_HOSTS = frozenset(("api.github.com", "github.com",
                           "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                           "github-releases.githubusercontent.com"))
TAG_RE = re.compile(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
STAGE_PREFIX = ".testo-update-"


class UpdateError(RuntimeError):
    pass


@dataclass(frozen=True)
class Release:
    tag: str
    url: str
    size: int
    digest: str


def version_tuple(value):
    m = TAG_RE.fullmatch(value) if isinstance(value, str) else None
    if not m or any(len(part) > 9 for part in m.groups()):
        raise UpdateError("Unsupported release version")
    return tuple(map(int, m.groups()))


def expected_name(tag):
    version_tuple(tag)
    return f"Testo-Highlight-{tag.removeprefix('v')}-Win64.zip"


def expected_url(tag):
    return f"https://github.com/{REPO}/releases/download/{tag}/{expected_name(tag)}"


def validate_url(url):
    try:
        p = urlsplit(url)
        if (p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or
                p.port not in (None, 443) or p.username is not None or
                p.password is not None):
            raise ValueError()
    except (TypeError, ValueError):
        raise UpdateError("Untrusted download destination") from None
    return url


class TrustedRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener():
    return build_opener(TrustedRedirect(), HTTPSHandler(context=ssl.create_default_context()))


def request(url, client, timeout=15):
    req = Request(validate_url(url), headers={"User-Agent": "Testo-Highlight-Updater",
                  "Accept": "application/vnd.github+json" if url == LATEST else "application/octet-stream"})
    try:
        response = client.open(req, timeout=timeout)
    except HTTPError as error:
        error.close()
        raise
    try:
        validate_url(response.geturl())
    except Exception:
        response.close()
        raise
    return response


def latest_release(payload, current=VERSION):
    if not isinstance(payload, dict):
        raise UpdateError("Invalid release metadata")
    if payload.get("draft") is not False or payload.get("prerelease") is not False:
        return None
    tag = payload.get("tag_name")
    if version_tuple(tag) <= version_tuple(current):
        return None
    assets = payload.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("Invalid asset list")
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == expected_name(tag)]
    if len(matches) != 1:
        raise UpdateError("No unique Windows release package")
    a = matches[0]
    size, digest, url = a.get("size"), a.get("digest"), a.get("browser_download_url")
    if (a.get("state") != "uploaded" or type(size) is not int or not 0 < size <= MAX_ARCHIVE or
            not isinstance(digest, str) or not digest.startswith("sha256:") or
            not SHA_RE.fullmatch(digest[7:]) or url != expected_url(tag)):
        raise UpdateError("Release package is not verifiable")
    return Release(tag, url, size, digest[7:])


def check_update(current=VERSION, client=None):
    client = client if client is not None else opener()
    with request(LATEST, client) as response:
        if response.geturl() != LATEST:
            raise UpdateError("Unexpected release endpoint")
        data = response.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise UpdateError("Release metadata too large")
    return latest_release(json.loads(data), current)


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_archive(archive, release):
    if (Path(archive).stat().st_size != release.size or
            sha256_file(archive) != release.digest):
        raise UpdateError("Release size or SHA-256 did not match GitHub")


def download_release(release, archive, client=None):
    if (release.url != expected_url(release.tag) or
            not SHA_RE.fullmatch(release.digest) or
            type(release.size) is not int or not 0 < release.size <= MAX_ARCHIVE):
        raise UpdateError("Invalid release selection")
    client = client if client is not None else opener()
    digest, total = hashlib.sha256(), 0
    with request(release.url, client, timeout=30) as response, Path(archive).open("xb") as out:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > release.size:
                raise UpdateError("Release exceeded its declared size")
            digest.update(chunk)
            out.write(chunk)
    if total != release.size or digest.hexdigest() != release.digest:
        raise UpdateError("Release size or SHA-256 did not match GitHub")


def extract_candidate(archive, candidate, release):
    verify_archive(archive, release)
    expected = {EXE, "README.md", "Diagnostics.cmd",
                f"{ADDON}/{ADDON}.toc", f"{ADDON}/{ADDON}.lua", f"{ADDON}/Buffs.lua"}
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if (len(entries) != len(expected) or {entry.filename for entry in entries} != expected or
                any(entry.is_dir() or stat.S_ISLNK(entry.external_attr >> 16) for entry in entries) or
                sum(entry.file_size for entry in entries) > MAX_ARCHIVE):
            raise UpdateError("Unexpected release contents")
        with package.open(EXE) as src, Path(candidate).open("xb") as out:
            if src.read(2) != b"MZ":
                raise UpdateError("Release is not a Windows executable")
            out.write(b"MZ")
            shutil.copyfileobj(src, out)
    return sha256_file(candidate)


def plain_existing(path, error):
    """Canonicalize ordinary Windows aliases, but reject redirected components.

    Windows resolve() expands short (8.3) names and normalizes drive/path
    spelling. String inequality is therefore not evidence of a link.
    Check every original and canonical component without following its final
    link, including junctions and other reparse points.
    """
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise UpdateError(error)

    def inspect(parts):
        for part in parts:
            info = part.lstat()
            if (stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
                raise UpdateError(error)

    try:
        inspect((*reversed(path.parents), path))
        resolved = path.resolve(strict=True)
        inspect((*reversed(resolved.parents), resolved))
        if not path.samefile(resolved):
            raise UpdateError(error)
    except (OSError, RuntimeError, ValueError) as exc:
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError(error) from exc
    return resolved


def valid_install(exe):
    error = "This executable location is not supported for updates"
    exe = Path(exe)
    if exe.name != EXE:
        raise UpdateError(error)
    exe = plain_existing(exe, error)
    if exe.name.casefold() != EXE.casefold() or not exe.is_file():
        raise UpdateError(error)
    return exe


def child_env(extra=None):
    env = os.environ.copy()
    # PyInstaller one-file children must start their own extraction, especially
    # when the original bootloader has already begun shutting down.
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if extra:
        env.update(extra)
    return env


def isolated_smoke(exe):
    # The verified candidate's diagnostic path never starts the combat loop.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        local = root / "Local"
        roaming = root / "Roaming"
        temp = root / "Temp"
        for path in (local, roaming, temp):
            path.mkdir()
        env = child_env({"LOCALAPPDATA": str(local), "APPDATA": str(roaming),
                         "TEMP": str(temp), "TMP": str(temp), "USERPROFILE": str(root)})
        result = subprocess.run([str(exe), "--smoke"], env=env, cwd=root,
                                timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise UpdateError("New executable failed its offline diagnostics")


def prepare_update(exe, release, client=None, smoke=isolated_smoke):
    exe = valid_install(exe)
    if version_tuple(release.tag) <= version_tuple(VERSION):
        raise UpdateError("Invalid update target version")
    stage = Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=exe.parent))
    try:
        archive, candidate, helper = stage / "verified.zip", stage / EXE, stage / "update-helper.exe"
        # Keep the candidate away from any existing profiles next to the app.
        previous_sha = sha256_file(exe)
        download_release(release, archive, client)
        candidate_sha = extract_candidate(archive, candidate, release)
        smoke(candidate)
        if sha256_file(candidate) != candidate_sha:
            raise UpdateError("Candidate changed during diagnostics")
        shutil.copyfile(exe, helper)
        if sha256_file(helper) != previous_sha or sha256_file(exe) != previous_sha:
            raise UpdateError("Current executable changed during staging")
        plan = {"tag": release.tag, "size": release.size, "digest": release.digest,
                "candidate_sha": candidate_sha, "previous_sha": previous_sha,
                "previous_version": VERSION}
        (stage / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        return stage
    except BaseException:
        discard_stage(stage, exe.parent)
        raise


def discard_stage(stage, parent):
    error = "Invalid staging directory"
    stage = plain_existing(stage, error)
    parent = plain_existing(parent, error)
    if (stage.parent != parent or not stage.name.startswith(STAGE_PREFIX)
            or not stage.is_dir()):
        raise UpdateError(error)
    shutil.rmtree(stage, ignore_errors=True)


def start_detached(exe, args=(), cwd=None):
    return subprocess.Popen([str(exe), *args], cwd=cwd or exe.parent,
                            env=child_env(), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
                            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def begin_install(stage):
    return start_detached(stage / "update-helper.exe", ["--apply-update"], cwd=stage)


def install_candidate(target, candidate, backup, previous_sha, *, replace=os.replace,
                      sleep=time.sleep, attempts=90, launch=None):
    """Wait for the old EXE to become unlocked, preserve it, then install/rollback."""
    if backup.exists() or backup.is_symlink():
        raise UpdateError("Backup already exists")
    candidate_sha = sha256_file(candidate)
    for attempt in range(attempts):
        if not target.is_file() or target.is_symlink() or sha256_file(target) != previous_sha:
            raise UpdateError("The installed executable changed")
        try:
            replace(target, backup)
            break
        except PermissionError:
            if attempt + 1 == attempts:
                raise UpdateError("Close all running copies and try again")
            sleep(1)
    try:
        replace(candidate, target)
        if sha256_file(target) != candidate_sha:
            raise UpdateError("Installed executable changed during replacement")
        if launch is not None:
            launch(target)
    except BaseException:
        # Do not overwrite a file that another process changed during the attempt.
        if target.exists():
            if target.is_symlink() or sha256_file(target) != candidate_sha:
                raise UpdateError("Replacement could not be rolled back automatically; backup retained")
            replace(target, candidate)
        replace(backup, target)
        raise


def launch_checked(target):
    child = start_detached(target)
    try:
        if child.wait(timeout=5):
            raise UpdateError("New application did not start")
    except subprocess.TimeoutExpired:
        pass  # Still running: startup did not fail immediately.


def apply_staged_update(helper):
    error = "Invalid updater helper location"
    helper = plain_existing(helper, error)
    stage = helper.parent
    if (helper.name != "update-helper.exe" or not stage.name.startswith(STAGE_PREFIX)
            or not helper.is_file()):
        raise UpdateError(error)
    path = stage / "plan.json"
    if path.is_symlink() or path.stat().st_size > 4096:
        raise UpdateError("Invalid staged update")
    plan = json.loads(path.read_text(encoding="utf-8"))
    tag, size, digest = plan["tag"], plan["size"], plan["digest"]
    candidate_sha, previous_sha = plan["candidate_sha"], plan["previous_sha"]
    if (plan["previous_version"] != VERSION or version_tuple(tag) <= version_tuple(VERSION) or
            type(size) is not int or not 0 < size <= MAX_ARCHIVE or
            not all(isinstance(value, str) and SHA_RE.fullmatch(value)
                    for value in (digest, previous_sha, candidate_sha))):
        raise UpdateError("Invalid staged metadata")
    release = Release(tag, expected_url(tag), size, digest)
    target = valid_install(stage.parent / EXE)
    archive, candidate = stage / "verified.zip", stage / EXE
    try:
        if (candidate.is_symlink() or archive.is_symlink() or sha256_file(helper) != previous_sha):
            raise UpdateError("Staged files changed")
        # Verify the freshly extracted executable from the original, checked ZIP,
        # not merely the staged candidate's self-declared digest.
        verify_archive(archive, release)
        with zipfile.ZipFile(archive) as package, package.open(EXE) as src:
            if (hashlib.file_digest(src, "sha256").hexdigest() != candidate_sha or
                    sha256_file(candidate) != candidate_sha):
                raise UpdateError("Staged executable changed")
        backup = target.with_name(f"{EXE}.previous-{VERSION}-{secrets.token_hex(4)}")
        install_candidate(target, candidate, backup, previous_sha, launch=launch_checked)
    except BaseException:
        # The old exe remains executable if rollback succeeded. Never start an
        # unrelated, concurrently changed binary.
        if target.is_file() and not target.is_symlink() and sha256_file(target) == previous_sha:
            try:
                start_detached(target)
            except OSError:
                pass
        raise
    # Keep the backup and the small helper stage for review; release archive is
    # no longer needed. Failed stages are retained for diagnosis.
    try:
        archive.unlink()
    except OSError:
        pass


def attach_update_ui(root, app):
    """Check once on startup of the packaged app; prompt before download/restart."""
    if not getattr(sys, "frozen", False):
        return
    from tkinter import messagebox
    events = Queue()

    def report(text_ru, text_en):
        app.note(app.t(text_ru, text_en))

    def check():
        try:
            result = check_update()
        except Exception as exc:
            events.put(("check_failed", type(exc).__name__))
        else:
            events.put(("checked", result))

    def download(release):
        try:
            result = prepare_update(Path(sys.executable), release)
        except Exception as exc:
            events.put(("download_failed", type(exc).__name__))
        else:
            events.put(("prepared", result))

    def poll():
        try:
            event, value = events.get_nowait()
        except Empty:
            root.after(250, poll)
            return
        if event == "check_failed":
            report("Обновление: проверка GitHub недоступна (" + value + ")",
                   "Update: GitHub check unavailable (" + value + ")")
        elif event == "checked" and value is not None:
            if messagebox.askyesno("Testo Highlight", app.t(
                    f"Доступна версия {value.tag}. Скачать проверяемый пакет с GitHub?",
                    f"Version {value.tag} is available. Download the verified package from GitHub?"),
                    parent=root):
                threading.Thread(target=download, args=(value,), daemon=True).start()
                root.after(250, poll)
        elif event == "download_failed":
            report("Обновление не установлено (" + value + "). Старые файлы не изменены.",
                   "Update not installed (" + value + "). Previous files unchanged.")
        elif event == "prepared":
            if not messagebox.askyesno("Testo Highlight", app.t(
                    "Пакет проверен. Закрыть приложение, установить обновление и запустить его снова?",
                    "Package verified. Close the application, install the update and restart?"),
                    parent=root):
                discard_stage(value, Path(sys.executable).parent)
                return
            try:
                begin_install(value)
            except OSError:
                report("Не удалось запустить установщик. Старые файлы не изменены.",
                       "Could not start the installer. Previous files unchanged.")
            else:
                app.close()

    root.after(2000, lambda: (threading.Thread(target=check, daemon=True).start(), poll()))
