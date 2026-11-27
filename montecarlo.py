"""Монте-Карло для модели Zynk: вместо трёх точек p10/p50/p90 — распределения.

Что делает: берёт входные предпосылки, каждую из которых в книге задавали тремя
числами (пессимистичное, среднее, оптимистичное), и вместо выбора одной точки
тянет значение из треугольного распределения на всем диапазоне. Прогон повторяется
N раз, на выходе — распределение NPV, IRR, PI и срока окупаемости.

Почему треугольное: в книге на каждую предпосылку уже есть три числа (min, mode, max),
и треугольное распределение — единственное, которое из них восстанавливается без
домысливания формы. Логика автора модели (сценарии-точки) сохраняется как крайние случаи.

Запуск:
    python zynk_montecarlo.py            # 20 000 прогонов, отчёт в консоль
    python zynk_montecarlo.py 100000     # больше прогонов
"""
from __future__ import annotations

import sys

import numpy as np

import zinc_model as Z

YEARS = 17


def triangular(rng: np.random.Generator, low: float, mode: float, high: float, size: int) -> np.ndarray:
    """Треугольное распределение на (low, high) с вершиной в mode."""
    lo, hi = min(low, high), max(low, high)
    return rng.triangular(lo, mode, hi, size)


def simulate(n: int = 20000, seed: int = 20261127) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    base = Z.Inputs(prob=1)

    # диапазоны (min, mode, max) — из колонок E/F/G листа "Одиночные Предпосылки и Расчеты"
    production = triangular(rng, 400.0, 500.0, 600.0, n)          # т/мес
    defat = triangular(rng, 0.75, 1.5, 2.25, n)                    # кг/т
    acid = triangular(rng, 12.5, 25.0, 37.5, n)
    salt = triangular(rng, 1.25, 2.5, 3.75, n)
    zink = triangular(rng, 40.0, 80.0, 120.0, n)
    water = triangular(rng, 300.0, 450.0, 600.0, n)
    comp_zn = triangular(rng, 0.6, 0.7, 0.75, n)                   # от цены цинка
    dross_p = triangular(rng, 0.3, 0.35, 0.4, n)
    price_znk = triangular(rng, 12.0, 14.0, 16.0, n)               # тыс. руб./т обработки
    coc = triangular(rng, 0.16, 0.20, 0.25, n)

    out_npv = np.empty(n)
    out_ncf = np.empty(n)
    out_pi = np.empty(n)
    out_payback = np.empty(n)
    out_payback_disc = np.empty(n)
    out_capex = np.empty(n)

    idx = np.arange(1, YEARS + 1)

    for k in range(n):
        i = Z.Inputs(prob=1, priceZinking=float(price_znk[k]), coc=float(coc[k]))
        s = dict(Z.single(i))
        s["production"] = float(production[k])
        for name, norm, price, tank, pc, tc in (
            ("defatting", defat[k], 40.0, 1.0, 0.30, 0.10),
            ("acid", acid[k], 40.0, 8.0, 0.32, 0.15),
            ("salt", salt[k], 200.0, 1.0, 1.0, 0.585),
        ):
            use = norm * production[k] * 12 / 1000
            s[name + "UseAnn"] = use
            s[name + "Cost"] = price * use / 1000
            s[name + "1stPurch"] = 29.0 * tc / pc * tank
            s[name + "1stCost"] = price * s[name + "1stPurch"] / 1000
        use_z = zink[k] * production[k] * 12 / 1000
        s["zinkUseAnn"] = use_z
        s["zinkCost"] = 80.0 * use_z / 1000
        s["zink1stPurch"] = 200.0
        s["zink1stCost"] = 80.0 * 200.0 / 1000
        dross = 120.0 / 10000 * production[k] * 12
        comp = 100.0 / 10000 * production[k] * 12
        s["wasteRevenue"] = 80.0 * (dross_p[k] * dross + comp_zn[k] * comp) / 1000
        s["waterNorm"] = float(water[k])

        r = Z.annual(i, s, legacy=True)
        ncf = r["NCF"]
        out_ncf[k] = float(ncf.sum())
        out_npv[k] = float((ncf / (1 + i.coc) ** idx).sum())
        capex = r["Capex"]
        npv_capex = float((capex / (1 + i.coc) ** idx).sum())
        out_capex[k] = -float(capex.sum())
        out_pi[k] = 1 - out_npv[k] / npv_capex if npv_capex else float("nan")
        cum = np.cumsum(ncf)
        positive = np.where(cum > 0)[0]
        out_payback[k] = float(positive[0] + 1) if len(positive) else float("nan")
        cum_disc = np.cumsum(ncf / (1 + i.coc) ** idx)
        pos_d = np.where(cum_disc > 0)[0]
        out_payback_disc[k] = float(pos_d[0] + 1) if len(pos_d) else float("nan")

    return {
        "npv": out_npv,
        "ncf": out_ncf,
        "pi": out_pi,
        "payback": out_payback,
        "payback_disc": out_payback_disc,
        "capex": out_capex,
    }


def report(res: dict[str, np.ndarray]) -> None:
    npv = res["npv"]
    q = np.percentile(npv, [5, 25, 50, 75, 95])
    print(f"прогонов: {len(npv)}")
    print("\nNPV, млн руб.")
    print(f"  среднее          {npv.mean():10.2f}")
    print(f"  медиана          {np.median(npv):10.2f}")
    print(f"  стандартное откл {npv.std(ddof=1):10.2f}")
    print(f"  минимум          {npv.min():10.2f}")
    print(f"  максимум         {npv.max():10.2f}")
    print("  процентили:")
    for p, v in zip((5, 25, 50, 75, 95), q):
        print(f"    {p:2d}% {v:10.2f}")
    share = (npv > 0).mean() * 100
    print(f"\n  доля прогонов с NPV > 0: {share:.2f}%")
    cap = res["capex"]
    print(f"  капзатраты            : {cap.mean():.2f} млн руб. (разброс только от курса евро — он в этой модели фиксирован)")

    pi = res["pi"]
    print("\nPI")
    print(f"  медиана {np.median(pi):.3f}, 5% {np.percentile(pi,5):.3f}, 95% {np.percentile(pi,95):.3f}")

    for key, label in (("payback", "простая (накопленный поток)"),
                       ("payback_disc", "дисконтированная (приведённый поток)")):
        pb = res[key]
        ok = pb[~np.isnan(pb)]
        print(f"\nСрок окупаемости, {label}")
        if len(ok):
            print(f"  окупилось в {len(ok)/len(pb)*100:.1f}% прогонов, медиана {np.median(ok):.0f} год")
        else:
            print("  не окупается ни в одном прогоне")

    print("\nТри точки из книги для сравнения:")
    for prob, tag in ((1, "p10 (400 т/мес)"), (2, "p50 (500 т/мес)"), (3, "p90 (600 т/мес)")):
        i = Z.Inputs(prob=prob)
        r = Z.annual(i, Z.single(i), legacy=True)
        m = Z.metrics(i, r)
        print(f"  {tag:18} NPV {m['npv_excel']:10.2f}   IRR {m['irr']:8.4f}   PI {m['pi']:7.3f}")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    report(simulate(n))