#!/usr/bin/env python3
"""Режет «лист» Gemini (вся армия на одной картинке, сетка cols×rows) на отдельные картинки фигур.

Запуск: python3 tools/split_sheet.py <лист.png> <cols> <rows> <папка> <ключ1> <ключ2> … [--only k1,k2]
Ключи — по строкам слева направо (как читается текст); «-» пропускает клетку.
Пример: python3 tools/split_sheet.py sheet.png 3 2 incoming nt_agave nt_aloe nt_opuntia nt_echeveria nt_lithops nt_crassula
Потом: python3 tools/import_figures.py incoming --preview prev.png
Подписи под фигурами не мешают: import_figures оставляет только крупнейшее пятно в клетке.
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage


def bg_mask(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    border = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    br, bg_, bb = np.median(border, axis=0)
    if br > bg_ and bb > bg_:
        return (np.minimum(r, b) - g) > (min(br, bb) - bg_) * 0.5
    return (g - np.maximum(r, b)) > (bg_ - max(br, bb)) * 0.5


def erase_grid_lines(im):
    """Gemini sometimes draws thin panel borders: full-length rows/columns that are not background get painted over."""
    a = np.asarray(im).astype(np.float32).copy()
    fg = ~bg_mask(a)
    border = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    for axis in (0, 1):
        frac = fg.mean(axis=axis)
        n = len(frac)
        # a line is thin: much more foreground than the pixels 5 px to either side
        thin = [i for i in range(5, n - 5) if frac[i] > 0.6 and frac[i - 5] < frac[i] - 0.3 and frac[i + 5] < frac[i] - 0.3]
        for i in thin:
            sl = slice(max(0, i - 2), i + 3)
            if axis == 0:
                a[:, sl] = bg
            else:
                a[sl, :] = bg
    return Image.fromarray(a.astype(np.uint8))


def cells(im, cols, rows):
    """Equal grid, then each cell is nudged to the background gutters so a figure that leans over a line stays whole."""
    a = np.asarray(im.convert('RGB')).astype(np.float32)
    fg = ~bg_mask(a)
    H, W = fg.shape
    colfg, rowfg = fg.sum(axis=0), fg.sum(axis=1)

    def cuts(n, prof, size):
        out = [0]
        for i in range(1, n):
            c = size * i // n
            w = size // (n * 4)
            lo, hi = max(1, c - w), min(size - 1, c + w)
            out.append(lo + int(np.argmin(ndimage.uniform_filter1d(prof[lo:hi].astype(float), 9))))
        return out + [size]
    xs, ys = cuts(cols, colfg, W), cuts(rows, rowfg, H)
    for j in range(rows):
        for i in range(cols):
            yield im.crop((xs[i], ys[j], xs[i + 1], ys[j + 1]))


def main():
    args = sys.argv[1:]
    src, cols, rows, out, keys = args[0], int(args[1]), int(args[2]), args[3], args[4:]
    os.makedirs(out, exist_ok=True)
    im = erase_grid_lines(Image.open(src).convert('RGB'))
    for key, cell in zip(keys, cells(im, cols, rows)):
        if key == '-':
            continue
        # a little background margin around the cell so the border-colour detection in import_figures works
        a = np.asarray(cell)
        pad = Image.new('RGB', (cell.width + 24, cell.height + 24), tuple(int(v) for v in np.median(a[:4].reshape(-1, 3), axis=0)))
        pad.paste(cell, (12, 12))
        pad.save(os.path.join(out, key + '.png'))
        print(key, cell.size)


if __name__ == '__main__':
    main()
