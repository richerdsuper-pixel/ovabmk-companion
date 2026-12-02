#!/usr/bin/env python3
"""Встраивает в игру картинки фигур, нарисованные нейросетью (Gemini и т. п.) на ровном зелёном или розовом фоне.

Запуск: python3 tools/import_figures.py <папка с картинками> [--preview <файл.png>] [--gold ключ=x0,y0,x1,y1 …]
(--gold: если тонкая золотая диадема на розовом фоне пропала — перекрасить её в золото в этой рамке исходной картинки)

Имя файла = ключ картинки в игре: an_lion.png, ol_rose.jpg, hu_stone_chief.webp …
(список ключей — на странице docs/chess/store/gemini-figures.html).
Что делает:
  * определяет цвет фона по краям кадра (зелёный хромакей или маджента) и вырезает его с мягким краем;
  * убирает цветной ореол фона по контуру;
  * оставляет только саму фигуру (крупнейшее пятно) — значок Gemini в углу и мусор пропадают;
  * обрезает, ставит на «пол» кадра так же, как остальные фигуры, сохраняет docs/chess/units/<имя>.webp;
  * заменяет картинку в docs/chess/zoo-chess.html (кадры шага у заменённой фигуры удаляются).
"""
import base64
import io
import json
import os
import re
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
UNITS = os.path.join(HERE, '..', 'docs', 'chess', 'units')
GAME = os.path.join(HERE, '..', 'docs', 'chess', 'zoo-chess.html')
SIZE = 280
PAT = re.compile(r"Object\.entries\((\{\"[a-z_]+\": [\[\"].*?\})\)\.forEach\(\(\[k, (?:uri|fr)\]\) => \{ ART\[[^\n]*?\}\);", re.S)


def matte(im):
    a = np.asarray(im.convert('RGB')).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    border = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)])
    br, bg_, bb = np.median(border, axis=0)
    magenta = br > bg_ and bb > bg_
    # how strongly each pixel looks like the background colour
    d = (np.minimum(r, b) - g) if magenta else (g - np.maximum(r, b))
    dbg = (min(br, bb) - bg_) if magenta else (bg_ - max(br, bb))
    lo, hi = dbg * 0.18, dbg * 0.62
    alpha = np.clip((hi - d) / (hi - lo), 0, 1)
    # remove the background colour bleeding into the edges
    if magenta:
        ex = np.clip(np.minimum(r, b) - g, 0, None) * 0.85
        r, b = r - ex, b - ex
    else:
        cap = np.maximum(r, b)
        g = np.where(g > cap, cap + (g - cap) * 0.15, g)
        # edges and see-through bits (fur tips, filigree crowns) still carry green: pull it to the r/b average there
        edge = ndimage.binary_dilation((alpha > 0.02) & (alpha < 0.98), iterations=2)
        g = np.where(edge, np.minimum(g, (r + b) / 2 + 12), g)
    # keep the subject only: the largest blob (+ anything big attached nearby, e.g. a crown floating just above)
    solid = alpha > 0.5
    lab, n = ndimage.label(ndimage.binary_dilation(solid, iterations=6))
    if n > 1:
        sizes = ndimage.sum(solid, lab, range(1, n + 1))
        keep = 1 + int(np.argmax(sizes))
        alpha = np.where(lab == keep, alpha, 0)
    rgb = np.dstack([r, g, b]).clip(0, 255).astype(np.uint8)
    out = Image.fromarray(np.dstack([rgb, (alpha * 255).astype(np.uint8)]), 'RGBA')
    return out, ('magenta' if magenta else 'green')


def gold_fix(im, box):
    """A thin gold tiara on a magenta screen mirrors the background and gets keyed out with it.
    Inside box (x0,y0,x1,y1) repaint the pinkish pixels gold, keeping their brightness, before keying."""
    a = np.asarray(im.convert('RGB')).astype(np.float32)
    border = np.concatenate([a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    x0, y0, x1, y1 = box
    r = a[y0:y1, x0:x1]
    pink = (np.minimum(r[..., 0], r[..., 2]) - r[..., 1]) > 12
    t = np.clip((np.linalg.norm(r - bg, axis=2) - 25) / 110, 0, 1)[..., None]
    L = (r.max(axis=2) * 0.5 + r.mean(axis=2) * 0.5)[..., None] / 255
    gold = np.concatenate([L * 255, L * 215, L * 110], axis=2).clip(0, 255)
    a[y0:y1, x0:x1] = np.where(pink[..., None], bg * (1 - t) + gold * t, r)
    return Image.fromarray(a.astype(np.uint8))


def fit(im):
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a > 16)
    im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    S = max(im.size)
    pad = int(S * 0.03)
    can = Image.new('RGBA', (S + 2 * pad, S + pad), (0, 0, 0, 0))
    can.paste(im, ((S + 2 * pad - im.width) // 2, S + pad - im.height), im)
    can = can.resize((SIZE, SIZE * can.height // can.width), Image.LANCZOS)
    sq = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    sq.paste(can, (0, SIZE - can.height), can)
    return sq


def unit_name(key):
    return key[3:] if key.startswith('hu_') else key


def main(src, preview=None, gold=None):
    gold = gold or {}
    html = open(GAME, encoding='utf-8').read()
    m = PAT.search(html)
    assert m, 'embed block not found'
    data = json.loads(m.group(1))
    done, shots = [], []
    for fn in sorted(os.listdir(src)):
        key, ext = os.path.splitext(fn)
        if ext.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
            continue
        if key not in data:
            print('skip (unknown key):', fn)
            continue
        im = Image.open(os.path.join(src, fn))
        if key in gold:
            im = gold_fix(im, gold[key])
        cut, bg = matte(im)
        sq = fit(cut)
        buf = io.BytesIO()
        sq.save(buf, 'WEBP', quality=84, method=6)
        u = unit_name(key)
        open(os.path.join(UNITS, u + '.webp'), 'wb').write(buf.getvalue())
        for f in ('_a', '_b'):
            p = os.path.join(UNITS, u + f + '.webp')
            if os.path.exists(p):
                os.remove(p)
        data[key] = ['data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode()]
        done.append(f'{key} ({bg}, {len(buf.getvalue()) // 1024} KB)')
        shots.append(sq)
    new = ('Object.entries(' + json.dumps(data) + ").forEach(([k, fr]) => { ART[k] = fr.map((u, i) => "
           "`<image class=\"hf${i}\" href=\"${u}\" x=\"2\" y=\"2\" width=\"96\" height=\"92\" preserveAspectRatio=\"xMidYMax meet\"/>`).join(''); });")
    html = html[:m.start()] + new + html[m.end():]
    open(GAME, 'w', encoding='utf-8').write(html)
    print('imported', len(done), ':', ', '.join(done))
    if preview and shots:
        sheet = Image.new('RGBA', (SIZE * len(shots), SIZE * 2), (0, 0, 0, 0))
        for i, s in enumerate(shots):
            for j, col in enumerate(((233, 201, 140, 255), (40, 52, 60, 255))):
                tile = Image.new('RGBA', (SIZE, SIZE), col)
                tile.alpha_composite(s)
                sheet.paste(tile, (i * SIZE, j * SIZE))
        sheet.save(preview)


if __name__ == '__main__':
    args = sys.argv[1:]
    prev = None
    if '--preview' in args:
        i = args.index('--preview')
        prev = args[i + 1]
        del args[i:i + 2]
    gold = {}
    while '--gold' in args:  # --gold key=x0,y0,x1,y1 : rescue a gold crown/tiara keyed out on magenta
        i = args.index('--gold')
        k, b = args[i + 1].split('=')
        gold[k] = tuple(int(v) for v in b.split(','))
        del args[i:i + 2]
    main(args[0], prev, gold)
