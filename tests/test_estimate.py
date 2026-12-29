import unittest
from main import Rules
from profiles import buff_ids


class Estimate(unittest.TestCase):
    def setUp(self):
        rows=[["9",100,"","","!132404@8"],["8",90,"","","!190456@12"]]
        self.assertEqual(buff_ids([dict(rows=rows)]),[132404,190456])
        self.r=Rules(rows)

    def tick(self,t,event,other=0,flags=9):
        self.r.observe(t,{"9":(flags,event),"8":(9,other)},(0,0),lambda x: None)
        return self.r.choose(85,100,t)

    def test_timers(self):
        self.assertEqual(self.tick(0,3),"9")
        self.assertEqual(self.tick(1,5),"8")
        self.assertIsNone(self.tick(2,5,7))
        self.assertIsNone(self.tick(8.9,6,7))
        self.assertEqual(self.tick(9,6,7),"9")
        self.assertIsNone(self.tick(13,6,7,0))
        self.assertEqual(self.tick(14,6,7,0),"8")

    def test_visible_and_complete(self):
        self.r.resources=(-1,-1,{132404,190456})
        self.assertIsNone(self.tick(0,0))
        self.r.resources=(-1,-1,set())
        self.assertIsNone(self.tick(1,0))
        self.r.complete=True
        self.assertEqual(self.tick(2,0),"9")

    def test_no_false_success(self):
        self.tick(0,0)
        self.assertEqual(self.tick(1,2),"9")
        self.assertEqual(self.tick(2,2,0,1),"8")
        for invalid in ("!12@0","!12@1000","PROC@3","12@3"):
            with self.assertRaises(ValueError):
                Rules([["9",100,"","",invalid]])
