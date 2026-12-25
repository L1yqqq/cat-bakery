![make.fun bounty](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf.svg)
![rank](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/L1yqqq/cat-bakery/rank.svg)
![reward](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/L1yqqq/cat-bakery/reward.svg)

# Midnight Cookies, Silenced Bell

A wordless gag drawn entirely by code for
[A Cat Secretly Running a Christmas Bakery](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)
on [make.fun](https://make.fun): at midnight the bakery cat is caught in
charge — chef hat and apron on, a tray of star cookies in one paw, the
other paw clamped over the counter bell so it cannot ring and give the
secret away, gingerbread baking in the oven and flour paw prints
trailing across the floor.

`main.py` (Python 3 standard library only) rasterises the scene with its
own shape primitives, supersampled for smooth edges, and writes a
1024x1024 PNG to `/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`).

Run locally:

    mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 -P -s main.py
