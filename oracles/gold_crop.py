"""Cut the vendored gold particle crop and its label from the external DM3 case.

Usage: .cache/oracles/bin/python -B oracles/gold_crop.py SOURCE_FOLDER OUTPUT_FOLDER
SOURCE_FOLDER holds gold-hrtem.dm3 and gold-hrtem-label.png of scientific/dm3/gold-hrtem-330kx-03.
"""
import hashlib
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from rsciio.digitalmicrograph import file_reader

X, Y, SIZE = 2080, 3328, 768
EXPECTED = {
    "gold-hrtem-crop.gsf": "010d70fb17074c401fe8e5b6e9ffb39d564c9564d3317bded5057c9ff1534b19",
    "gold-hrtem-crop-label.png": "9b338a2fd133fb12d62d8860807bb48fb8f2b881bd7f1524454922078d742700",
}

source, output = map(Path, sys.argv[1:])
signal = file_reader(str(source / "gold-hrtem.dm3"))[0]
box = np.s_[Y:Y+SIZE, X:X+SIZE]
field = SIZE * float(signal["axes"][0]["scale"]) * 1e-9
with Image.open(source / "gold-hrtem-label.png") as picture:
    label = np.asarray(picture)[box] > 0
# Gwyddion Simple Field: a text header, one to four zero bytes up to a multiple of four, then float32 rows.
header = (f"Gwyddion Simple Field 1.0\nXRes = {SIZE}\nYRes = {SIZE}\nXReal = {field:.12e}\nYReal = {field:.12e}\n"
          f"XYUnits = m\nTitle = Gold particles, crop ({X}, {Y}) of Au_UTC_330kX_2650e_0p1596s_03.dm3\n").encode()
samples = signal["data"][box].astype("<f4").tobytes()
(output / "gold-hrtem-crop.gsf").write_bytes(header + b"\0" * (4 - len(header) % 4) + samples)
Image.fromarray((label * 255).astype(np.uint8)).save(output / "gold-hrtem-crop-label.png", optimize=True)
for name, sha256 in EXPECTED.items():
    if hashlib.sha256((output / name).read_bytes()).hexdigest() != sha256:
        sys.exit(f"Changed bytes in {name}")
    print(name, sha256)
