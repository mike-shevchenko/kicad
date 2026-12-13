"""Tests for ki_draw_outline.py. Run from the repository root as "python -m unittest"."""
# Written with the help of Kimi.

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import ki_draw_outline as tool  # noqa: E402


class SpecificationTest(unittest.TestCase):

    def test_comment_lines_are_ignored(self):
        specification = """
            # A comment before the expression.
            (rect J1
              # (outer 99 99)
              (outer 10 5)
                # An indented comment inside the expression.
            )
        """
        self.assertEqual(tool.sexpr(specification), ["rect", "J1", ["outer", "10", "5"]])


if __name__ == "__main__":
    unittest.main()
