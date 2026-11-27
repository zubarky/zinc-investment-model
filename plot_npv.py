"""Рисует гистограмму распределения NPV и сохраняет PNG.

matplotlib в окружении нет, поэтому рисуем сами через Pillow:
столбики гистограммы, нулевая линия, отметки трёх сценариев из книги и подписи.
"""
from __future__ import annotations

import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import montecarlo

OUT = pathlib.Path(__file__).with_name("npv_distribution.png")
W, H = 1400, 800
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 90, 40, 60, 110


def _font(size: int):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main(n: int = 20000) -> None:
    res = montecarlo.simulate(n)
    npv = res["npv"]

    lo, hi = -160.0, 160.0
    bins = np.linspace(lo, hi, 65)
    counts, edges = np.histogram(npv, bins=bins)
    top = counts.max()

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title = _font(28)
    f_text = _font(17)
    f_small = _font(15)

    plot_w = W - MARGIN_L - MARGIN_R
    plot_h = H - MARGIN_T - MARGIN_B

    def x_of(v: float) -> float:
        return MARGIN_L + (v - lo) / (hi - lo) * plot_w

    def y_of(c: float) -> float:
        return MARGIN_T + plot_h - c / top * plot_h

    # сетка и подписи оси X
    for tick in range(-160, 161, 40):
        x = x_of(tick)
        d.line([(x, MARGIN_T), (x, MARGIN_T + plot_h)], fill=(232, 232, 232))
        label = f"{tick:+d}"
        tw = d.textlength(label, font=f_small)
        d.text((x - tw / 2, MARGIN_T + plot_h + 8), label, font=f_small, fill=(90, 90, 90))
    d.text((MARGIN_L + plot_w / 2 - 150, H - 40), "NPV, млн руб.", font=f_text, fill=(40, 40, 40))

    # столбики
    for i in range(len(counts)):
        if counts[i] == 0:
            continue
        x0, x1 = x_of(edges[i]), x_of(edges[i + 1])
        y0 = y_of(counts[i])
        center = (edges[i] + edges[i + 1]) / 2
        color = (70, 130, 180) if center < 0 else (240, 165, 60)
        d.rectangle([x0 + 1, y0, x1 - 1, MARGIN_T + plot_h], fill=color)

    # нулевая линия
    xz = x_of(0)
    d.line([(xz, MARGIN_T), (xz, MARGIN_T + plot_h)], fill=(40, 40, 40), width=2)

    # отметки трёх сценариев из книги
    marks = [(25.87, "p10: +25.9"), (-25.51, "p50: -25.5"), (-121.60, "p90: -121.6")]
    for value, label in marks:
        x = x_of(value)
        d.line([(x, MARGIN_T), (x, MARGIN_T + plot_h)], fill=(190, 30, 45), width=3)
        tw = d.textlength(label, font=f_small)
        d.text((x - tw / 2, MARGIN_T - 26), label, font=f_small, fill=(190, 30, 45))

    # медиана и среднее
    med = float(np.median(npv))
    xm = x_of(med)
    d.line([(xm, MARGIN_T), (xm, MARGIN_T + plot_h)], fill=(20, 120, 60), width=2)

    title = f"Распределение NPV по {len(npv)} прогонам"
    d.text((MARGIN_L, 18), title, font=f_title, fill=(20, 20, 20))

    share = (npv > 0).mean() * 100
    lines = [
        f"Среднее {npv.mean():.1f} млн руб., медиана {med:.1f} млн руб.",
        f"Разброс 5-95%: от {np.percentile(npv,5):.1f} до {np.percentile(npv,95):.1f} млн руб.",
        f"Доля прогонов с NPV > 0: {share:.1f} %",
        "Синие столбцы — убыток, оранжевые — прибыль.",
        "Красные линии — три сценария из исходной книги Excel.",
    ]
    y = 60
    for line in lines:
        d.text((MARGIN_L, y), line, font=f_small, fill=(60, 60, 60))
        y += 20

    d.rectangle([MARGIN_L, MARGIN_T, MARGIN_L + plot_w, MARGIN_T + plot_h], outline=(200, 200, 200))
    img.save(OUT)
    print("сохранено:", OUT)
    print(f"NPV: среднее {npv.mean():.2f}, медиана {med:.2f}, доля > 0 {share:.2f}%")


if __name__ == "__main__":
    main()