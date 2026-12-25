#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import math
import os
import random
import struct
import zlib
from pathlib import Path
from functools import lru_cache

from math import (
    sin, cos, pi, tau, sqrt, hypot, atan2,
    floor, ceil, exp
)

random.seed(1225)

N = 1024
LIMIT = 1024 * 1024
OUTPUT = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")) / "entry.png"

pixels = bytearray(N * N * 3)

U = random.uniform
R = random.random
choice = random.choice

WHITE = "fff8df"
INK = "291213"
CREAM = "fff9e4 ffe5bd f2be91 c68b68 815044"
FUR = "ffde95 ffa13e e66917 a5370c 54180b"
RED = "ff5741 d82024 960b17 580916 300b14"
GOLD = "fffed2 ffda65 f8a921 b95a0c 602309"
BRONZE = "ffdb88 c47b31 814018 3d1a10"
WOOD = "ed9d4d a54c20 642713 321310"


# ============================================================
# RGB rasterizer
# ============================================================

@lru_cache(maxsize=None)
def rgb(c):
    if isinstance(c, tuple):
        return c
    return tuple(bytes.fromhex(c))


def clamp(x, lo=0, hi=255):
    return lo if x < lo else hi if x > hi else x


def mix(a, b, t):
    return (
        int(a[0] + (b[0] - a[0]) * t + .5),
        int(a[1] + (b[1] - a[1]) * t + .5),
        int(a[2] + (b[2] - a[2]) * t + .5)
    )


def gradient(colors, func):
    if isinstance(colors, str):
        cs = [rgb(c) for c in colors.split()]
    else:
        cs = [rgb(c) for c in colors]

    if len(cs) == 1:
        return lambda x, y: cs[0]

    lut = []

    for a, b in zip(cs, cs[1:]):
        for i in range(128):
            lut.append(mix(a, b, i / 128))

    n = len(lut)
    lut.append(cs[-1])

    def sample(x, y):
        t = int(func(x, y) * n)
        return lut[0 if t < 0 else n if t > n else t]

    return sample


def rad(x, y, w, h, colors):
    iw = 1 / max(.001, w)
    ih = 1 / max(.001, h)

    return gradient(
        colors,
        lambda a, b: hypot((a - x) * iw, (b - y) * ih)
    )


def vert(y, h, colors):
    return gradient(colors, lambda a, b: (b - y) / h)


def horiz(x, w, colors):
    return gradient(colors, lambda a, b: (a - x) / w)


def span(y, l, r, c, a=1):
    if y < 0 or y >= N:
        return

    l = max(0, round(l))
    r = min(N, round(r))

    if r <= l:
        return

    k = 3 * (y * N + l)

    fixed = None if callable(c) else rgb(c)
    variable_alpha = callable(a)

    if fixed is not None and a == 1:
        pixels[k:k + 3 * (r - l)] = bytes(fixed) * (r - l)
        return

    if a == 1:
        for x in range(l, r):
            v = c(x, y)
            pixels[k] = v[0]
            pixels[k + 1] = v[1]
            pixels[k + 2] = v[2]
            k += 3
        return

    for x in range(l, r):
        f = a(x, y) if variable_alpha else a

        if f > 0:
            v = fixed if fixed is not None else c(x, y)

            if f >= 1:
                pixels[k] = v[0]
                pixels[k + 1] = v[1]
                pixels[k + 2] = v[2]
            else:
                q = 1 - f
                pixels[k] = int(pixels[k] * q + v[0] * f + .5)
                pixels[k + 1] = int(pixels[k + 1] * q + v[1] * f + .5)
                pixels[k + 2] = int(pixels[k + 2] * q + v[2] * f + .5)

        k += 3


def dot(x, y, c, a=1):
    x = round(x)
    y = round(y)

    if not (0 <= x < N and 0 <= y < N):
        return

    k = (y * N + x) * 3
    v = c(x, y) if callable(c) else rgb(c)

    if a >= 1:
        pixels[k] = v[0]
        pixels[k + 1] = v[1]
        pixels[k + 2] = v[2]
    elif a > 0:
        q = 1 - a
        pixels[k] = int(pixels[k] * q + v[0] * a + .5)
        pixels[k + 1] = int(pixels[k + 1] * q + v[1] * a + .5)
        pixels[k + 2] = int(pixels[k + 2] * q + v[2] * a + .5)


def E(x, y, w, h, c, a=1):
    if w <= 0 or h <= 0:
        return

    for j in range(max(0, ceil(y - h)), min(N, ceil(y + h))):
        d = w * sqrt(max(0, 1 - ((j - y) / h) ** 2))
        span(j, x - d, x + d, c, a)


def rect(x, y, w, h, c, a=1):
    for j in range(max(0, round(y)), min(N, round(y + h))):
        span(j, x, x + w, c, a)


def P(pts, c, a=1):
    if len(pts) < 3:
        return

    rows = {}

    for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1]):
        if y > v:
            x, y, u, v = u, v, x, y

        if v == y:
            continue

        slope = (u - x) / (v - y)

        for j in range(max(0, ceil(y)), min(N, ceil(v))):
            rows.setdefault(j, []).append(x + slope * (j - y))

    for j, xs in rows.items():
        xs.sort()

        for l, r in zip(xs[::2], xs[1::2]):
            span(j, l, r, c, a)


def smooth(p, n=3, closed=True):
    p = list(p)

    for _ in range(n):
        pairs = zip(p, p[1:] + p[:1]) if closed else zip(p, p[1:])
        out = [] if closed else [p[0]]

        for (x, y), (u, v) in pairs:
            out.append((x * .75 + u * .25, y * .75 + v * .25))
            out.append((x * .25 + u * .75, y * .25 + v * .75))

        if not closed:
            out.append(p[-1])

        p = out

    return p


def B(p, c, a=1, n=3):
    P(smooth(p, n), c, a)


def stroke(p, w, c, a=1):
    if len(p) < 2 or w <= 0:
        return

    for (x, y), (u, v) in zip(p, p[1:]):
        length = hypot(u - x, v - y)

        if length < .001:
            continue

        f = w * .5 / length
        i, j = (v - y) * f, (x - u) * f

        P(
            [
                (x + i, y + j),
                (u + i, v + j),
                (u - i, v - j),
                (x - i, y - j)
            ],
            c,
            a
        )

    if w >= 2.5:
        for x, y in p:
            E(x, y, w / 2, w / 2, c, a)


def bezier(p0, p1, p2, p3, count=32):
    pts = []

    for i in range(count + 1):
        t = i / count
        q = 1 - t

        pts.append((
            q ** 3 * p0[0]
            + 3 * q * q * t * p1[0]
            + 3 * q * t * t * p2[0]
            + t ** 3 * p3[0],

            q ** 3 * p0[1]
            + 3 * q * q * t * p1[1]
            + 3 * q * t * t * p2[1]
            + t ** 3 * p3[1]
        ))

    return pts


def cubic(p0, p1, p2, p3, w, c, a=1, count=32):
    stroke(bezier(p0, p1, p2, p3, count), w, c, a)


def quad(x, y, u, v, s, t, count=24):
    return [
        (
            x * (1 - r) ** 2 + 2 * u * r * (1 - r) + s * r * r,
            y * (1 - r) ** 2 + 2 * v * r * (1 - r) + t * r * r
        )
        for r in (i / count for i in range(count + 1))
    ]


def Q(x, y, u, v, s, t, w, c, a=1):
    stroke(quad(x, y, u, v, s, t), w, c, a)


def taper(points, width, c, a=1, end=.12):
    left = []
    right = []
    m = len(points) - 1

    if m < 1:
        return

    for i, (x, y) in enumerate(points):
        ax, ay = points[max(0, i - 1)]
        bx, by = points[min(m, i + 1)]

        dx = bx - ax
        dy = by - ay
        length = max(.001, hypot(dx, dy))
        t = i / m

        w = width * .5 * ((1 - t) + end * t)
        nx = -dy * w / length
        ny = dx * w / length

        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))

    P(left + right[::-1], c, a)


def strand(x, y, angle, length, width, c, a=1, bend=0):
    dx, dy = cos(angle), sin(angle)

    p = [
        (x, y),
        (
            x + dx * length * .52 - dy * bend,
            y + dy * length * .52 + dx * bend
        ),
        (x + dx * length, y + dy * length)
    ]

    taper(p, width, c, a, .03)


def oval(x, y, w, h, angle, c, a=1, steps=72):
    ca, sa = cos(angle), sin(angle)

    p = [
        (
            x + w * cos(t) * ca - h * sin(t) * sa,
            y + w * cos(t) * sa + h * sin(t) * ca
        )
        for t in (tau * i / steps for i in range(steps))
    ]

    P(p, c, a)


def arc(x, y, w, h, start, end, size, c, a=1, steps=48):
    p = [
        (
            x + w * cos(t),
            y + h * sin(t)
        )
        for t in (
            start + (end - start) * i / steps
            for i in range(steps + 1)
        )
    ]

    stroke(p, size, c, a)


def glow(x, y, r, c, a=1):
    if r <= 0:
        return

    inv = 1 / (r * r)

    E(
        x, y, r, r, c,
        lambda i, j: a * max(
            0, 1 - ((i - x) ** 2 + (j - y) ** 2) * inv
        ) ** 3
    )


def soft(x, y, w, h, c, a=1):
    if w <= 0 or h <= 0:
        return

    iw = 1 / (w * w)
    ih = 1 / (h * h)

    E(
        x, y, w, h, c,
        lambda i, j: a * max(
            0, 1 - (i - x) ** 2 * iw - (j - y) ** 2 * ih
        ) ** 2
    )


def ball(x, y, w, h, colors):
    E(
        x, y, w, h,
        rad(x - .24 * w, y - .36 * h, 1.28 * w, 1.32 * h, colors)
    )


def star_points(x, y, r, k=.53, angle=0):
    return [
        (
            x + sin(angle + i * pi / 5) * r * (k if i % 2 else 1),
            y - cos(angle + i * pi / 5) * r * (k if i % 2 else 1)
        )
        for i in range(10)
    ]


def star(x, y, r, c, k=.53, angle=0, a=1):
    P(smooth(star_points(x, y, r, k, angle), 1), c, a)


def sparkle(x, y, size, c=WHITE, a=1):
    P(
        [
            (x, y - size),
            (x + size * .16, y - size * .16),
            (x + size * .75, y),
            (x + size * .16, y + size * .16),
            (x, y + size),
            (x - size * .16, y + size * .16),
            (x - size * .75, y),
            (x - size * .16, y - size * .16)
        ],
        c, a
    )


def hair(x, y, w, h, n, angle, length, colors, opacity=.22):
    colors = colors.split()

    for _ in range(n):
        t = U(0, tau)
        d = sqrt(R())

        u = x + d * w * cos(t)
        v = y + d * h * sin(t)

        b = angle + U(-.35, .35)
        l = U(.3, 1) * length

        strand(
            u, v, b, l,
            U(.5, 2.1),
            choice(colors),
            U(.04, opacity),
            U(-1.2, 1.2)
        )


def snowflake(x, y, r, c, a=1):
    for k in range(3):
        t = k * pi / 3
        dx, dy = r * cos(t), r * sin(t)

        stroke(
            [(x - dx, y - dy), (x + dx, y + dy)],
            max(.7, r * .23), c, a
        )

    E(x, y, r * .27, r * .27, c, a)


# ============================================================
# Midnight bakery interior
# ============================================================

for y in range(N):
    span(
        y, 0, N,
        rad(473, 364, 790, 720, "2b3546 172135 10172c 24151d 381c16")
    )

soft(850, 560, 390, 450, "9d441f", .23)
soft(74, 586, 250, 344, "b95720", .28)

for x in range(0, N, 67):
    rect(x, 0, 3, 897, "080c19", .24)
    rect(x + 4, 0, 1, 897, "a66842", .12)

for _ in range(360):
    x = U(0, N)
    y = U(0, 890)

    stroke(
        [(x, y), (x + U(-2, 2), y + U(6, 45))],
        U(.4, 1.3),
        choice(["b47c54", "080b14", "63402d"]),
        U(.025, .09)
    )


# ============================================================
# Arched winter window
# ============================================================

def window_path(x, y, w, h, bottom):
    return [
        (x + w * cos(t), y + h * sin(t))
        for t in (pi + pi * i / 96 for i in range(97))
    ] + [(x + w, bottom), (x - w, bottom)]


for w, h, c in [
    (191, 199, "160e13"),
    (185, 193, "784125"),
    (180, 188, "3a221d"),
    (171, 180, "a05a31"),
    (166, 175, "291a1d"),
    (157, 166, "091337")
]:
    P(window_path(143, 184, w, h, 565), c)

P(
    window_path(143, 184, 153, 162, 549),
    vert(15, 538, "060e2e 0d2150 18376b 284b81 5e7eac")
)

soft(130, 260, 151, 277, "335baf", .35)
soft(49, 132, 69, 110, "a7c8ff", .12)

for _ in range(130):
    x, y = U(0, 293), U(34, 542)

    if y < 184 and ((x - 143) / 151) ** 2 + ((y - 184) / 160) ** 2 > 1:
        continue

    r = U(2, 8)
    soft(x, y, r, r, "9dbdff", U(.08, .35))


def pine_tree(x, y, scale, dark, mid, snow):
    stroke(
        [(x, y + 17 * scale), (x, y + 288 * scale)],
        8 * scale, dark
    )

    for i in range(7):
        yy = y + i * 32 * scale
        ww = (15 + i * 10) * scale

        for s in [-1, 1]:
            p = [
                (x, yy),
                (x + s * ww * .45, yy + 29 * scale),
                (x + s * ww, yy + 52 * scale),
                (x + s * ww * .69, yy + 51 * scale),
                (x + s * ww * .78, yy + 64 * scale),
                (x, yy + 49 * scale)
            ]

            P(p, dark)

            taper(
                quad(
                    x, yy + 4 * scale,
                    x + s * ww * .42, yy + 23 * scale,
                    x + s * ww, yy + 52 * scale,
                    12
                ),
                11 * scale, mid, .92, .25
            )

            taper(
                quad(
                    x, yy + 4 * scale,
                    x + s * ww * .4, yy + 30 * scale,
                    x + s * ww, yy + 49 * scale,
                    12
                ),
                7 * scale, snow, .92, .15
            )

            for _ in range(7):
                t = R()

                E(
                    x + s * ww * t,
                    yy + (6 + 43 * t) * scale,
                    U(2, 6) * scale,
                    U(1, 4) * scale,
                    snow,
                    U(.35, .8)
                )


pine_tree(225, 254, .83, "11264e", "32578b", "7498cb")
pine_tree(49, 203, 1.02, "091e42", "31558d", "a1beec")
pine_tree(133, 360, .62, "102952", "3f6599", "a8c6ef")

B(
    [
        (-25, 514), (59, 492), (122, 510),
        (214, 485), (302, 521),
        (304, 552), (-24, 552)
    ],
    "a3bce6", .85
)

for _ in range(380):
    x, y = U(0, 294), U(29, 542)

    if y < 184 and ((x - 143) / 151) ** 2 + ((y - 184) / 160) ** 2 > 1:
        continue

    r = U(.55, 3.2)

    if r > 2.7:
        glow(x, y, r * 2.6, "d2eaff", .19)

    E(
        x, y, r, r * U(.85, 1.25),
        choice(["d9eaff", "bcd4ff", "f1f5ff"]),
        U(.35, .95)
    )

for x, y, r in [
    (42, 102, 5), (101, 66, 4), (201, 122, 5),
    (251, 307, 4), (105, 284, 4), (183, 355, 3),
    (77, 436, 5), (254, 468, 4)
]:
    snowflake(x, y, r, "e1efff", .9)

for y in [174, 367, 531]:
    p = [(0, y), (298, y + 27)]

    stroke(p, 23, "100e1a", .85)
    stroke(p, 17, "4e2b23")
    stroke(p, 10, "321b19")
    stroke([(0, y - 7), (298, y + 20)], 2, "ae6b42", .65)

    for j in range(25):
        x = j * 12 + U(-3, 3)
        yy = y + x * .09 - 11

        E(
            x, yy, U(6, 13), U(2, 6),
            choice(["aac6fa", "809ed8", "cadbff"]),
            .88
        )

for x in [148, 291]:
    stroke([(x, 25), (x + 3, 551)], 22, "170f18")
    stroke([(x, 25), (x + 3, 551)], 15, "543023")
    stroke([(x, 25), (x + 3, 551)], 9, "301919")

    stroke(
        [(x - 5, 28), (x - 2, 549)],
        2, "a46644", .68
    )

arc(143, 184, 157, 166, pi, tau, 6, "4c2a21")
arc(143, 184, 162, 171, pi, tau, 2, "b07148", .8)

rect(0, 543, 316, 23, vert(543, 23, "aa6339 562d21 261318"))
rect(0, 544, 315, 3, "e19d62", .65)


# ============================================================
# Shelves, jars, pastries and candy canes
# ============================================================

def shelf(y, left, right):
    rect(left, y + 9, right - left, 37, "100e14", .72)

    rect(
        left, y, right - left, 28,
        vert(y, 28, "ce7834 8f4422 5c2818 301317")
    )

    rect(left, y + 2, right - left, 3, "e39852", .78)
    rect(left, y + 20, right - left, 2, "251113", .8)

    for _ in range(130):
        x = U(left, right)
        yy = U(y + 3, y + 25)

        span(
            int(yy), x, min(right, x + U(8, 69)),
            choice(["ffca7c", "34130c", "ad5527"]),
            U(.15, .44)
        )


shelf(458, 720, 1024)
shelf(621, 0, 1024)


def jar(x, bottom, w, h, kind=0):
    top = bottom - h

    soft(x, bottom, w * 1.4, 13, "160d14", .75)

    shape = [
        (x - w * .74, top + 6),
        (x + w * .74, top + 6),
        (x + w * .74, top + 19),
        (x + w, top + 29),
        (x + w, bottom - 5),
        (x + w * .8, bottom),
        (x - w * .8, bottom),
        (x - w, bottom - 5),
        (x - w, top + 29),
        (x - w * .74, top + 19)
    ]

    B(
        shape,
        horiz(
            x - w, w * 2,
            "643e31 99715b 49312d 251f25 654532 9c6844"
        ),
        .78
    )

    if kind == 0:
        for j in range(3):
            for i in range(3):
                xx = x + (i - 1) * w * .48 + U(-3, 3)
                yy = bottom - 11 - j * h * .18 + U(-4, 4)

                ball(
                    xx, yy, w * .25, w * .22,
                    "ffd07c c07230 7e3416 42180f"
                )

                for _ in range(3):
                    E(
                        xx + U(-4, 4), yy + U(-3, 3),
                        1.3, 1.1, "542411", .9
                    )

    elif kind == 1:
        B(
            [
                (x - w * .86, top + h * .56),
                (x, top + h * .49),
                (x + w * .87, top + h * .57),
                (x + w * .88, bottom - 3),
                (x - w * .88, bottom - 3)
            ],
            vert(top + h * .5, h * .51, "f1c891 ad794f 6e4835"),
            .8
        )

    else:
        for i in range(21):
            xx = x + U(-w * .73, w * .73)
            yy = bottom - U(8, h * .5)

            ball(
                xx, yy, U(3, 7), U(3, 7),
                choice([
                    "ffb263 c0471b 641e0d",
                    "ff6b4c c01e1b 57110f",
                    "ffde9c b77a3d 663117"
                ])
            )

    B(shape, "cac4b7", .06)

    cubic(
        (x - w * .6, top + 18),
        (x - w * .95, top + 30),
        (x - w * .87, bottom - 16),
        (x - w * .79, bottom - 9),
        3, "f4c794", .52
    )

    stroke(
        [(x + w * .77, top + 35), (x + w * .77, bottom - 12)],
        2, "ffb55d", .37
    )

    E(x, bottom - 4, w * .85, 4, "d79b6c", .25)
    E(x, top + 9, w * .84, 7, "57311d")

    rect(
        x - w * .83, top, w * 1.66, 11,
        vert(top, 11, "c1915d 81502b 472315")
    )

    E(x, top, w * .83, 5, "bc8a4b")
    E(x, top - 1, w * .68, 3, "e8b46e", .55)


jar(811, 454, 35, 106, 1)
jar(936, 617, 39, 104, 0)
jar(1006, 616, 42, 92, 2)


def candy_cane(x, y, scale, tilt):
    points = []

    for i in range(21):
        t = i / 20
        points.append((0, -t * 102 * scale))

    for i in range(1, 29):
        a = pi * i / 28
        points.append((
            -17 * scale + 17 * scale * cos(a),
            -102 * scale - 19 * scale * sin(a)
        ))

    ca, sa = cos(tilt), sin(tilt)

    points = [
        (x + u * ca - v * sa, y + u * sa + v * ca)
        for u, v in points
    ]

    stroke(points, 13 * scale, "721916")
    stroke(points, 11 * scale, "fff0cd")

    for i in range(0, len(points) - 1, 5):
        stroke(points[i:i + 3], 10.7 * scale, "ce241f")

    stroke(
        [(u - 2, v - 1) for u, v in points],
        1.6 * scale, "fff8cf", .72
    )


candy_cane(991, 608, 1.03, -.23)
candy_cane(1009, 607, 1.09, .12)
candy_cane(982, 605, .94, .35)

B(
    [
        (966, 532), (1036, 532),
        (1028, 618), (971, 618)
    ],
    "ffe2af", .14
)

stroke([(970, 539), (976, 608)], 3, "ffcf8c", .55)
E(1001, 534, 36, 6, "ffd391", .4)


# Glass cake stand

E(946, 453, 47, 5, "db9b61", .6)

B(
    [
        (934, 446), (941, 407), (951, 407),
        (959, 446), (979, 451), (916, 451)
    ],
    vert(405, 47, "d8a67c 6c4035 d5935c"),
    .76
)

E(946, 408, 80, 12, "7f4b34")
E(946, 403, 80, 9, "e0a271", .82)
E(946, 399, 73, 6, "633525")

for x, y, r in [(900, 388, 24), (944, 379, 28), (986, 387, 23)]:
    star(x, y + 4, r, "76310f")
    star(x, y, r, "dc8744")
    star(x, y - 2, r * .82, "f6b76d")

dome = bezier(
    (867, 403), (858, 286),
    (1024, 283), (1025, 403), 70
)

P(dome + [(867, 403)], "b9d6ed", .085)
stroke(dome, 5, "efb985", .43)
stroke(dome[4:22], 3, "fff1d5", .68)

cubic(
    (882, 379), (879, 348),
    (897, 328), (917, 324),
    5, "e5edff", .32
)

ball(946, 302, 15, 13, "ffe4b1 b48060 654436")
E(941, 298, 4, 3, WHITE, .9)

glow(923, 338, 26, "ffbd52", .37)
E(923, 338, 8, 4, "fff3b5", .9)


# ============================================================
# Antique lantern
# ============================================================

glow(33, 548, 195, "ff8015", .55)
glow(33, 550, 106, "ffac22", .49)

E(30, 617, 74, 12, "29120d", .85)
E(30, 605, 65, 14, "703417")
E(30, 600, 64, 10, "e18c38")

rect(-25, 477, 109, 120, "442318")

rect(
    -12, 482, 84, 110,
    rad(25, 558, 72, 100, "fffcca ffce4c f58a12 9a3609")
)

for x in [-9, 64, 79]:
    stroke([(x, 474), (x, 599)], 9, "3b1b12")
    stroke([(x - 2, 477), (x - 2, 597)], 2, "d88b41", .9)

E(28, 470, 77, 13, "491f12")
E(28, 466, 77, 9, "a75d23")

B(
    [
        (-37, 465), (-24, 437), (8, 419),
        (10, 400), (46, 400), (48, 418),
        (79, 437), (95, 465)
    ],
    rad(17, 422, 79, 63, "a36b39 68331c 2d1715 130e12")
)

Q(-32, 460, 27, 452, 92, 460, 3, "dd8e3c")
ball(28, 398, 21, 13, BRONZE)
ball(28, 386, 9, 9, BRONZE)

arc(28, 383, 20, 27, pi, tau, 5, "603319")
arc(28, 383, 20, 27, pi, tau, 1.5, "d69150")

B(
    [
        (26, 582), (12, 572), (11, 552),
        (25, 528), (21, 511), (39, 535),
        (45, 559), (42, 575)
    ],
    vert(514, 70, "ffde4e fff9a6 fffedb ffb52f")
)

E(27, 562, 8, 18, "fffde7")
glow(27, 551, 65, "ffef83", .46)

stroke([(1, 487), (1, 585)], 3, "fff3c9", .46)
stroke([(54, 491), (54, 532)], 2, "fff4bc", .33)

for _ in range(45):
    x = U(0, 61)
    y = U(489, 588)
    E(x, y, U(.5, 1.8), U(.7, 2.3), "fff7bc", U(.18, .5))


# ============================================================
# Antique midnight clock
# ============================================================

CX, CY = 883, 145

soft(CX + 7, CY + 15, 152, 157, "060912", .91)

for r, c in [
    (134, "190e11"),
    (131, "4d2819"),
    (128, "a36228"),
    (125, "4e2414"),
    (121, "321712"),
    (118, "b37230"),
    (115, "e8a84a"),
    (112, "6c3215"),
    (109, "2f160f"),
    (106, "f8d09b")
]:
    E(CX, CY, r, r, c)

E(
    CX, CY, 105, 105,
    rad(CX - 12, CY - 19, 137, 139, "ffebbd f9cea0 e9aa74 a96742")
)

arc(CX, CY, 125, 125, 3.42, 5.33, 3.2, "ffc674", .9)
arc(CX, CY, 120, 120, .22, 1.74, 3, "c67b39", .7)
arc(CX, CY, 114, 114, 3.18, 5.42, 2.1, "fff0a7", .79)
arc(CX, CY, 104, 104, 0, tau, 2, "8c542e", .65)

for _ in range(300):
    t = U(0, tau)
    r = sqrt(R()) * 101

    dot(
        CX + r * cos(t),
        CY + r * sin(t),
        choice(["8f532e", "fff6d5"]),
        U(.05, .18)
    )

for i in range(60):
    t = i * tau / 60
    major = i % 5 == 0

    r1 = 80 if major else 94
    r2 = 100 if major else 99

    stroke(
        [
            (CX + r1 * sin(t), CY - r1 * cos(t)),
            (CX + r2 * sin(t), CY - r2 * cos(t))
        ],
        4.8 if major else 1.15,
        "321910" if major else "805033",
        1 if major else .72
    )

arc(CX, CY, 76, 76, 0, tau, .8, "b87b51", .4)

P(
    [
        (CX + 3, CY + 11),
        (CX + 5, CY - 68),
        (CX + 11, CY - 76),
        (CX + 4, CY - 96),
        (CX - 2, CY - 75),
        (CX + 1, CY + 11)
    ],
    "7d482d", .43
)

P(
    [
        (CX - 3, CY + 13),
        (CX - 4, CY - 61),
        (CX - 8, CY - 71),
        (CX, CY - 94),
        (CX + 8, CY - 71),
        (CX + 4, CY - 61),
        (CX + 3, CY + 13)
    ],
    "21120f"
)

P(
    [
        (CX - 3, CY + 8),
        (CX - 7, CY - 40),
        (CX, CY - 67),
        (CX + 7, CY - 40),
        (CX + 3, CY + 8)
    ],
    "130e0e"
)

stroke(
    [(CX - 1, CY - 5), (CX - 1, CY - 83)],
    1.3, "68412e", .72
)

ball(CX, CY, 10, 10, "7d4d2e 2b1710 100a0b")
ball(CX, CY, 5, 5, GOLD)
E(CX - 1, CY - 2, 2, 1.5, WHITE)


# ============================================================
# Christmas garland and warm fairy lights
# ============================================================

def garland_y(x):
    return 14 + 28 * cos(x / 88) + 11 * sin(x / 37)


branch = [(x, garland_y(x) - 14) for x in range(-10, 1040, 8)]

stroke(branch, 37, "0a1718")
stroke(branch, 15, "302919")

for x in range(-10, 1045, 3):
    y = garland_y(x)

    for j in range(9):
        b = U(.28, 2.83)
        length = U(16, 54)

        if x < 130 or 208 < x < 305:
            length *= 1.22

        strand(
            x + U(-5, 5), y - U(2, 31),
            b, length, U(1.1, 3.8),
            choice([
                "10241d", "183428", "243d25",
                "173023", "435029", "314523"
            ]),
            U(.65, 1),
            U(-3, 3)
        )

    for j in range(3):
        strand(
            x, y - U(2, 21),
            U(.45, 2.7), U(11, 38), U(.65, 1.6),
            choice(["7b7934", "59632b", "889044"]),
            U(.29, .71)
        )

wire = [
    (x, garland_y(x) + 4 + 6 * sin(x / 22))
    for x in range(-10, 1040, 4)
]

stroke(wire, 2, "342816", .84)

lights = [
    (7, 76), (70, 35), (139, 11), (222, 13),
    (306, 46), (361, 25), (421, 9), (495, 5),
    (594, 33), (650, 14), (766, 7), (838, 11),
    (941, 7), (1008, 24)
]

for i, (x, y) in enumerate(lights):
    b = U(-.5, .5)

    stroke(
        [(x - 4 * sin(b), y - 13), (x, y - 5)],
        6, "624119"
    )

    glow(x, y, 43, "ff8d07", .53)
    glow(x, y, 24, "ffb62c", .72)
    glow(x, y, 13, "ffda57", .84)

    oval(
        x, y, 6.6, 8.4, b,
        rad(x - 2, y - 2, 10, 11, "fffef0 fff8bb ffc53e e57e09")
    )

    E(x - 1, y - 2, 3, 4, "fffef2")

    if i % 3 == 0:
        sparkle(x, y, 12, "fff3b6", .75)


def holly(x, y, scale, angle):
    for j in range(3):
        b = angle + (j - 1) * .97
        ca, sa = cos(b), sin(b)

        def hp(u, v):
            return (
                x + scale * (u * ca - v * sa),
                y + scale * (u * sa + v * ca)
            )

        p = [
            hp(0, 0), hp(7, -8), hp(13, -7),
            hp(19, -13), hp(26, -6), hp(36, 0),
            hp(25, 6), hp(20, 12), hp(13, 7), hp(7, 8)
        ]

        P(p, choice(["174127", "24542b", "1e4b27"]))
        stroke([hp(1, 0), hp(31, 0)], 1.25 * scale, "85a044", .75)

    for dx, dy, r in [(-5, 2, 6), (5, 5, 6), (3, -5, 5)]:
        ball(
            x + dx * scale, y + dy * scale,
            r * scale, r * scale,
            "ff9973 eb2723 a70d14 4e0810"
        )

        E(
            x + (dx - 1) * scale,
            y + (dy - 2) * scale,
            1.4 * scale, 1.2 * scale, WHITE, .83
        )


holly(443, 32, 1.6, 3.9)
holly(1020, 61, 1.05, 3.6)

for s in [-1, 1]:
    B(
        [
            (712, 20), (712 + s * 83, -17),
            (712 + s * 89, 46), (712 + s * 56, 48),
            (712 + s * 19, 34)
        ],
        rad(714 + s * 45, 5, 63, 58, RED)
    )

    B(
        [
            (712, 22), (712 + s * 53, 36),
            (712 + s * 66, 103),
            (712 + s * 42, 88),
            (712 + s * 26, 120)
        ],
        vert(24, 96, "6e0912 ba1020 760914")
    )

    Q(
        712 + s * 9, 25,
        712 + s * 45, 10,
        712 + s * 76, 20,
        3, "f64839", .55
    )

    Q(
        712 + s * 15, 33,
        712 + s * 45, 56,
        712 + s * 42, 91,
        2, "ee3940", .49
    )

ball(712, 23, 16, 18, RED)


# ============================================================
# Cat body and apron
# ============================================================

soft(529, 785, 324, 270, "110d13", .8)

ball(523, 759, 267, 305, FUR)

for i in range(10):
    s = -1 if i % 2 == 0 else 1
    y = 700 + i * 22

    taper(
        quad(
            535 + s * 232, y,
            535 + s * 188, y + 4,
            535 + s * 141, y + 31,
            18
        ),
        24, "80250c", .57
    )

hair(
    510, 780, 245, 181,
    3900, 1.8, 13,
    "ffd387 ffa343 7c240d 50200f", .24
)

apron = [
    (285, 926), (321, 846), (388, 763),
    (400, 675), (388, 649), (429, 638),
    (528, 645), (641, 638), (688, 645),
    (695, 730), (725, 779), (817, 908)
]

B(
    [(x + 8, y + 9) for x, y in apron],
    "5c2816", .72
)

B(
    apron,
    rad(510, 720, 317, 274, "ffe4b6 f4c38f d49769 a65c39 6e3725")
)

for i in range(12):
    x = 326 + i * 39
    anchor = 548 + (x - 548) * .52

    B(
        [
            (anchor, 761), (x - 13, 901),
            (x + 21, 904), (anchor + 17, 775)
        ],
        "925033", .23
    )

    taper(
        quad(
            anchor + 7, 775,
            (anchor + x) / 2 + 7, 818,
            x + 4, 900, 16
        ),
        5, "ffe6b6", .48
    )

for x, d in [(403, 35), (669, -24)]:
    p = [(x, 676), (x + d, 548)]

    stroke(p, 45, "8c4c32", .65)
    stroke(p, 37, "e7ac78")
    stroke(
        [(x - 8, 673), (x + d - 8, 548)],
        9, "ffe0a9", .82
    )

    stroke(
        [(x + 10, 673), (x + d + 10, 548)],
        3, "ad6d47", .65
    )

for x in range(401, 690, 17):
    Q(x, 650, x + 3, 669, x + 13, 660, 3, "9a5434", .5)

Q(399, 654, 532, 676, 688, 650, 18, "c88857")
Q(399, 649, 532, 668, 688, 646, 8, "ffda9d")

for i in range(39):
    t = i / 38
    x = 404 + 280 * t
    y = 651 + 13 * sin(pi * t)

    stroke([(x, y), (x + 3, y)], 1.1, "ab6a42", .8)

Q(357, 760, 531, 853, 713, 744, 43, "834327", .54)
Q(356, 752, 531, 842, 710, 736, 39, "cf8d59")
Q(359, 745, 531, 828, 710, 728, 16, "f5c68d")
Q(360, 739, 531, 820, 710, 724, 4, "ffe6b7")

for s in [-1, 1]:
    B(
        [
            (557, 802), (557 + s * 59, 762),
            (557 + s * 125, 809),
            (557 + s * 107, 853),
            (557 + s * 51, 819)
        ],
        rad(559 + s * 62, 789, 92, 78, CREAM)
    )

    B(
        [
            (558, 797), (558 + s * 11, 913),
            (558 + s * 83, 913), (558 + s * 54, 839)
        ],
        vert(791, 132, "ffe0a3 d89d66 a9623e")
    )

    Q(
        557 + s * 8, 801,
        557 + s * 62, 792,
        557 + s * 102, 824,
        4, "ffdfaa", .8
    )

ball(558, 804, 23, 28, CREAM)

Q(548, 787, 553, 805, 570, 821, 3, "a86340", .65)


# ============================================================
# Sleeves and tray-supporting paw
# ============================================================

ball(329, 688, 67, 94, FUR)

for i in range(3):
    Q(
        282 + i * 8, 705 + i * 21,
        325, 720 + i * 17,
        379 - i * 7, 688 + i * 15,
        13, "8c2b0c", .74
    )

hair(328, 692, 62, 87, 1400, 1.5, 15, "ffd287 8e2b0c", .3)

ball(779, 620, 119, 112, FUR)

for i in range(4):
    taper(
        bezier(
            (695 + i * 39, 645),
            (687 + i * 43, 599),
            (735 + i * 41, 532),
            (795 + i * 28, 559 + i * 17),
            33
        ),
        25 - i * 2,
        "8b2b0a", .8, .28
    )

    taper(
        bezier(
            (701 + i * 39, 644),
            (692 + i * 43, 599),
            (738 + i * 41, 539),
            (795 + i * 28, 565 + i * 17),
            33
        ),
        4, "ffad4e", .52
    )

hair(
    777, 621, 113, 105, 4000,
    -.66, 19, "ffde94 ffa744 8b2b0b 61200e", .29
)

for i in range(100):
    t = U(-1.47, .45)

    strand(
        779 + 114 * cos(t),
        620 + 105 * sin(t),
        t + U(-.2, .2),
        U(3, 15), U(.8, 1.9),
        choice(["ffd687", "f79031", "ffbd63"]),
        U(.48, .94)
    )

soft(288, 648, 100, 47, "552311", .78)

oval(
    282, 652, 83, 40, .19,
    rad(254, 640, 102, 65, CREAM)
)

for i in range(4):
    x = 226 + i * 34
    y = 638 + i * 7

    oval(
        x, y, 25, 32, -.35,
        rad(x - 6, y - 10, 33, 43, CREAM)
    )

    hair(
        x, y, 22, 27, 250,
        1.2, 8, "fff7d9 a46549", .23
    )

    if i > 0:
        Q(
            x - 22, y - 10,
            x - 24, y + 9,
            x - 8, y + 21,
            2.1, "8d503c", .64
        )


# ============================================================
# Knitted scarf
# ============================================================

for i in range(17):
    x = 405 + i * 8

    points = [
        (x + 22, 700),
        (x + 11, 730 + U(-4, 5)),
        (x, 751 + i * 1.9 + U(-4, 5))
    ]

    stroke(points, 6, "6e0711")
    stroke([(u - 1, v) for u, v in points], 2, "d52724", .84)

B(
    [
        (399, 713), (449, 618), (507, 551),
        (598, 554), (552, 669), (531, 755)
    ],
    vert(548, 211, "580810 9c0e15 c31919 8a0911")
)

for i in range(14):
    x = 414 + i * 9

    Q(
        x, 712 + i * 2,
        x + 22, 657,
        x + 67, 584,
        2.7, "ef3c2b", .32
    )

Q(385, 518, 515, 721, 783, 510, 103, "430b10", .92)
Q(387, 510, 517, 704, 780, 505, 91, vert(463, 185, RED))

for i in range(8):
    Q(
        396 + i * 4, 490 + i * 8,
        513, 663 + i * 7,
        757 + i * 3, 490 + i * 7,
        2.4,
        choice(["f33b29", "5d0a12", "ff7350"]),
        .4
    )

for _ in range(1400):
    t = R()
    x = 393 * (1 - t) ** 2 + 2 * 517 * t * (1 - t) + 780 * t * t
    y = 510 * (1 - t) ** 2 + 2 * 704 * t * (1 - t) + 505 * t * t

    y += U(-31, 31)

    strand(
        x, y, U(-.9, .4), U(2, 7),
        U(.6, 1.6),
        choice(["ff5a3d", "5e0710", "e12425"]),
        U(.13, .37)
    )


# ============================================================
# Puffy white chef hat
# ============================================================

hat_outline = [
    (235, 330), (213, 298), (220, 249),
    (244, 205), (292, 178), (307, 130),
    (349, 93), (410, 86), (451, 53),
    (517, 31), (575, 38), (635, 63),
    (676, 113), (685, 162), (667, 201),
    (617, 230), (562, 244), (474, 277),
    (385, 321), (305, 342)
]

B(
    [(x + 3, y + 10) for x, y in hat_outline],
    "2f1716", .8
)

B(
    hat_outline,
    rad(
        475, 157, 276, 201,
        "fff7da ffd9a5 e9b58e c58e76 76505a"
    )
)

soft(293, 245, 79, 83, "fff3d0", .48)
soft(397, 151, 108, 81, "fff2ce", .58)
soft(520, 102, 104, 68, "fff4d3", .48)
soft(608, 148, 76, 76, "fff0c0", .45)

for p0, p1, p2, p3, width in [
    ((269, 278), (306, 236), (321, 219), (402, 264), 32),
    ((340, 186), (353, 160), (404, 190), (430, 246), 25),
    ((476, 103), (449, 134), (465, 189), (485, 223), 29),
    ((588, 119), (570, 163), (527, 180), (519, 224), 21),
    ((651, 142), (632, 195), (594, 195), (565, 221), 18)
]:
    points = bezier(p0, p1, p2, p3, 32)

    taper(points, width, "9d624b", .34, .43)
    taper(
        [(x - 5, y - 4) for x, y in points],
        width * .36, "ffedc0", .46, .23
    )

cubic(
    (224, 288), (210, 241), (244, 197), (294, 177),
    4, "b7c9f2", .76
)

cubic(
    (296, 174), (310, 109), (356, 88), (411, 88),
    4, "ccd7fa", .72
)

cubic(
    (412, 87), (479, 25), (556, 27), (618, 58),
    3, "d4deff", .6
)

cubic(
    (617, 59), (671, 91), (694, 157), (662, 199),
    4, "ffd79d", .84
)

for _ in range(1200):
    x = U(265, 637)
    y = U(75, 267)

    if ((x - 471) / 204) ** 2 + ((y - 170) / 101) ** 2 < 1:
        strand(
            x, y, U(-1.4, -.25), U(2, 6), U(.5, 1.5),
            choice(["fff7de", "ae7867", "fbc294"]),
            U(.04, .16)
        )

band_top = bezier(
    (364, 267), (418, 214), (540, 173), (605, 195), 44
)

band_bottom = bezier(
    (629, 276), (560, 259), (472, 294), (406, 338), 44
)

P(
    band_top + [(629, 276)] + band_bottom,
    rad(524, 229, 180, 126, "fff0cd ffdaa7 e5af8a b27964 6e433e")
)

stroke(band_top, 3, "a76d54", .68)
stroke(band_bottom, 5, "764334", .76)

for i in range(32):
    t = i / 31
    x = 378 + 227 * t
    y = 266 - 101 * t + 31 * t * t

    strand(
        x, y, 1.17, U(41, 65), U(.6, 1.6),
        choice(["fff1cf", "bb8064"]),
        U(.1, .25)
    )


# ============================================================
# Cat ears
# ============================================================

def draw_ear(tip, left, right, side):
    tx, ty = tip

    outer = [
        tip, tip,
        (left[0] + (tx - left[0]) * .39, left[1] + (ty - left[1]) * .39),
        left,
        right,
        (right[0] + (tx - right[0]) * .42, right[1] + (ty - right[1]) * .42)
    ]

    B(
        outer,
        rad(tx, ty, 177, 192, "ffdc8e f68a2d b8450c 69200e")
    )

    inner_tip = (tx + 12 * side, ty + 19)

    inner = [
        inner_tip, inner_tip,
        (left[0] + 13, left[1] - 34),
        (right[0] - 13, right[1] - 25)
    ]

    B(
        inner,
        rad(tx + 17 * side, ty + 55, 131, 143, "f99c7d d95a42 a03225 5b1b17")
    )

    for _ in range(360):
        t = U(.05, .88)

        base_x = left[0] + R() * (right[0] - left[0])
        base_y = left[1] + R() * (right[1] - left[1])

        x = tx * (1 - t) + base_x * t
        y = ty * (1 - t) + base_y * t

        strand(
            x, y, U(-.5, .32) if side > 0 else U(2.8, 3.7),
            U(4, 22), U(.6, 2),
            choice(["ffcba1", "ffad7b", "7d261d", "f57b53"]),
            U(.11, .42),
            U(-2, 2)
        )

    for target in [left, right]:
        x, y = target

        for i in range(85):
            t = U(.015, .93)

            xx = tx * (1 - t) + x * t
            yy = ty * (1 - t) + y * t

            b = atan2(y - ty, x - tx) + pi

            strand(
                xx, yy, b + U(-.35, .35),
                U(3, 14), U(.6, 1.9),
                choice(["ffda8a", "ffb75b", "f8751b"]),
                U(.35, .86)
            )

        stroke(
            [(tx, ty), (x, y)],
            1.9, "ffd68c", .58
        )


draw_ear((280, 295), (343, 466), (494, 357), 1)
draw_ear((730, 177), (568, 312), (746, 395), -1)


# ============================================================
# Detailed tilted tabby face
# ============================================================

FACE_X = 560
FACE_Y = 421
ANGLE = -.244
CA = cos(ANGLE)
SA = sin(ANGLE)


def face(u, v):
    return (
        FACE_X + u * CA - v * SA,
        FACE_Y + u * SA + v * CA
    )


def inverse_face(x, y):
    dx = x - FACE_X
    dy = y - FACE_Y
    return (dx * CA + dy * SA, -dx * SA + dy * CA)


def FP(p, c, a=1):
    P([face(u, v) for u, v in p], c, a)


def FB(p, c, a=1, n=3):
    B([face(u, v) for u, v in p], c, a, n)


def FQ(x, y, u, v, s, t, w, c, a=1):
    stroke(
        [face(i, j) for i, j in quad(x, y, u, v, s, t)],
        w, c, a
    )


def FC(p0, p1, p2, p3, w, c, a=1):
    stroke(
        [face(i, j) for i, j in bezier(p0, p1, p2, p3)],
        w, c, a
    )


def FT(p0, p1, p2, p3, w, c, a=1, end=.08):
    taper(
        [face(i, j) for i, j in bezier(p0, p1, p2, p3)],
        w, c, a, end
    )


def FE(u, v, w, h, c, a=1, angle=0):
    x, y = face(u, v)
    oval(x, y, w, h, ANGLE + angle, c, a)


def FS(u, v, w, h, c, a=1):
    x, y = face(u, v)
    soft(x, y, w, h, c, a)


head_shape = [
    (-242, 13), (-237, -29), (-209, -65),
    (-175, -92), (-132, -121), (-68, -142),
    (-8, -150), (55, -149), (119, -135),
    (171, -105), (207, -70), (231, -31),
    (241, 5), (237, 35), (249, 45),
    (232, 54), (237, 64), (216, 73),
    (200, 93), (165, 111), (125, 128),
    (80, 143), (36, 148), (-7, 151),
    (-52, 146), (-95, 137), (-143, 121),
    (-190, 101), (-224, 81), (-237, 69),
    (-229, 57), (-249, 49), (-236, 36)
]

FB(
    [(u + 3, v + 10) for u, v in head_shape],
    "4a190f", .88
)


def face_color(x, y):
    u, v = inverse_face(x, y)

    center = hypot(u / 250, (v + 12) / 174)
    light = .47 * exp(-((u - 66) / 132) ** 2 - ((v + 35) / 112) ** 2)
    light += .28 * exp(-((u + 115) / 133) ** 2 - ((v + 4) / 121) ** 2)

    edge = clamp((center - .51) / .62, 0, 1)
    lower = clamp((v - 61) / 109, 0, 1)

    r = 223 + 48 * light - 72 * edge - 58 * lower
    g = 104 + 77 * light - 47 * edge - 27 * lower
    b = 25 + 45 * light - 12 * edge + 3 * lower

    return (
        int(clamp(r)), int(clamp(g)), int(clamp(b))
    )


FB(head_shape, face_color)

FS(-97, -45, 146, 113, "ffad4c", .47)
FS(98, -42, 147, 124, "ffc55d", .5)
FS(0, 11, 73, 118, "ffb847", .56)

for s in [-1, 1]:
    FS(s * 173, 28, 93, 85, "ffad4c", .52)

    FT(
        (s * 231, 16),
        (s * 184, 7),
        (s * 154, 38),
        (s * 105, 55),
        19, "8b2a0c", .72
    )

    FT(
        (s * 227, 53),
        (s * 174, 48),
        (s * 146, 68),
        (s * 118, 80),
        15, "8c2c0b", .72
    )

    FT(
        (s * 210, 84),
        (s * 172, 73),
        (s * 151, 91),
        (s * 134, 97),
        10, "922e0d", .64
    )

    FT(
        (s * 185, -67),
        (s * 163, -45),
        (s * 149, -35),
        (s * 135, -17),
        21, "9e340c", .78
    )

    FT(
        (s * 104, -130),
        (s * 108, -94),
        (s * 78, -77),
        (s * 70, -55),
        21, "a4330b", .71
    )

    FT(
        (s * 60, -143),
        (s * 67, -100),
        (s * 43, -65),
        (s * 43, -31),
        25, "8e2b09", .86
    )

    FT(
        (s * 31, -142),
        (s * 27, -110),
        (s * 20, -81),
        (s * 12, -48),
        12, "b3420d", .72
    )

FT(
    (-3, -145), (-8, -102),
    (4, -72), (0, -31),
    20, "822108", .81
)

FT(
    (9, -136), (10, -90),
    (10, -55), (8, -21),
    4, "ffba59", .62
)


# Directional fur

fur_palette = [
    "ffd38a", "ffba64", "ef8325", "ffcb78",
    "a3370b", "81300c", "d5530d", "fff0b1"
]

for _ in range(26000):
    t = U(0, tau)
    r = sqrt(R())

    u = 234 * cos(t) * r
    v = 141 * sin(t) * r

    if v > 115 and abs(u) > 119:
        continue

    x, y = face(u, v)

    if v < -25:
        b = atan2(v - 27, u * .65) + ANGLE
    elif abs(u) < 48:
        b = 1.47 + ANGLE + u * .006
    else:
        b = atan2(v + 19, u) + ANGLE

    b += U(-.25, .25)

    if abs(u) > 143:
        length = U(6, 19)
    elif v < -43:
        length = U(5, 14)
    else:
        length = U(3, 10)

    strand(
        x, y, b, length,
        U(.55, 1.85), choice(fur_palette),
        U(.045, .25),
        U(-1.5, 1.5)
    )


# Silhouette tufts

for i in range(1900):
    t = U(0, tau)

    u = 231 * cos(t)
    v = 135 * sin(t)

    if v < -88:
        continue

    if v > 107:
        u *= .89
        v += 3

    x, y = face(u, v)
    b = atan2(v, u) + ANGLE + U(-.41, .41)

    strand(
        x, y, b,
        U(4, 24) * (1.15 if abs(u) > 180 else .76),
        U(.6, 2.2),
        choice(["ffc96e", "ffdf9b", "f58b32", "a6360d"]),
        U(.24, .79),
        U(-2, 2)
    )


# Cream cheek markings

for s in [-1, 1]:
    patch = [
        (s * 24, 50), (s * 55, 31),
        (s * 109, 30), (s * 168, 46),
        (s * 208, 72), (s * 174, 100),
        (s * 122, 121), (s * 57, 139),
        (s * 12, 136), (s * 1, 106)
    ]

    x, y = face(s * 74, 71)

    FB(
        patch,
        rad(x, y, 152, 99, "fff2ce ffd697 f3ac64 cc6e2d aa481d"),
        .9
    )

    FS(s * 81, 65, 97, 54, "fff4d1", .67)

    for _ in range(2400):
        t = U(0, tau)
        r = sqrt(R())

        u = s * (88 + cos(t) * r * 90)
        v = 82 + sin(t) * r * 46

        if abs(u) < 20 or v > 137:
            continue

        x, y = face(u, v)

        b = (
            U(.05, .67)
            if s > 0 else U(2.48, 3.11)
        ) + ANGLE

        strand(
            x, y, b,
            U(3, 12), U(.6, 1.7),
            choice(["fff5d5", "ffdfad", "f3ac6d", "b86838"]),
            U(.12, .44),
            U(-1.1, 1.1)
        )


# Chin and cheeks

x, y = face(1, 114)

FE(
    1, 114, 79, 35,
    rad(x, y - 12, 89, 50, "fff8e0 ffdcb6 e7ac83 a85e43")
)

for s in [-1, 1]:
    x, y = face(s * 41, 91)

    FE(
        s * 41, 91, 68, 43,
        rad(
            x - 3, y - 11,
            77, 63,
            "fff9e5 ffe6bf f7c394 d78c5d"
        ),
        1, s * .08
    )

    FS(s * 37, 83, 59, 31, "fff9dd", .62)

    for _ in range(950):
        t = U(0, tau)
        r = sqrt(R())

        u = s * (40 + 60 * cos(t) * r)
        v = 93 + 36 * sin(t) * r

        if abs(u) < 8:
            continue

        x, y = face(u, v)

        b = U(.18, 1.02) if s > 0 else U(2.12, 2.96)

        strand(
            x, y, b + ANGLE, U(2, 8),
            U(.55, 1.45),
            choice(["fff9e8", "ffe4c0", "c38962"]),
            U(.08, .35)
        )


# ============================================================
# Expressive eyes with clipped irises and curved eyelids
# ============================================================

def draw_eye(u0, v0, rx, ry, side):
    x0, y0 = face(u0, v0)

    FS(u0, v0 - 2, rx * 1.58, ry * 1.62, "6d210d", .62)
    FS(u0, v0 + 5, rx * 1.35, ry * 1.36, "ffcf79", .66)

    FE(
        u0, v0 - 1, rx + 5, ry + 5,
        "54190b", .96
    )

    FE(
        u0, v0, rx + 2.7, ry + 2.7,
        "26100c"
    )

    ix = x0 + 24.5
    iy = y0 + 20.5

    for y in range(
        max(0, int(y0 - ry - 8)),
        min(N, int(y0 + ry + 9))
    ):
        for x in range(
            max(0, int(x0 - rx - 8)),
            min(N, int(x0 + rx + 9))
        ):
            dx = x - x0
            dy = y - y0

            u = (dx * CA + dy * SA) / rx
            v = (-dx * SA + dy * CA) / ry

            d = u * u + v * v

            if d > 1:
                continue

            edge = sqrt(d)
            light = exp(-((u + .18) / .8) ** 2 - ((v + .19) / .88) ** 2)

            col = mix(
                (207, 146, 101),
                (255, 239, 205),
                min(1, .29 + .75 * light)
            )

            shadow = max(0, (-v - .41) / .59)
            shadow += max(0, (edge - .83) / .17) * .37
            shadow = min(.78, shadow * .67)

            col = mix(col, (112, 52, 26), shadow)

            ddx = x - ix
            ddy = y - iy

            ir = hypot(ddx / 24.9, ddy / 29.6)

            if ir < 1:
                ang = atan2(ddy, ddx)

                variation = (
                    .08 * sin(ang * 29)
                    + .04 * sin(ang * 47 + ir * 5)
                    + .04 * sin(ang * 73)
                )

                brightness = clamp(
                    .38 + .28 * ir + variation
                    + .12 * (ddy / 29.6),
                    0, 1
                )

                col = mix(
                    (42, 17, 7),
                    (185, 102, 36),
                    brightness
                )

                if ir > .87:
                    col = mix(
                        col, (29, 12, 7),
                        min(1, (ir - .87) / .13)
                    )

                pupil = hypot(
                    (ddx - 2) / 17.8,
                    (ddy - 1) / 23.6
                )

                if pupil < 1:
                    p = min(1, pupil * .35)

                    col = mix(
                        (7, 7, 10),
                        (41, 19, 12),
                        p
                    )

                    if ddy < -8:
                        col = mix(
                            col, (45, 48, 58),
                            min(.31, (-ddy - 8) / 60)
                        )

                if .78 < ir < .92 and ddy > 1:
                    col = mix(col, (246, 168, 66), .31)

            reflection = (
                ((x - x0 + 13) / 13) ** 2
                + ((y - y0 + 18) / 8.5) ** 2
            )

            if reflection < 1:
                col = mix(
                    col, (255, 252, 229),
                    .21 * (1 - reflection)
                )

            k = (y * N + x) * 3

            pixels[k] = col[0]
            pixels[k + 1] = col[1]
            pixels[k + 2] = col[2]

    upper = [
        face(
            u0 + rx * cos(t),
            v0 + ry * sin(t)
        )
        for t in (pi + pi * i / 54 for i in range(55))
    ]

    lower = [
        face(
            u0 + rx * cos(t),
            v0 + ry * sin(t)
        )
        for t in (pi * i / 54 for i in range(55))
    ]

    stroke(upper, 5.9, "2b1009", .96)
    stroke(lower, 2.8, "582615", .94)

    stroke(
        [(x, y - 3.3) for x, y in upper[6:46]],
        2.1, "752a0e", .81
    )

    stroke(
        [(x, y + 3.4) for x, y in lower[7:45]],
        2, "ffca82", .69
    )

    oval(x0 - 13, y0 - 18, 7.1, 5.1, -.67, "fff9dd", .83)
    oval(x0 - 18, y0 - 13, 2.4, 2.1, -.4, "fffbee", .9)

    E(ix - 1, iy - 10, 4.2, 4.4, "fffef3", .98)
    E(ix - 2.2, iy - 11, 1.9, 2, "ffffff")
    E(ix + 4.2, iy - 4.5, 1.5, 1.5, "fceec6", .94)

    arc(
        ix, iy, 20.6, 25.1,
        2.1, 2.67, 1,
        "ffbd55", .65, 12
    )

    for i in range(44):
        t = U(pi * 1.05, pi * 1.92)

        u = u0 + (rx + U(4, 12)) * cos(t)
        v = v0 + (ry + U(4, 12)) * sin(t)

        x, y = face(u, v)

        strand(
            x, y, t + ANGLE + U(-.25, .25),
            U(3, 8), U(.7, 1.5),
            choice(["ffc173", "d16a22", "89300e"]),
            U(.2, .48)
        )


draw_eye(-82, 7, 49, 39, -1)
draw_eye(89, 5, 43, 43, 1)


# Worried asymmetric eyebrows

for s in [-1, 1]:
    if s < 0:
        p0 = (-29, -77)
        p1 = (-28, -49)
        p2 = (-65, -42)
        p3 = (-111, -46)
    else:
        p0 = (36, -83)
        p1 = (44, -56)
        p2 = (68, -53)
        p3 = (107, -55)

    points = bezier(p0, p1, p2, p3, 35)

    taper(
        [face(u, v + 4) for u, v in points],
        15, "9c3c0c", .57, .12
    )

    taper(
        [face(u, v) for u, v in points],
        12.6, "4f1608", .97, .08
    )

    taper(
        [face(u, v - 2) for u, v in points],
        5.2, "2c1008", .85, .03
    )

    for i in range(50):
        t = U(.02, .96)
        j = int(t * (len(points) - 1))

        u, v = points[j]
        x, y = face(u, v + U(-4, 4))

        strand(
            x, y,
            (pi + .12 if s < 0 else .05) + ANGLE + U(-.25, .25),
            U(3, 9), U(.5, 1.3),
            choice(["3c1108", "82310d", "a44914"]),
            U(.28, .62)
        )


# Nose bridge

FS(1, 44, 36, 64, "ffcb77", .52)

for _ in range(450):
    u = U(-20, 20)
    v = U(9, 65)

    x, y = face(u, v)

    strand(
        x, y, 1.4 + ANGLE + u * .013,
        U(3, 7), U(.5, 1.4),
        choice(["ffe2a0", "e37824", "ffb450"]),
        U(.12, .34)
    )


# Pink triangular nose with nostrils and reflected highlight

FS(4, 72, 40, 24, "8d3a24", .5)

nose = [
    (-20, 61), (-18, 56), (-8, 54),
    (5, 55), (16, 54), (24, 58),
    (23, 65), (13, 70), (5, 79),
    (0, 80), (-8, 72), (-18, 69)
]

FB(
    [(u, v + 2.1) for u, v in nose],
    "7d3025", .85
)

nx, ny = face(2, 62)

FB(
    nose,
    rad(nx - 4, ny - 6, 30, 23, "ffc6a3 ff8a76 ef574d bb302b 7b2521")
)

FB(
    [
        (-17, 61), (-12, 60), (-6, 63),
        (-7, 67), (-13, 66), (-16, 65)
    ],
    "99312a", .86
)

FB(
    [
        (12, 61), (19, 59), (22, 62),
        (18, 66), (13, 66)
    ],
    "902a26", .9
)

FQ(-13, 58, -4, 55, 6, 58, 2.5, "ffd2b6", .88)
FE(-8, 58, 3.3, 1.6, "fff0d5", .79)
FQ(2, 69, 5, 73, 3, 77, 1.6, "ff9582", .78)


# Mouth and chin

FT(
    (3, 78), (4, 84), (5, 88), (4, 95),
    3.2, "62231c", .96, .66
)

FT(
    (4, 94), (-3, 95), (-12, 101), (-22, 111),
    3.6, "512019", .96, .12
)

FT(
    (4, 94), (13, 94), (24, 101), (30, 107),
    3.6, "512019", .96, .12
)

FQ(-17, 110, 4, 98, 25, 108, 2, "d79575", .65)
FS(1, 122, 39, 16, "fff4cf", .57)

for s in [-1, 1]:
    for u, v, r in [
        (31, 83, 1.7), (45, 78, 1.4),
        (52, 89, 1.5), (64, 83, 1.3),
        (36, 96, 1.1), (57, 99, 1.15)
    ]:
        FE(s * u, v, r, r * .78, "a75e3b", .55)


# Fine tapered whiskers

for s in [-1, 1]:
    whiskers = [
        ((42, 76), (101, 54), (198, 41), (281, 68)),
        ((45, 83), (119, 71), (213, 72), (268, 105)),
        ((49, 89), (111, 88), (199, 101), (249, 139)),
        ((42, 97), (109, 109), (170, 135), (206, 166)),
        ((35, 104), (80, 129), (113, 159), (136, 180))
    ]

    for i, w in enumerate(whiskers):
        p = [
            (s * u, v + (2 if s < 0 else 0))
            for u, v in w
        ]

        points = [face(u, v) for u, v in bezier(*p, 45)]

        taper(
            [(x, y + 1.15) for x, y in points],
            1.7, "612b19", .31, .05
        )

        taper(
            points,
            2.15 if i < 3 else 1.65,
            "fff2cc", .96, .12
        )


# ============================================================
# Tray and three decorated star cookies
# ============================================================

soft(270, 620, 218, 33, "200e0b", .78)

for y, w, h, c in [
    (610, 195, 27, "30150e"),
    (606, 200, 30, "75411e"),
    (601, 204, 32, "c28549"),
    (596, 206, 33, "5f3824"),
    (593, 205, 33, "ffe5b2"),
    (592, 202, 30, "b18362"),
    (592, 196, 27, "513025")
]:
    E(268, y, w, h, c)

E(
    268, 590, 193, 25,
    rad(255, 584, 199, 41, "b68055 785038 3e241b")
)

arc(268, 596, 201, 30, .08, pi - .08, 3, "ffce86", .92)
arc(268, 601, 201, 31, .15, pi - .15, 2, "632e16", .9)
arc(268, 594, 203, 31, 3.42, 5.84, 2.2, "fff2ce", .8)

for _ in range(95):
    x = U(81, 450)
    d = ((x - 268) / 191) ** 2

    if d < 1:
        y = 590 + U(-1, 1) * 22 * sqrt(1 - d)
        E(x, y, U(.5, 1.8), U(.5, 1.2), "ffe3a5", U(.21, .58))


def cookie(x, y, r, color, angle, kind):
    soft(x, y + 36, r * .89, 13, "24100b", .91)

    for j in range(12, -1, -1):
        shade = (
            "74300d" if j > 9 else
            "a6490e" if j > 5 else
            "cf6b18" if j > 1 else
            "e69532"
        )

        star(x, y + j, r, shade, .56, angle)

    star(
        x, y, r - 2,
        rad(x - 9, y - 17, r, r, "ffe39a f3ae48 cd6718 a53b0b"),
        .56, angle
    )

    for _ in range(230):
        t = U(0, tau)
        rr = U(.43, .79) * r

        xx = x + rr * sin(t)
        yy = y - rr * cos(t)

        local = (t - angle + pi / 5) % (tau / 5) - pi / 5
        boundary = r * (.88 - .38 * abs(local) / (pi / 5))

        if rr < boundary:
            E(
                xx, yy, U(.45, 1.5), U(.4, 1.3),
                choice(["f9cc78", "a74912", "ffde90"]),
                U(.35, .78)
            )

    star(x, y + 2, r * .85, "9a491a", .55, angle)

    if kind == 1:
        icing = rad(x - 12, y - 18, r, r, "f64f37 cc1d1b a30914 660b12")
    else:
        icing = rad(x - 12, y - 18, r, r, "fffce7 ffe9c7 f4c79b d99d72")

    star(x, y, r * .84, icing, .55, angle)

    points = smooth(star_points(x, y, r * .82, .55, angle), 1)

    stroke(
        points + points[:1],
        1.8, "fff4d1" if kind != 1 else "ff8970", .78
    )

    if kind == 0:
        holly(x, y - 1, .83, -1.46)

        for dx, dy in [(-14, 14), (15, 15), (-22, -15)]:
            E(x + dx, y + dy, 1.5, 1.3, "fffef2")

    elif kind == 1:
        for i in range(6):
            b = i * pi / 3 + angle

            def pt(l, k=0):
                return (
                    x + l * sin(b) + k * cos(b),
                    y - l * cos(b) + k * sin(b)
                )

            stroke([pt(0), pt(31)], 3.8, "fff4d9")

            for k in (-7, 7):
                stroke([pt(16), pt(23, k)], 3.1, "fff4d9")
                stroke([pt(23), pt(28, k * .63)], 2.4, "fff4d9")

            E(*pt(32), 2.6, 2.6, "fff8e1")

        E(x, y, 4.5, 4.5, "fff8dc")

    else:
        star(x, y, r * .52, "eca12a", .52, angle)

        for _ in range(150):
            t = U(0, tau)
            rr = sqrt(R()) * r * .34

            xx = x + rr * sin(t)
            yy = y - rr * cos(t)

            E(
                xx, yy, U(.55, 1.55), U(.55, 1.55),
                choice(["fff9cb", "ffda4d", "d57811", "ffefab"]),
                U(.6, 1)
            )

        sparkle(x - 8, y - 10, 5, "fffce5", .96)
        sparkle(x + 12, y + 6, 4, "fffce5", .96)


cookie(157, 568, 65, "fff0ca", -.12, 0)
cookie(270, 550, 73, "b91017", -.05, 1)
cookie(380, 569, 63, "fff0ca", .08, 2)


# ============================================================
# Rich polished wooden counter
# ============================================================

def counter_color(x, y):
    grain = (
        .061 * sin(y * .67 + .9 * sin(x * .013))
        + .041 * sin(y * 1.37 + 1.4 * sin(x * .007))
        + .037 * sin(y * .23 + x * .007)
        + .025 * sin(y * 2.11 + .7 * cos(x / 39))
    )

    amber = (
        .44 * exp(-((x - 818) / 172) ** 2)
        + .33 * exp(-((x - 132) / 155) ** 2)
        + .13 * exp(-((x - 485) / 221) ** 2)
    )

    edge = .21 * exp(-((y - 960) / 9) ** 2)
    level = .25 + amber + grain + edge

    if y > 972:
        level *= .48

    level = clamp(level, 0, 1)

    if level < .5:
        return mix((55, 19, 12), (151, 63, 23), level * 2)

    return mix((151, 63, 23), (255, 170, 65), (level - .5) * 2)


for y in range(886, N):
    span(y, 0, N, counter_color)

rect(0, 886, N, 3, "f6aa56", .62)
rect(0, 888, N, 2, "68250e", .58)

for _ in range(2200):
    x = U(-75, N)
    y = U(889, N)
    length = U(4, 109)

    if y > 970:
        length *= .67

    color = choice([
        "ffd78b", "ffb555", "ffddad",
        "69270f", "3c160d", "a84b1e"
    ])

    if R() < .72:
        span(int(y), x, x + length, color, U(.06, .28))
    else:
        Q(
            x, y,
            x + length * .48, y + U(-2.5, 2.5),
            x + length, y + U(-1.8, 1.8),
            U(.6, 1.5), color, U(.075, .25)
        )

for x, y, w in [(463, 931, 66), (682, 951, 52), (944, 935, 38)]:
    for i in range(5):
        arc(
            x, y, w + i * 6, 3 + i * 1.5,
            .1, tau - .1, 1.2,
            "6b240d", .33
        )

soft(810, 940, 175, 38, "ffb333", .43)
soft(89, 938, 108, 44, "ffd15b", .32)

rect(0, 964, N, 4, "f8a74b", .46)
rect(0, 969, N, 6, "4d1b0d", .84)
rect(0, 977, N, 3, "ab4c1d", .68)

for _ in range(320):
    x = U(0, N)
    y = U(978, N)
    span(
        int(y), x, x + U(5, 67),
        choice(["e08433", "28100b"]),
        U(.11, .28)
    )


# Folded gingham tablecloth

for y in range(921, N):
    width = int(319 - (y - 921) * .88 + 10 * sin((y - 921) / 26))

    for x in range(max(0, width)):
        top = 920 + x * .115 + 2.5 * sin(x / 29)

        if y < top:
            continue

        u = (x + y * .38 + 3 * sin(y / 12)) / 41
        v = (y - x * .115 + 2 * cos(x / 26)) / 30

        check = (floor(u) & 1) + (floor(v) & 1)

        base = [
            (155, 23, 23),
            (213, 101, 79),
            (245, 199, 154)
        ][check]

        shade = (
            .82 + .13 * sin(x / 23)
            + .05 * sin(y / 13)
            + .08 * exp(-((y - 960) / 9) ** 2)
        )

        if y > 969:
            shade *= .81

        k = (y * N + x) * 3

        pixels[k] = min(255, int(base[0] * shade))
        pixels[k + 1] = min(255, int(base[1] * shade))
        pixels[k + 2] = min(255, int(base[2] * shade))

Q(0, 920, 157, 933, 307, 955, 3, "ffcf9e", .77)

for i in range(32):
    x = i * 9

    stroke(
        [(x, 926 + x * .11), (x + 4, 927 + x * .11)],
        1, "ffe1b5", .74
    )


# Flour and crumbs

soft(304, 932, 161, 16, "fbe0c1", .23)

for _ in range(1250):
    x = random.gauss(295, 85)
    y = random.gauss(933 + (x - 295) * .024, 5.4)

    if 0 <= x < N:
        r = U(.4, 1.9)

        E(
            x, y, r, r * U(.4, .91),
            choice(["fff1db", "f2d7bd", "fff9e7"]),
            U(.3, .94)
        )

for _ in range(53):
    x = U(175, 493)
    y = U(903, 947)

    E(x, y, U(.6, 2.3), U(.5, 1.3), "ffc571", .73)


# ============================================================
# Tiny mouse looking up at the cookies
# ============================================================

soft(120, 917, 111, 18, "2b100b", .88)

tail = bezier(
    (104, 896), (72, 929), (12, 918), (34, 855), 35
) + bezier(
    (34, 855), (54, 815), (19, 800), (3, 825), 29
)[1:]

taper(tail, 8, "68241c", .9, .4)
taper([(x, y - 2) for x, y in tail], 6, "e67d62", .96, .44)
taper([(x, y - 3) for x, y in tail], 2, "ffc0a0", .8, .29)

for x in [121, 157]:
    ball(x, 915, 26, 7, "ffd2a5 f68d72 c04d40 7d2a24")

    for i in range(3):
        Q(
            x + 9 + i * 5, 912,
            x + 16 + i * 4, 911,
            x + 18 + i * 4, 917,
            1, "833226", .65
        )

body = [
    (77, 908), (68, 875), (81, 829),
    (99, 786), (133, 759), (157, 765),
    (176, 808), (179, 857),
    (169, 895), (145, 916), (105, 921)
]

B(
    body,
    rad(141, 813, 83, 118, "edbd7d c1844d 87502e 522919 301713")
)

oval(
    151, 845, 28, 62, .13,
    rad(161, 824, 49, 89, "ffe2b4 f2bf8c c17e51 71402a")
)

for _ in range(3300):
    t = U(0, tau)
    r = sqrt(R())

    x = 124 + 48 * cos(t) * r
    y = 850 + 64 * sin(t) * r

    angle = atan2(y - 810, (x - 118) * .5)

    strand(
        x, y, angle + U(-.35, .35), U(3, 11), U(.6, 1.55),
        choice(["edbc81", "a36438", "5f301b", "ffe1aa"]),
        U(.09, .38)
    )

for i in range(180):
    t = U(.1, pi * 1.1)
    x = 125 + 48 * cos(t)
    y = 850 + 63 * sin(t)

    strand(
        x, y, t + U(-.21, .21),
        U(2, 8), U(.6, 1.4),
        choice(["eca86a", "f8cc93", "784021"]),
        U(.38, .8)
    )

ball(76, 718, 34, 33, "ffe0a5 d18c5d 87442c 442117")
ball(76, 719, 26, 25, "f7a581 b95d4b 642521")

mouse_head = [
    (53, 765), (59, 728), (89, 701),
    (125, 686), (154, 680), (170, 682),
    (177, 694), (175, 718), (165, 744),
    (147, 765), (112, 781), (72, 780)
]

B(
    mouse_head,
    rad(155, 701, 112, 92, "ffe2ac dca268 a36439 653720 391c16")
)

B(
    [
        (137, 708), (169, 686), (181, 699),
        (173, 729), (158, 750), (137, 752),
        (124, 730)
    ],
    rad(165, 708, 52, 51, "fff1ce fbd29b de975f aa6038")
)

for _ in range(2000):
    t = U(0, tau)
    r = sqrt(R())

    x = 114 + 52 * cos(t) * r
    y = 734 + 38 * sin(t) * r

    angle = atan2(y - 702, x - 157)

    strand(
        x, y, angle + U(-.28, .28),
        U(3, 9), U(.5, 1.5),
        choice(["ffe0a4", "b97543", "6b351c", "f0b778"]),
        U(.1, .34)
    )

ball(58, 744, 42, 38, "ffdfa7 efa46a b46c40 67321e")

oval(
    56, 746, 35, 31, -.3,
    rad(50, 735, 46, 44, "ffb394 ff8d6d d95844 823127")
)

arc(58, 744, 40, 37, 3.2, 5.85, 2, "ffe2a8", .95)
arc(57, 745, 30, 26, 2.77, 5.58, 2, "b24e37", .73)

for _ in range(140):
    t = U(0, tau)
    x = 58 + 39 * cos(t)
    y = 744 + 35 * sin(t)

    strand(
        x, y, t + U(-.25, .25),
        U(2, 6), U(.5, 1.2),
        "ffe0a9", U(.3, .75)
    )

oval(135, 704, 11.5, 10.5, -.37, "2e130b")
oval(136, 704, 9.5, 9.4, -.37, "100b0b")
E(139, 700, 3, 3, "fffef1")
E(131, 709, 1.4, 1, "ce9a61")

Q(124, 703, 130, 693, 140, 693, 1.5, "5e301e")

ball(168, 686, 6.5, 5.3, "ffccb2 ff8874 c64437 7e221f")
E(166, 684, 2, 1.4, WHITE, .85)

B(
    [
        (158, 710), (173, 701),
        (175, 731), (168, 736),
        (161, 727)
    ],
    "43110d"
)

B(
    [(163, 729), (172, 722), (173, 733), (168, 734)],
    "ec7565"
)

P(
    [(163, 709), (170, 706), (169, 714), (166, 716)],
    "fff5d9"
)

for i in range(4):
    points = bezier(
        (157, 693 + i * 4),
        (171, 671 + i * 8),
        (191, 665 + i * 12),
        (206, 669 + i * 14),
        20
    )

    taper(points, 1.3, "ffe0ac", .88, .1)


# Reaching arms

for x, y, x0, y0 in [
    (199, 717, 137, 795),
    (217, 749, 148, 814)
]:
    points = bezier(
        (x0, y0),
        (x0 + 22, y0 - 20),
        (x - 17, y + 22),
        (x, y),
        24
    )

    taper(points, 19, "5c2c19", .95, .34)
    taper(
        [(u + 1, v - 2) for u, v in points],
        14, "bd7946", .96, .31
    )

    taper(
        [(u + 2, v - 4) for u, v in points],
        4, "ffce8b", .86, .19
    )

    ball(x, y, 6, 7, "ffcca3 f18c6b b84b38")

    for j, (dx, dy) in enumerate([
        (-1, -15), (7, -16), (14, -10), (16, -3)
    ]):
        taper(
            quad(
                x, y, x + dx * .6, y + dy * .7,
                x + dx, y + dy, 11
            ),
            4.4, "f78e70", 1, .47
        )

        E(x + dx, y + dy, 1.9, 2.1, "ffb18b")


# Mouse scarf

Q(88, 797, 128, 788, 165, 765, 26, "590a10")
Q(88, 793, 128, 784, 164, 762, 21, "b51317")
Q(91, 788, 131, 780, 160, 759, 3, "f44d35", .88)

B(
    [
        (107, 784), (127, 794), (105, 831),
        (78, 867), (50, 855)
    ],
    vert(785, 82, RED)
)

for i in range(8):
    x = 52 + i * 4

    stroke(
        [(x + 8, 849), (x, 861 + i * 1.2)],
        3, "b31016"
    )

for _ in range(310):
    t = R()

    x = 91 + t * 68
    y = 795 - t * 28 + U(-8, 8)

    strand(
        x, y, U(-.8, -.2), U(2, 6), U(.7, 1.4),
        choice(["ff6140", "6c0711"]), U(.2, .5)
    )


# ============================================================
# Reflective brass counter bell
# ============================================================

BX = 842

soft(BX, 915, 185, 23, "180b09", .96)
soft(BX - 9, 923, 165, 12, "35140a", .82)

E(BX, 908, 153, 13, "1d0c0a")
E(BX, 901, 151, 14, "54200d")


def base_color(x, y):
    dx = (x - BX) / 155

    light = (
        .33 * exp(-((dx + .47) / .25) ** 2)
        + .47 * exp(-((dx + .1) / .09) ** 2)
        + .24 * exp(-((dx - .64) / .16) ** 2)
    )

    reflection = (
        .05 * sin(y * 1.6 + sin(x * .036))
        + .025 * sin(y * 3 + x * .018)
    )

    k = clamp(
        .18 + light + reflection
        + .17 * exp(-((y - 883) / 7) ** 2),
        0, 1
    )

    return mix((27, 10, 10), (183, 73, 24), k)


for y in range(852, 909):
    t = (y - 852) / 56
    r = 117 + 36 * sin(t * pi * .49)

    span(y, BX - r, BX + r, base_color)

arc(BX, 899, 152, 12, 0, pi, 4, "210c0a")
arc(BX, 894, 148, 10, 0, pi, 2, "b84e18", .75)
arc(BX, 883, 140, 9, 0, pi, 2, "ff9c42", .47)
arc(BX, 862, 128, 8, pi, tau, 2, "d76c25", .66)

for _ in range(260):
    y = U(858, 902)
    r = 117 + 36 * sin((y - 852) / 56 * pi * .49)
    x = U(BX - r + 2, BX + r - 2)

    span(
        int(y), x, min(BX + r - 1, x + U(2, 21)),
        choice(["ffb052", "421208", "eba044"]),
        U(.06, .24)
    )

E(BX, 854, 121, 12, "100a0a")
E(BX, 850, 118, 10, "26130d")


def bell_metal(x, y):
    v = clamp((832 - y) / 84, 0, 1)
    rr = max(.001, sqrt(max(0, 1 - v * v)) ** .65)
    u = (x - BX) / (106 * rr)

    u = clamp(u, -1, 1)

    center = .31 + .20 * (1 - abs(u))
    center += .13 * (1 - v)

    broad = (
        .27 * exp(-((u + .34 + .09 * v) / .25) ** 2)
        + .18 * exp(-((u - .62) / .22) ** 2)
    )

    bright = (
        .42 * exp(-((u + .29 - .10 * v) / .115) ** 2)
        + .38 * exp(-((u - .58 - .08 * v) / .073) ** 2)
        + .29 * exp(-((u + .87) / .045) ** 2)
        + .17 * exp(-((u - .93) / .04) ** 2)
    )

    dark = (
        .39 * exp(-((u + .65 + .07 * v) / .13) ** 2)
        + .33 * exp(-((u - .21 + .06 * v) / .17) ** 2)
        + .25 * exp(-((u - .83) / .08) ** 2)
    )

    horizon = .10 * sin(9 * v + .65 * cos(u * 5))
    edge = .12 * exp(-((abs(u) - .98) / .035) ** 2)

    k = clamp(center + broad + bright - dark + horizon + edge, 0, 1)

    if k < .24:
        col = mix((49, 20, 10), (117, 51, 12), k / .24)
    elif k < .51:
        col = mix((117, 51, 12), (208, 105, 10), (k - .24) / .27)
    elif k < .78:
        col = mix((208, 105, 10), (255, 181, 35), (k - .51) / .27)
    else:
        col = mix((255, 181, 35), (255, 247, 161), (k - .78) / .22)

    return col


for y in range(748, 842):
    rr = 106 * sqrt(max(0, 1 - ((y - 832) / 84) ** 2)) ** .65

    span(y, BX - rr, BX + rr, bell_metal)

for j in range(4):
    p = []

    for y in range(758, 837):
        rr = 106 * sqrt(max(0, 1 - ((y - 832) / 84) ** 2)) ** .65
        x = BX - rr + 2 + j

        p.append((x, y))

    stroke(
        p, 1.2,
        ["fff5aa", "ffc353", "f19215", "99521d"][j],
        .84
    )

for j in range(3):
    p = []

    for y in range(760, 837):
        rr = 106 * sqrt(max(0, 1 - ((y - 832) / 84) ** 2)) ** .65
        p.append((BX + rr - 2 - j, y))

    stroke(
        p, 1.3,
        ["ffda76", "f1a52b", "b65908"][j],
        .88
    )

cubic(
    (738, 824), (746, 757), (790, 744), (840, 749),
    3.1, "ffdc84", .83
)

cubic(
    (849, 749), (909, 748), (940, 775), (947, 826),
    2.7, "ffde83", .92
)

cubic(
    (766, 789), (778, 763), (792, 765), (806, 767),
    6, "ffc958", .59
)

B(
    [
        (750, 790), (757, 775), (773, 765),
        (784, 768), (773, 782), (764, 798)
    ],
    "b2c9f5", .81
)

B(
    [
        (757, 782), (766, 772), (777, 770),
        (771, 777), (762, 790)
    ],
    "f4f6ff", .91
)

B(
    [
        (802, 785), (811, 781), (833, 786),
        (827, 806), (798, 801)
    ],
    "fff5a2", .94
)

P(
    [(806, 785), (825, 789), (822, 798), (801, 795)],
    "fffed1", .92
)

stroke([(813, 785), (809, 802)], 1.4, "eea333", .62)
stroke([(800, 793), (829, 797)], 1.4, "f1a645", .65)

B(
    [
        (896, 785), (905, 793), (915, 815),
        (911, 823), (900, 811)
    ],
    "ffe076", .71
)

cubic(
    (909, 779), (923, 790), (928, 810), (929, 822),
    3.1, "fff0a0", .8
)

soft(811, 794, 41, 26, "fff08c", .39)
soft(901, 810, 19, 27, "ffcf50", .35)

for _ in range(135):
    x = U(758, 925)
    y = U(787, 834)

    rr = 106 * sqrt(
        max(0, 1 - ((y - 832) / 84) ** 2)
    ) ** .65

    if abs(x - BX) < rr - 3:
        dot(
            x, y, choice(["fff1a6", "ffe66f", "823409"]),
            U(.1, .33)
        )

arc(BX, 829, 106, 7, 0, pi, 3, "ffd569", .85)
arc(BX, 830, 106, 7, pi, tau, 2, "75410a", .83)

rim_gradient = horiz(
    724, 236,
    "8a3705 f8b322 fff5b2 d8760c 7e3305 "
    "ffbd31 fff3a4 e99713 7c3507 ffca3d d9740c"
)

for y in range(832, 846):
    r = 111 + 6 * sin((y - 832) / 14 * pi)
    span(y, BX - r, BX + r, rim_gradient)

stroke([(730, 833), (954, 833)], 2, "fff1ac", .9)
stroke([(727, 843), (957, 843)], 2, "6b2b03", .83)
stroke([(744, 839), (788, 839)], 2, "fff7ca", .84)
stroke([(801, 839), (833, 839)], 3, "fff9b1", .9)

sparkle(813, 793, 8, "fffed6", .93)
sparkle(930, 815, 4, "fff7ac", .8)


# Bell button

E(BX, 751, 27, 6, "542408")
E(BX, 748, 24, 6, "c66b12")

rect(
    BX - 11, 721, 22, 26,
    horiz(
        BX - 11, 22,
        "6f2804 ffc541 fff4a2 b86408 602004"
    )
)

ball(BX, 744, 19, 5, GOLD)
E(BX, 727, 30, 6, "5a2106")
ball(BX, 721, 32, 10, GOLD)

arc(BX, 721, 30, 8, pi, tau, 2, "fff1a1", .88)
E(BX - 9, 718, 9, 2, "fffccc", .94)


# ============================================================
# Fluffy white paw gently silencing the bell
# ============================================================

soft(837, 707, 91, 27, "63230b", .62)

paw_shape = [
    (753, 656), (756, 633), (779, 612),
    (812, 606), (847, 610), (885, 615),
    (904, 632), (912, 659), (911, 684),
    (897, 703), (875, 713),
    (853, 715), (832, 716), (809, 714),
    (785, 710), (766, 699), (753, 679)
]

B(
    paw_shape,
    rad(824, 631, 105, 104, "fff8e2 ffe0b8 f3bd91 cf855e 824329")
)

for _ in range(2200):
    t = U(0, tau)
    r = sqrt(R())

    x = 831 + 72 * r * cos(t)
    y = 660 + 43 * r * sin(t)

    b = 1.3 + (x - 831) * .005 + U(-.34, .34)

    strand(
        x, y, b, U(4, 12), U(.5, 1.8),
        choice(["fff8e3", "ffdfb8", "c98059", "eaa476"]),
        U(.11, .32)
    )

for x, y, w, h, b in [
    (780, 680, 26, 35, -.31),
    (816, 680, 27, 39, -.18),
    (853, 678, 27, 39, -.08),
    (888, 672, 24, 35, .08)
]:
    oval(
        x, y, w, h, b,
        rad(x - 7, y - 11, w * 1.6, h * 1.56, CREAM)
    )

    for _ in range(650):
        t = U(0, tau)
        r = sqrt(R())

        xx = x + (w - 2) * r * cos(t)
        yy = y + (h - 2) * r * sin(t)

        angle = 1.38 + b + U(-.28, .28)

        strand(
            xx, yy, angle, U(3, 9), U(.6, 1.6),
            choice(["fff4db", "ffe4bf", "ca8a61", "edb78a"]),
            U(.1, .31)
        )

for x, y, d in [(797, 662, 7), (834, 661, 6), (871, 658, 5)]:
    taper(
        bezier(
            (x - 3, y), (x + d, y + 13),
            (x + d, y + 34), (x, y + 48),
            24
        ),
        3.8, "9e5d44", .75, .35
    )

    taper(
        bezier(
            (x - 5, y + 1), (x + d - 3, y + 14),
            (x + d - 3, y + 32), (x - 2, y + 45),
            24
        ),
        2.6, "fff0ce", .78, .2
    )

for _ in range(330):
    t = U(pi * .99, pi * 2.02)

    x = 831 + 76 * cos(t)
    y = 657 + 45 * sin(t)

    strand(
        x, y, t + U(-.37, .37),
        U(2, 11), U(.6, 1.7),
        choice(["fff7d8", "ffdfaf", "f5b47f"]),
        U(.38, .82)
    )

soft(833, 711, 45, 14, "ffbd52", .28)
Q(821, 716, 840, 720, 861, 715, 2, "773915", .62)


# ============================================================
# Subtle finishing illumination
# ============================================================

glow(42, 564, 122, "ff9b1c", .095)
glow(808, 805, 105, "ffbc3d", .075)
glow(567, 449, 205, "ffb354", .035)

for y in range(N):
    yy = (y - 475) / 730
    off = y * N * 3

    for x in range(N):
        xx = (x - 512) / 759

        d = xx * xx + yy * yy

        if d > .53:
            shade = 1 - min(.235, (d - .53) * .35)
            k = off + x * 3

            pixels[k] = int(pixels[k] * shade)
            pixels[k + 1] = int(pixels[k + 1] * shade)
            pixels[k + 2] = int(pixels[k + 2] * shade)


# ============================================================
# PNG encoder
# Adaptive palette, PNG row filters, zlib level 9
# ============================================================

def png_chunk(tag, data):
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    )


def png_build(raw, color_type, depth, palette=None):
    header = struct.pack(
        ">IIBBBBB",
        N, N, depth, color_type, 0, 0, 0
    )

    parts = [
        b"\x89PNG\r\n\x1a\n",
        png_chunk(b"IHDR", header)
    ]

    if palette is not None:
        parts.append(png_chunk(b"PLTE", palette))

    parts.append(png_chunk(b"IDAT", zlib.compress(raw, 9)))
    parts.append(png_chunk(b"IEND", b""))

    return b"".join(parts)


def filtered_rgb(data, bits):
    mask = (255 << (8 - bits)) & 255
    half = 1 << max(0, 7 - bits)

    lut = [
        min(255, (v & mask) + half)
        for v in range(256)
    ]

    quant = bytearray(data).translate(bytes(lut))

    row_size = N * 3
    raw = bytearray()

    previous = bytearray(row_size)
    costs = [min(i, 256 - i) for i in range(256)]

    for y in range(N):
        start = y * row_size
        row = quant[start:start + row_size]

        sub = bytearray(row_size)
        up = bytearray(row_size)

        sub[:3] = row[:3]

        for i in range(3, row_size):
            sub[i] = (row[i] - row[i - 3]) & 255

        for i in range(row_size):
            up[i] = (row[i] - previous[i]) & 255

        score_sub = sum(costs[v] for v in sub)
        score_up = sum(costs[v] for v in up)

        if score_sub <= score_up:
            raw.append(1)
            raw.extend(sub)
        else:
            raw.append(2)
            raw.extend(up)

        previous = row

    return raw


def histogram_555(data):
    hist = [0] * 32768
    rs = [0] * 32768
    gs = [0] * 32768
    bs = [0] * 32768

    for k in range(0, len(data), 3):
        r = data[k]
        g = data[k + 1]
        b = data[k + 2]

        key = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)

        hist[key] += 1
        rs[key] += r
        gs[key] += g
        bs[key] += b

    colors = []

    for key, count in enumerate(hist):
        if count:
            colors.append((
                rs[key] // count,
                gs[key] // count,
                bs[key] // count,
                count,
                key
            ))

    return colors


def color_box(colors):
    count = sum(c[3] for c in colors)

    if not count:
        return (0, 0, colors)

    mins = [
        min(c[i] for c in colors)
        for i in range(3)
    ]

    maxs = [
        max(c[i] for c in colors)
        for i in range(3)
    ]

    means = [
        sum(c[i] * c[3] for c in colors) / count
        for i in range(3)
    ]

    variances = [
        sum(
            (c[i] - means[i]) ** 2 * c[3]
            for c in colors
        ) / count
        for i in range(3)
    ]

    weights = (1.03, 1.18, .91)

    axes = [
        (
            sqrt(variances[i]) * .78
            + (maxs[i] - mins[i]) * .22
        ) * weights[i]
        for i in range(3)
    ]

    axis = max(range(3), key=lambda i: axes[i])

    score = (
        sum(variances[i] * weights[i] for i in range(3))
        * (count ** .67)
    )

    if len(colors) <= 1:
        score = 0

    return score, axis, colors


def make_palette(colors, target):
    boxes = [color_box(colors)]

    while len(boxes) < target:
        index = max(range(len(boxes)), key=lambda i: boxes[i][0])
        score, axis, bucket = boxes.pop(index)

        if score <= 0 or len(bucket) < 2:
            boxes.append((score, axis, bucket))
            break

        bucket.sort(key=lambda c: c[axis])

        total = sum(c[3] for c in bucket)
        half = total / 2
        acc = 0
        split = 1

        for i, c in enumerate(bucket[:-1]):
            acc += c[3]

            if acc >= half:
                split = i + 1
                break
        else:
            split = len(bucket) - 1

        split = max(1, min(len(bucket) - 1, split))

        boxes.append(color_box(bucket[:split]))
        boxes.append(color_box(bucket[split:]))

    palette = []

    for _, _, bucket in boxes:
        count = sum(c[3] for c in bucket)

        if count == 0:
            continue

        palette.append(tuple(
            round(sum(c[i] * c[3] for c in bucket) / count)
            for i in range(3)
        ))

    palette.sort(
        key=lambda c: (
            int((c[0] * .299 + c[1] * .587 + c[2] * .114) / 12),
            c[0] - c[2],
            c[1]
        )
    )

    return palette


def palette_lookup(colors, palette):
    lut = bytearray(32768)
    plist = list(enumerate(palette))

    for r, g, b, count, key in colors:
        best = 0
        best_dist = 10 ** 10

        for j, (pr, pg, pb) in plist:
            dr = r - pr
            dg = g - pg
            db = b - pb

            dist = 3 * dr * dr + 4 * dg * dg + 2 * db * db

            if dist < best_dist:
                best_dist = dist
                best = j

        lut[key] = best

    return lut


def map_palette(data, lut):
    indexed = bytearray(N * N)
    j = 0

    for i in range(0, len(data), 3):
        key = (
            ((data[i] >> 3) << 10)
            | ((data[i + 1] >> 3) << 5)
            | (data[i + 2] >> 3)
        )

        indexed[j] = lut[key]
        j += 1

    return indexed


def pack_indexed(indexed, depth):
    raw = bytearray()

    if depth == 8:
        for y in range(N):
            start = y * N
            raw.append(0)
            raw.extend(indexed[start:start + N])

    elif depth == 4:
        for y in range(N):
            start = y * N
            raw.append(0)

            for x in range(0, N, 2):
                raw.append(
                    (indexed[start + x] << 4)
                    | indexed[start + x + 1]
                )

    elif depth == 2:
        for y in range(N):
            start = y * N
            raw.append(0)

            for x in range(0, N, 4):
                raw.append(
                    (indexed[start + x] << 6)
                    | (indexed[start + x + 1] << 4)
                    | (indexed[start + x + 2] << 2)
                    | indexed[start + x + 3]
                )

    else:
        raise ValueError("Unsupported indexed PNG bit depth")

    return raw


def indexed_filtered(indexed):
    raw = bytearray()
    previous = bytearray(N)

    costs = [min(i, 256 - i) for i in range(256)]

    for y in range(N):
        start = y * N
        row = indexed[start:start + N]

        sub = bytearray(N)
        up = bytearray(N)

        sub[0] = row[0]
        up[0] = (row[0] - previous[0]) & 255

        for i in range(1, N):
            sub[i] = (row[i] - row[i - 1]) & 255
            up[i] = (row[i] - previous[i]) & 255

        sub_score = sum(costs[v] for v in sub)
        up_score = sum(costs[v] for v in up)

        if sub_score <= up_score:
            raw.append(1)
            raw.extend(sub)
        else:
            raw.append(2)
            raw.extend(up)

        previous = row

    return raw


def encode_png(data):
    for bits in (6, 5):
        candidate = png_build(
            filtered_rgb(data, bits),
            2,
            8
        )

        if len(candidate) <= LIMIT:
            return candidate

    colors = histogram_555(data)

    for target in (256, 224, 192, 160, 128, 96, 64, 32, 16):
        palette = make_palette(colors, target)

        lut = palette_lookup(colors, palette)
        indexed = map_palette(data, lut)

        palette_data = bytes(
            value
            for color in palette
            for value in color
        )

        depth = 4 if len(palette) <= 16 else 8

        candidate = png_build(
            pack_indexed(indexed, depth),
            3,
            depth,
            palette_data
        )

        if len(candidate) <= LIMIT:
            return candidate

        if depth == 8:
            candidate = png_build(
                indexed_filtered(indexed),
                3,
                8,
                palette_data
            )

            if len(candidate) <= LIMIT:
                return candidate

    raise RuntimeError("Unable to satisfy PNG size limit")


# ============================================================
# Export and verify
# ============================================================

png_data = encode_png(pixels)

if len(png_data) > LIMIT:
    raise RuntimeError("PNG exceeds 1 MiB")

if png_data[:8] != b"\x89PNG\r\n\x1a\n":
    raise RuntimeError("Invalid PNG signature")

width, height = struct.unpack(">II", png_data[16:24])

if width != 1024 or height != 1024:
    raise RuntimeError("Invalid output dimensions")

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
OUTPUT.write_bytes(png_data)