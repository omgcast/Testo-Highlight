"""Build from an allowlist, then verify the release as a first-time recipient."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from delivery import ADDON, VERSION, addon_files

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
EXE = "Testo Highlight.exe"
NAME = f"Testo-Highlight-{VERSION}-Win64.zip"
DOCS = ("README.md", "Diagnostics.cmd")


def check(condition, complaint):
    if not condition:
        raise RuntimeError(complaint)


def verify(archive):
    payload = addon_files()
    expected = {EXE, *DOCS, *(f"{ADDON}/{name}" for name in payload)}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        bundle, standalone, cwd, user = [base / s for s in
            ("Полный ZIP", "Только EXE", "Unrelated cwd", "Clean user")]
        for directory in (bundle, standalone, cwd, user):
            directory.mkdir()
        with zipfile.ZipFile(archive) as pkg:
            check(set(pkg.namelist()) == expected and len(pkg.namelist()) == len(expected),
                  "Unexpected release files")
            check(pkg.testzip() is None, "ZIP CRC check failed")
            pkg.extractall(bundle)
        for name, content in payload.items():
            check((bundle / ADDON / name).read_bytes() == content, "ZIP AddOn content mismatch")
        shutil.copyfile(bundle / EXE, standalone / EXE)
        temp = user / "Temp"
        temp.mkdir()
        local = user / "AppData" / "Local"
        roaming = user / "AppData" / "Roaming"
        roaming.mkdir(parents=True)
        win = Path(os.environ["SystemRoot"])
        env = {"SYSTEMROOT": str(win), "WINDIR": str(win), "SYSTEMDRIVE": win.drive,
               "COMSPEC": str(win / "System32" / "cmd.exe"),
               "PATH": os.pathsep.join(map(str, (win / "System32", win))),
               "TEMP": str(temp), "TMP": str(temp), "USERPROFILE": str(user),
               "LOCALAPPDATA": str(local), "APPDATA": str(roaming)}
        def execute(exe, args, wanted=0, custom=None):
            p = subprocess.run([str(exe), *map(str, args)], cwd=cwd,
                               env=custom if custom is not None else env, timeout=90,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            check(p.returncode == wanted,
                  f"Packaged {args[0]}: expected exit {wanted}, got {p.returncode}")
        report = cwd / "Report.json"
        for app in (bundle, standalone):
            execute(app / EXE, ["--diagnose", report])
            data = json.loads(report.read_text(encoding="utf-8"))
            check(data["ok"] and data["version"] == VERSION and data["frozen"] and
                  data["process_bits"] == 64, "Wrong release version, architecture or diagnostic result")
            check(set(data["checks"]) == {"offline_startup", "profile_storage", "addon_payload"} and
                  all(r["ok"] for r in data["checks"].values()), "Incomplete diagnostics")
            report.unlink()
        # Run the same double-clickable diagnostic wrapper shipped to recipients.
        wrapper = subprocess.run([env["COMSPEC"], "/d", "/c", "call", str(bundle / "Diagnostics.cmd")],
                                 input=b"\r\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 env=env, cwd=cwd, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        wrapper_reports = list(temp.glob("Testo-Highlight-*.json"))
        check(wrapper.returncode == 0 and b"Exit code: 0" in wrapper.stdout and len(wrapper_reports) == 1
              and json.loads(wrapper_reports[0].read_text(encoding="utf-8"))["ok"],
              f"Shipped Diagnostics.cmd failed: exit {wrapper.returncode}")
        execute(standalone / EXE, ["--smoke"])
        execute(standalone / EXE, ["--export-addon", cwd])
        for name, content in payload.items():
            check((cwd / ADDON / name).read_bytes() == content, "Standalone export mismatch")
        blocked = user / "Blocked data path"
        blocked.write_text("file, not a folder", encoding="utf-8")
        execute(standalone / EXE, ["--diagnose", report], 1, dict(env, LOCALAPPDATA=str(blocked)))
        fail = json.loads(report.read_text(encoding="utf-8"))
        check(not fail["ok"] and not fail["checks"]["profile_storage"]["ok"] and
              fail["checks"]["offline_startup"]["ok"], "Write failures must not report success")
        check({p.name for p in standalone.iterdir()} == {EXE}, "Standalone EXE wrote beside itself")
        check(not any(local.rglob("*.json")), "Test modified user settings")
    print("Release QA: ZIP and bare EXE passed (Unicode paths, empty profile, no Python in PATH, "
          "unrelated working directory, export verified; blocked storage correctly failed).")


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def refresh_latest(folder, binary, stage):
    """Keep the historical dist/EXE shortcut current, not an unknown local file."""
    alias = folder / EXE
    if alias.exists() or alias.is_symlink():
        if alias.is_symlink() or not alias.is_file():
            return False
        previous = file_digest(alias)
        if previous == file_digest(binary):
            return True
        known = False
        for old_release in folder.glob("Testo-Highlight-*-Win64.zip"):
            try:
                with zipfile.ZipFile(old_release) as old:
                    if old.getinfo(EXE).file_size == alias.stat().st_size:
                        with old.open(EXE) as stream:
                            if hashlib.file_digest(stream, "sha256").digest() == previous:
                                known = True
                                break
            except (OSError, KeyError, RuntimeError, zipfile.BadZipFile):
                continue
        if not known:
            return False
    update = stage / "verified-latest.exe"
    shutil.copyfile(binary, update)
    update.replace(alias)
    return True


def package():
    filename = DIST / NAME
    binary = DIST / VERSION / EXE
    with tempfile.TemporaryDirectory(dir=DIST) as stage:
        archive = Path(stage) / NAME
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
            out.write(binary, EXE)
            for name in DOCS:
                out.write(ROOT / name, name)
            for name, data in addon_files().items():
                out.writestr(f"{ADDON}/{name}", data)
        verify(archive)
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        # Check the alias against *previous* verified archives before replacing
        # a same-version local candidate. Otherwise its known hash is lost.
        if not refresh_latest(DIST, binary, Path(stage)):
            print(f"Unrecognized {DIST / EXE} was left untouched; use {binary}.")
        archive.replace(filename)
    (DIST / (NAME + ".sha256")).write_text(f"{digest}  {NAME}\n", encoding="ascii", newline="\n")
    print(NAME, digest)


if __name__ == "__main__":
    package()
