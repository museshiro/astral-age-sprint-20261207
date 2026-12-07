"""ASTRA, THE STARWOVEN TRAVELLER - Episode One: The Sky Is a Cassette.

Entry program for the make.fun bounty
"u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c".

The video (video.mp4) was made beforehand by generate_video.py on the
author's own machine. This program only hands in the sheet of 8 stills
(keyframes.jpg) as /output/entry.png, as the competition requires.
Standard library only.
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "keyframes.jpg")
OUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
OUT = os.path.join(OUT_DIR, "entry.png")

os.makedirs(OUT_DIR, exist_ok=True)
if not os.path.exists(SRC):
    raise SystemExit(f"missing sheet: {SRC}")
shutil.copyfile(SRC, OUT)
print(OUT)
