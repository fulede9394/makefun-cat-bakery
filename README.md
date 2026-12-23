# The Night Baker

[![make.fun](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)
[![rank](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/fulede9394/makefun-cat-bakery/rank.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)
[![reward](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/fulede9394/makefun-cat-bakery/reward.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)

A cat secretly running a Christmas bakery at night, caught mid-pipe:
chef hat and apron on, one paw raised in a "shh", the other squeezing a
piping bag over a cupcake. A brick oven glows with croissants inside,
frosted cupcakes and a gingerbread figure crowd the counter, flour
pawprints cross the worktop, and garlands, string lights and a wreath
dress the room -- while snow falls past a crescent moon outside the
window and the rooftops beyond sleep dark and empty.

Rendered entirely in pure Python (standard library only, no image
libraries): shapes are painted back-to-front onto a raw RGB buffer and
encoded as a 1024x1024 PNG. No text or lettering appears in the image.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024x1024) to `/output/` when that directory
exists, otherwise to `./output/`.
