#!/usr/bin/env python3
"""Fast checks for the room generator, result alignment and scoring."""

import hashlib
import unittest

import voxel_rooms as rooms


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class RoomTest(unittest.TestCase):
    def test_frozen_cases(self):
        totals = []
        for name, _, codes, data in rooms.samples():
            self.assertLessEqual(len(data), 256 * 1024)
            over, sound = rooms.misses(codes, codes)
            totals.append((name, len(codes), len(over), len(sound)))
        self.assertEqual(totals, [("new", 2000, 11, 0), ("held", 1000, 2, 0), ("extra", 2000, 13, 0)])

    def test_unchanged_forward_outcomes(self):
        # The new solver returns clean in each case. Only the old crack and split are false sound.
        self.assertEqual(rooms.misses("CCccc", "cwKST"), ([0, 1], [2, 3]))
        self.assertEqual(rooms.misses("CCccc", "ccccc"), ([0, 1], []))
        with self.assertRaises(ValueError):
            rooms.misses("cc", "c")

    def test_reference_and_alignment(self):
        a, b = "vox1:" + "a" * 32, "vox1:" + "b" * 32
        first = f"0 1000 0 4 35 clean 8 0 {a} {b}\n"
        last = f"1 1001 1 2 65 wear 16 1 {b} {a}\n"
        text = first + last
        ref = dict(cases=["cW"], worlds_sha256=digest(a + "\n" + b + "\n"),
                   results_sha256=digest(text.replace(" 35 ", " ").replace(" 65 ", " ")))
        self.assertEqual(rooms.parse_rows(text.encode(), 2, ref, True), ("cW", 100))
        self.assertEqual(rooms.parse_rows(text.replace(" 35 ", " 36 ").encode(), 2, ref, True), ("cW", 101))
        for bad in (first, text + last, first + first, last + first, text.replace(a, b),
                    text.replace("clean", "wear"), text.replace("1000", "1001"),
                    text.replace("wear", "timeout"), text.replace(" 65 ", " -1 ")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rooms.parse_rows(bad.encode(), 2, ref, False)
        with self.assertRaisesRegex(ValueError, "422d39e results"):
            rooms.parse_rows(text.replace(" 16 ", " 24 ").encode(), 2, ref, True)


if __name__ == "__main__":
    unittest.main()
