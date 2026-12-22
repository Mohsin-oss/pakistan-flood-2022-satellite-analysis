"""Independent connected-component implementation used by prepared local QC."""
import numpy as np
from scipy import ndimage

def keep25(mask):
    labels, _ = ndimage.label(mask, structure=np.ones((3, 3), dtype='uint8'))
    sizes = np.bincount(labels.ravel())
    keep = sizes >= 25
    keep[0] = False
    return keep[labels]

def fixture():
    a = np.zeros((100, 100), dtype=bool)
    expected = np.zeros_like(a)
    a[2:6, 2:8] = True  # 24: reject
    a[2:7, 20:25] = True; expected[2:7, 20:25] = True  # 25: retain
    a[2:4, 40:53] = True; expected[2:4, 40:53] = True  # 26: retain
    for i in range(25):  # diagonal-only connectivity
        a[20+i, 2+i] = expected[20+i, 2+i] = True
    a[60, 2:26] = True  # separated 24-pixel fragment
    a[62, 2] = True  # isolated; must not bridge a masked/empty row
    a[60:80, 40:60] = True; expected[60:80, 40:60] = True  # larger than cap
    a[0, 70:95] = True; expected[0, 70:95] = True  # raster-edge patch
    return a, expected
