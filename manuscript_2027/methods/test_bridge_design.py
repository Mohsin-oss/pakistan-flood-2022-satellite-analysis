"""Prepared synthetic test for review. Run locally from this folder after approval."""
import numpy as np
from patch_rule import keep25
from test_patch_rule import bfs

def main():
    raw = np.zeros((5, 27), dtype=bool)
    raw[2, 1:26] = True
    slope = np.zeros_like(raw, dtype=np.float32)
    slope[2, 13] = 5
    for limit in (3, 5, 7):
        eligible = raw & (slope <= limit)
        expected = np.zeros_like(raw) if limit == 3 else raw
        for operation in (keep25, bfs):
            np.testing.assert_array_equal(operation(eligible), expected)
        if limit == 3:
            np.testing.assert_equal(np.count_nonzero(raw & ~eligible), 1)
            np.testing.assert_equal(np.count_nonzero(eligible & ~expected), 24)
    print("PASS: one bridge exclusion separates two 12-cell fragments.")

if __name__ == "__main__":
    main()
