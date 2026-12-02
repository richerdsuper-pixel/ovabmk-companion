#!/usr/bin/env python3
"""Делает картинки фигур чётче: локальный контраст, резкость деталей, чуть сочнее цвет.

Запуск: python3 tools/enhance_units.py
Берёт docs/chess/units/*.webp, перезаписывает их улучшенными и заново встраивает в docs/chess/zoo-chess.html
(тот же блок, что пишет tools/embed_units.py). Запускать ОДИН раз после embed_units.py —
повторный запуск усилит резкость ещё раз.
"""
import base64
import glob
import io
import json
import os
import re

from PIL import Image, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
UNITS = os.path.join(HERE, '..', 'docs', 'chess', 'units')
GAME = os.path.join(HERE, '..', 'docs', 'chess', 'zoo-chess.html')
from embed_units import HUMANS  # noqa: E402


def enhance(im):
    a = im.getchannel('A')
    rgb = im.convert('RGB')
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=12, percent=45, threshold=0))
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.1, percent=90, threshold=1))
    rgb = ImageEnhance.Color(rgb).enhance(1.12)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.06)
    out = rgb.convert('RGBA')
    out.putalpha(a)
    return out


def main():
    files = sorted(glob.glob(os.path.join(UNITS, '*.webp')))
    blobs = {}
    for p in files:
        name = os.path.basename(p)[:-5]
        im = enhance(Image.open(p).convert('RGBA'))
        buf = io.BytesIO()
        im.save(buf, 'WEBP', quality=82, method=6)
        open(p, 'wb').write(buf.getvalue())
        blobs[name] = buf.getvalue()
    data = {}
    for name in sorted(blobs):
        if re.search(r'_[ab]$', name):
            continue
        frames = [blobs[name]] + [blobs[name + s] for s in ('_a', '_b') if name + s in blobs]
        key = ('hu_' + name) if name in HUMANS else name
        data[key] = ['data:image/webp;base64,' + base64.b64encode(b).decode() for b in frames]
    html = open(GAME, encoding='utf-8').read()
    pat = re.compile(r"Object\.entries\(\{\"[a-z_]+\": [\[\"].*?\}\)\.forEach\(\(\[k, (?:uri|fr)\]\) => \{ ART\[[^\n]*?\}\);", re.S)
    m = pat.search(html)
    assert m, 'embed block not found'
    new = ('Object.entries(' + json.dumps(data) + ").forEach(([k, fr]) => { ART[k] = fr.map((u, i) => "
           "`<image class=\"hf${i}\" href=\"${u}\" x=\"2\" y=\"2\" width=\"96\" height=\"92\" preserveAspectRatio=\"xMidYMax meet\"/>`).join(''); });")
    html = html[:m.start()] + new + html[m.end():]
    open(GAME, 'w', encoding='utf-8').write(html)
    print('enhanced', len(files), 'images,', len(data), 'figures,', sum(map(len, blobs.values())) // 1024, 'KB')


if __name__ == '__main__':
    main()
