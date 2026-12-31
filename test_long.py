"""Tests for the long videos. They need the Time Twin project next to this one (folder time-twin, or TIME_TWIN)."""
import re
import unittest

import long as L


class Scripts(unittest.TestCase):
    def test_every_country_has_a_good_script(self):
        line = L.order([])
        self.assertGreater(len(line), 100)
        for i, c in enumerate(line):
            e = L.tell(c, i + 1); words = " ".join(s["say"] for s in e["script"])
            self.assertTrue(500 < len(words.split()) < 900, c)
            self.assertNotRegex(words, r"nan|None|\bthe the\b|  |\{|\}", c)
            self.assertNotRegex(words.lower(), r"\b(war|army|military|election|president|god|religio\w*|behind|backward)\b", c)
            self.assertLessEqual(len(e["title"]), 100)
            self.assertNotIn({c, e["k"]}, L.APART); self.assertNotIn(e["k"], L.QUIET); self.assertLessEqual(e["y"], e["now"] - 15)
            for s in e["script"]: self.assertNotRegex(s["speak"], r"\$|%|\b(19|20)\d\d\b(?! dollars)", s["say"])

    def test_numbers_come_from_the_world_bank_file(self):
        e = L.tell("np", 1); y = e["y"]
        self.assertEqual(e["it"]["income"], L.WORLD.series[e["k"]]["income"][y])
        self.assertIn(f"${round(L.RAW[e['k']][y]['income']):,}", " ".join(s["say"] for s in e["script"]))

    def test_a_country_is_not_used_twice(self):
        a = L.order([])
        self.assertEqual(len(a), len(set(a))); self.assertNotIn(a[0], L.order([a[0]]))


class Photos(unittest.TestCase):
    def test_the_list(self):
        self.assertGreater(len(L.PICS), 130)
        for c, v in L.PICS.items():
            self.assertIn(c, L.N)
            for name, file in v: self.assertRegex(file.lower(), r"\.(jpe?g|png|tiff?)$"); self.assertTrue(name.strip())
        first = L.order([])[:24]
        self.assertEqual([c for c in first if len(L.PICS.get(c, [])) < 1], [])

    def test_only_free_licenses(self):
        for good in ("CC BY 4.0", "CC BY 2.0", "CC BY 3.0 pl", "CC0", "Public domain"): self.assertTrue(L.FREE.match(good), good)
        for bad in ("CC BY-SA 4.0", "CC BY-NC 2.0", "CC BY-ND 2.0", "GFDL", "", "Fair use"): self.assertFalse(L.FREE.match(bad), bad)


if __name__ == "__main__":
    unittest.main()
