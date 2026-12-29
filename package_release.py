"""Build the redistributable from a fixed file list, never local settings."""
from pathlib import Path
import hashlib
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
NAME = "Testo-Highlight-3.0.2-Win64.zip"


def package():
    archive = DIST / NAME
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
        out.write(DIST / "Testo Highlight.exe", "Testo Highlight.exe")
        for name in ("README.md", "TestoHighlight/TestoHighlight.lua", "TestoHighlight/TestoHighlight.toc"):
            out.write(ROOT / name, name)
        out.writestr("TestoHighlight/Buffs.lua", "TestoHighlightBuffIDs = {}\n")
    with tempfile.TemporaryDirectory() as directory:
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(directory)
        subprocess.run([Path(directory) / "Testo Highlight.exe", "--smoke"], cwd=directory, check=True, timeout=45)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (DIST / (NAME + ".sha256")).write_text(f"{digest}  {NAME}\n", encoding="ascii")
    print(archive, digest)


if __name__ == "__main__":
    package()
