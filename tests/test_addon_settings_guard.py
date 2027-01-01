"""A preserved, user-edited Buffs.lua must not prevent add-on startup."""
from pathlib import Path
import unittest

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


@unittest.skipUnless(LuaRuntime, "Lua fixture requires lupa")
class SavedBuffSettingsTests(unittest.TestCase):
    def test_unexpected_settings_do_not_block_startup_or_modify_user_value(self):
        src = (Path(__file__).resolve().parents[1] / "TestoHighlight" / "TestoHighlight.lua").read_text(encoding="utf-8-sig")
        for value in ('nil', 'true', '"legacy"', '7', '{0, false, "bad", 101}'):
            with self.subTest(value=value):
                lua = LuaRuntime()
                lua.execute("C_Timer={NewTicker=function(_,fn) update=fn end}; SlashCmdList={}")
                lua.execute("TestoHighlightBuffIDs="+value+"; original=TestoHighlightBuffIDs")
                lua.execute(src)
                self.assertTrue(lua.eval("type(SlashCmdList.TESTOHIGHLIGHT)=='function'"))
                self.assertTrue(lua.eval("rawequal(original, TestoHighlightBuffIDs)"))
