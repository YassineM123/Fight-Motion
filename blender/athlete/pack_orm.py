"""Packs occlusion (R), roughness (G) and metallic (B = 0) for the GLB."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, WORK

os.makedirs(os.path.join(WORK, "orm"), exist_ok=True)
for k in sys.argv[1:] or ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards"):
    a, r = (cv2.imread(os.path.join(OUT, "textures", "FM_%s_%s.png" % (k, n)), 0) for n in ("AO", "Roughness"))
    cv2.imwrite(os.path.join(WORK, "orm", "FM_%s_ORM.png" % k), np.dstack([np.zeros_like(a), r, a]), [cv2.IMWRITE_PNG_COMPRESSION, 1])
