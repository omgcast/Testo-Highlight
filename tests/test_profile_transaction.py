"""A failed profile selection write must not partially commit the profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest
from unittest.mock import patch

from profiles import DEFAULT, Library


class ProfileTransactionTests(unittest.TestCase):
    def test_refused_selection_restores_modified_or_new_profile(self):
        with TemporaryDirectory() as td:
            lib=Library(td)
            lib.save("Saved",dict(DEFAULT,maximum=111))
            path=lib.file("Saved")
            # Preserve exact bytes of the old file, including user formatting.
            original=path.read_bytes()+b"\n"
            path.write_bytes(original)
            selection=lib.file("Default")
            original_selection=selection.read_bytes()
            replace=os.replace

            def deny_selection(src,dst):
                if Path(dst)==selection:
                    raise PermissionError("read-only selection file")
                replace(src,dst)

            with patch("profiles.os.replace",side_effect=deny_selection):
                for name in ("Saved","New"):
                    with self.subTest(name=name), self.assertRaises(PermissionError):
                        lib.save(name,dict(DEFAULT,maximum=999))
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(selection.read_bytes(),original_selection)
            self.assertFalse(lib.file("New").exists())
            self.assertEqual(lib.current,"Saved")
            self.assertEqual(lib.names["Saved"]["maximum"],111)
            self.assertNotIn("New",lib.names)
            self.assertEqual(list(lib.path.glob("*.tmp")),[])
            self.assertEqual(Library(td).names["Saved"]["maximum"],111)

    def test_refused_profile_replace_leaves_selection_intact(self):
        with TemporaryDirectory() as td:
            lib=Library(td)
            lib.save("Existing",dict(DEFAULT,maximum=10))
            expected={p.name:p.read_bytes() for p in lib.path.iterdir()}
            with patch("profiles.os.replace",side_effect=PermissionError), self.assertRaises(PermissionError):
                lib.save("Existing",dict(DEFAULT,maximum=55))
            self.assertEqual({p.name:p.read_bytes() for p in lib.path.iterdir()},expected)
            self.assertEqual(lib.names["Existing"]["maximum"],10)
