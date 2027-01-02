import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import zipfile

import updater


class Response(io.BytesIO):
    def __init__(self, payload, url):
        super().__init__(payload)
        self.url = url

    def geturl(self):
        return self.url


class Client:
    def __init__(self, data=None, failure=None, redirect=None):
        self.data, self.failure, self.redirect = data, failure, redirect

    def open(self, request, timeout):
        if self.failure:
            raise self.failure
        return Response(self.data, self.redirect or request.full_url)


def payload(tag="v3.0.7", content=b"zip"):
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": [{
        "name": updater.expected_name(tag), "state": "uploaded", "size": len(content),
        "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
        "browser_download_url": updater.expected_url(tag)}]}


def package(archive, exe=b"MZcandidate", extra=None):
    with zipfile.ZipFile(archive, "w") as z:
        for file in ("README.md", "Diagnostics.cmd", "TestoHighlight/TestoHighlight.toc",
                     "TestoHighlight/TestoHighlight.lua", "TestoHighlight/Buffs.lua"):
            z.writestr(file, b"file")
        z.writestr(updater.EXE, exe)
        if extra:
            z.writestr(extra, b"bad")
    return archive.read_bytes()


class ReleaseTests(unittest.TestCase):
    def test_current_version_and_numeric_versions(self):
        self.assertIsNone(updater.latest_release(payload("v3.0.6"), "3.0.6"))
        self.assertIsNone(updater.latest_release(payload("v3.0.3"), "3.0.6"))
        self.assertEqual(updater.latest_release(payload("v3.0.10"), "3.0.9").tag, "v3.0.10")

    def test_prerelease_and_draft_ignored(self):
        data = payload()
        data["prerelease"] = True
        self.assertIsNone(updater.latest_release(data))
        data["prerelease"] = False
        data["draft"] = True
        self.assertIsNone(updater.latest_release(data))

    def test_missing_digest_wrong_asset_and_host_rejected(self):
        for change in ({"digest": None}, {"name": "answer.exe"}, {"size": 0},
                       {"browser_download_url": "https://github.com/other/project/asset.zip"},
                       {"browser_download_url": "http://github.com/omgcast/Testo-Highlight"}):
            with self.subTest(change=change), self.assertRaises(updater.UpdateError):
                data = payload()
                data["assets"][0].update(change)
                updater.latest_release(data, "3.0.6")
        for url in ("https://evil.invalid/asset.zip", "http://github.com/",
                    "https://github.com@evil.invalid/", "https://github.com:999/"):
            with self.subTest(url=url), self.assertRaises(updater.UpdateError):
                updater.validate_url(url)

    def test_duplicate_asset_and_invalid_tags_rejected(self):
        data = payload()
        data["assets"].append(data["assets"][0])
        with self.assertRaises(updater.UpdateError):
            updater.latest_release(data, "3.0.6")
        for tag in ("v3.0.7/../../bad", "v3.0.7-rc1", "v03.0.7"):
            with self.subTest(tag=tag), self.assertRaises(updater.UpdateError):
                updater.version_tuple(tag)

    def test_offline_and_rate_limit_are_not_an_update(self):
        with self.assertRaises(URLError):
            updater.check_update(client=Client(failure=URLError("offline")))
        with self.assertRaises(HTTPError):
            updater.check_update(client=Client(failure=HTTPError(
                updater.LATEST, 403, "rate limit", {}, None)))
        current = updater.VERSION
        data = payload("v" + current)
        self.assertIsNone(updater.check_update(client=Client(json.dumps(data).encode())))
        with self.assertRaises(updater.UpdateError):
            updater.check_update(client=Client(b"{}", redirect="https://evil.invalid"))

    def test_expected_host_redirect_accepted_and_untrusted_redirect_rejected(self):
        client = Client(b"x", redirect="https://release-assets.githubusercontent.com/x")
        with updater.request(updater.expected_url("v3.0.7"), client) as r:
            self.assertEqual(r.read(), b"x")
        with self.assertRaises(updater.UpdateError):
            updater.request(updater.expected_url("v3.0.7"), Client(b"x", redirect="https://evil.invalid"))


class DownloadInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / updater.EXE
        self.target.write_bytes(b"MZprevious")
        self.app_sha = updater.sha256_file(self.target)
        self.config = self.root / "profiles" / "Default.json"
        self.config.parent.mkdir()
        self.config.write_bytes(b"private profile data")
        self.source = self.root / "original.zip"
        self.candidate = self.root / "staged.exe"
        self.backup = self.root / "previous.exe"

    def release(self, archive):
        current = updater.version_tuple(updater.VERSION)
        tag = f"v{current[0]}.{current[1]}.{current[2] + 1}"
        return updater.latest_release(payload(tag, archive))

    def test_prepare_only_downloads_verified_exe_and_preserves_profile(self):
        archive = package(self.source)
        release = self.release(archive)
        seen = []
        stage = updater.prepare_update(self.target, release, client=Client(archive), smoke=seen.append)
        self.assertEqual(seen, [stage / updater.EXE])
        self.assertEqual((stage / updater.EXE).read_bytes(), b"MZcandidate")
        self.assertEqual((stage / "update-helper.exe").read_bytes(), b"MZprevious")
        plan = json.loads((stage / "plan.json").read_text())
        self.assertEqual(plan["previous_sha"], self.app_sha)
        self.assertEqual(self.target.read_bytes(), b"MZprevious")
        self.assertEqual(self.config.read_bytes(), b"private profile data")
        updater.discard_stage(stage, self.root)

    def test_ordinary_alias_is_canonicalized(self):
        # Windows runner Temp may contain an 8.3 directory alias. Simulate
        # the old absolute-vs-resolved spelling disagreement, without
        # pretending a symlink is safe or changing the actual file identity.
        with patch.object(Path, "absolute", return_value=self.root / "SHORT~1" / updater.EXE):
            self.assertEqual(updater.valid_install(self.target), self.target.resolve())

    def test_short_windows_directory_alias_if_available(self):
        import ctypes
        import os
        if os.name != "nt":
            self.skipTest("Windows short names")
        directory = self.root / "Long directory name for update"
        directory.mkdir()
        target = directory / updater.EXE
        target.write_bytes(b"MZprevious")
        buf = ctypes.create_unicode_buffer(32768)
        count = ctypes.windll.kernel32.GetShortPathNameW(str(directory),buf,len(buf))
        if not count or count>=len(buf):
            self.skipTest("Volume does not expose a short alias")
        alias = Path(buf.value) / updater.EXE
        if alias == target:
            self.skipTest("8.3 aliases disabled for this path")
        self.assertEqual(updater.valid_install(alias),target.resolve())
        archive = package(self.source)
        stage = updater.prepare_update(alias,self.release(archive),client=Client(archive),smoke=lambda _: None)
        self.assertEqual(stage.parent,target.resolve().parent)
        updater.discard_stage(stage,directory)

    def test_reparse_parent_and_traversal_still_rejected(self):
        import stat
        from types import SimpleNamespace
        original = Path.lstat
        def reparse(path):
            info = original(path)
            if path == self.root:
                return SimpleNamespace(st_mode=info.st_mode,
                                       st_file_attributes=getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
            return info
        with patch.object(Path,"lstat",reparse), self.assertRaises(updater.UpdateError):
            updater.valid_install(self.target)
        # A real, existing file spelled through a parent component is rejected.
        nested=self.root / "nested"
        nested.mkdir()
        with self.assertRaises(updater.UpdateError):
            updater.valid_install(nested / ".." / updater.EXE)
        self.assertEqual(self.target.read_bytes(),b"MZprevious")

    def test_corrupt_download_rejected_without_touching_files(self):
        archive = package(self.source)
        release = self.release(archive)
        downloaded = self.root / "download.zip"
        with self.assertRaises(updater.UpdateError):
            updater.download_release(release, downloaded, Client(b"x" * len(archive)))
        self.assertEqual(self.target.read_bytes(), b"MZprevious")
        self.assertEqual(self.config.read_bytes(), b"private profile data")

    def test_unexpected_zip_entries_rejected_no_extraction(self):
        archive = package(self.source, extra="../attempted-escape.exe")
        with self.assertRaises(updater.UpdateError):
            updater.extract_candidate(self.source, self.candidate, self.release(archive))
        self.assertFalse(self.candidate.exists())

    def test_smoke_failure_leaves_original_intact(self):
        archive = package(self.source)
        def failed(_):
            raise updater.UpdateError("smoke")
        with self.assertRaises(updater.UpdateError):
            updater.prepare_update(self.target, self.release(archive), client=Client(archive), smoke=failed)
        self.assertEqual(self.target.read_bytes(), b"MZprevious")
        self.assertFalse(list(self.root.glob(updater.STAGE_PREFIX + "*")))

    def test_candidate_install_retains_backup_and_config(self):
        self.candidate.write_bytes(b"MZnew")
        launched = []
        updater.install_candidate(self.target, self.candidate, self.backup, self.app_sha,
                                  launch=launched.append)
        self.assertEqual(launched, [self.target])
        self.assertEqual(self.target.read_bytes(), b"MZnew")
        self.assertEqual(self.backup.read_bytes(), b"MZprevious")
        self.assertEqual(self.config.read_bytes(), b"private profile data")

    def test_rollback_when_replacement_or_launch_fails(self):
        for mode in ("move", "launch"):
            with self.subTest(mode=mode):
                self.candidate.write_bytes(b"MZnew")
                def replace(a, b):
                    if mode == "move" and a == self.candidate:
                        raise OSError("write failed")
                    a.replace(b)
                def launch(_):
                    if mode == "launch":
                        raise OSError("process failed")
                with self.assertRaises(OSError):
                    updater.install_candidate(self.target, self.candidate, self.backup,
                                              self.app_sha, replace=replace, launch=launch)
                self.assertEqual(self.target.read_bytes(), b"MZprevious")
                self.assertFalse(self.backup.exists())
                self.assertEqual(self.config.read_bytes(), b"private profile data")

    def test_locked_exe_retried_then_preserved(self):
        self.candidate.write_bytes(b"MZnew")
        retries = []
        def replace(a, b):
            if a == self.target:
                raise PermissionError("running")
            a.replace(b)
        with self.assertRaises(updater.UpdateError):
            updater.install_candidate(self.target, self.candidate, self.backup, self.app_sha,
                                      replace=replace, sleep=retries.append, attempts=3)
        self.assertEqual(retries, [1, 1])
        self.assertEqual(self.target.read_bytes(), b"MZprevious")
        self.assertFalse(self.backup.exists())

    def test_full_staged_install_with_mocked_new_process(self):
        archive = package(self.source)
        stage = updater.prepare_update(self.target, self.release(archive), client=Client(archive),
                                       smoke=lambda _: None)
        with patch("updater.launch_checked") as start:
            updater.apply_staged_update(stage / "update-helper.exe")
            start.assert_called_once_with(self.target.resolve())
        self.assertEqual(self.target.read_bytes(), b"MZcandidate")
        backups = list(self.root.glob(updater.EXE + ".previous-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"MZprevious")
        self.assertEqual(self.config.read_bytes(), b"private profile data")
        self.assertFalse((stage / "verified.zip").exists())

    def test_staging_helper_detects_changed_candidate(self):
        archive = package(self.source)
        stage = updater.prepare_update(self.target, self.release(archive), client=Client(archive),
                                       smoke=lambda _: None)
        (stage / updater.EXE).write_bytes(b"MZchanged")
        with patch("updater.start_detached") as restart:
            with self.assertRaises(updater.UpdateError):
                updater.apply_staged_update(stage / "update-helper.exe")
            restart.assert_called_once_with(self.target.resolve())
        self.assertEqual(self.target.read_bytes(), b"MZprevious")


class EntryPointTests(unittest.TestCase):
    def test_helper_switch_only_used_in_frozen_app(self):
        import launcher
        import sys
        self.assertEqual(launcher.run(["--apply-update"]), 2)
        with patch.object(sys, "frozen", True, create=True), patch("updater.apply_staged_update") as helper:
            self.assertEqual(launcher.run(["--apply-update"]), 0)
            helper.assert_called_once_with(sys.executable)

    def test_source_ui_never_checks_network(self):
        from unittest.mock import Mock
        root, app = Mock(), Mock()
        updater.attach_update_ui(root, app)
        root.after.assert_not_called()


if __name__ == "__main__":
    unittest.main()
