"""Перенос годовой модели Zynk (2005-2021) на Python: версия для сверки с эталоном Excel.

Порядок переноса: входы -> единичные предпосылки -> годовая модель -> метрики.
Здесь только базовый сценарий, заданный в книге: prob=3 (p90), fuel=1 (метан), shiftDay=2.
Режим legacy=True повторяет формулу Excel один в один (включая амортизацию со знаком плюс
в налоговой базе), legacy=False исправляет её.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass

import numpy as np

N = 17
MONTHS = 12
DAYS_YEAR = 365
HOURS_DAY = 24
THOUSAND = 1000


@dataclass
class Inputs:
    # со "Сводной"
    priceZinking: float = 14.0      # тыс. руб./т
    coc: float = 0.20               # себестоимость капитала
    rateEuro: float = 34.0          # руб./евро
    # общее
    prob: int = 3                   # 1=p10, 2=p50, 3=p90
    fuel: int = 1                   # 1=метан, 2=сжиженный газ
    shiftDay: int = 2
    hoursDay: float = 8
    daysMonth: float = 21
    numPeopleShift: float = 20
    averSalaryProd: float = 15      # тыс. руб./мес
    numPeopleAdm: float = 5
    averSalaryAdm: float = 20
    otherOverhead: float = 1        # млн руб./год
    # сценарии p10 / p50 / p90 (как в клетках E/F/G листа "Одиночные...")
    production_10: float = 400.0
    production_50: float = 500.0
    production_90: float = 600.0
    defattingNorm_50: float = 1.5
    acidNorm_50: float = 25.0
    saltNorm_50: float = 2.5
    zinkNorm_50: float = 80.0
    zinkUse_10: float = 0.8
    zinkUse_50: float = 0.7
    zinkUse_90: float = 0.6
    zinkMudPrice_10: float = 0.7
    zinkMudPrice_50: float = 0.6
    zinkMudPrice_90: float = 0.5
    waterNorm_10: float = 300.0
    waterNorm_50: float = 450.0
    waterNorm_90: float = 600.0
    compIronZinkPrice_10: float = 0.75
    compIronZinkPrice_50: float = 0.7
    compIronZinkPrice_90: float = 0.6
    drossPrice_10: float = 0.4
    drossPrice_50: float = 0.35
    drossPrice_90: float = 0.3
    # цены (с НДС)
    defattingPrice: float = 40.0     # руб./кг
    acidPrice: float = 40.0
    saltPrice: float = 200.0
    zinkPrice: float = 80.0
    zink1stPurch: float = 200.0      # т
    methUseWork3T: float = 55.0      # м3/ч при 3 т/ч
    methUseNonWork: float = 7.7
    methUseOth: float = 50.0
    methPrice: float = 5.0           # руб./м3
    lngUseWork3T: float = 73.0       # кг/ч при 3 т/ч
    lngUseNonWork: float = 10.2
    lngUseOth: float = 66.0
    lngPrice: float = 10.0           # руб./кг
    powerTotal: float = 172.0        # кВт
    powerPrice: float = 2.0          # руб./кВт*ч
    waterPrice: float = 2.0
    dryAcidMug10t: float = 100.0
    wastePrice: float = 400.0
    compIronZink10t: float = 100.0
    dross10t: float = 120.0
    # оборудование
    tankVolume: float = 29.0
    aTankPretr: float = 13.16
    numTankPretr: float = 10
    aBathHeat: float = 86.8 / 9
    numBathHeat: float = 9
    # время и график оплат
    equipPayPerc: float = 0.2
    equipPayWeeks: tuple = (0, 20, 24, 28, 32)
    buildPayPerc: float = 0.2
    buildPayWeeks: tuple = (3, 7, 11, 15, 20)
    utilPayPerc: float = 0.2
    utilPayWeeks: tuple = (6, 9, 12, 15, 18)
    stockPayWeek: float = 38
    equipTime: int = 44
    # здания и коммуникации
    buildings: float = 30.0
    utilities: float = 10.0
    # налоги
    taxRate_VAT: float = 0.18
    taxRate_Property: float = 0.022
    taxRate_Profit: float = 0.24
    taxFed_Profit: float = 0.3125
    rateDeprBuild: float = 10
    rateDeprEquipm: float = 12
    opexDeduct: float = 0.85
    lossCFYears: int = 5
    # инфляция
    cpi_2005: float = 1.0
    cpi_2006: float = 1.10
    cpi_2021: float = 1.03


def _pick(scn: tuple[float, float, float], prob: int) -> float:
    """CHOOSE(prob, prob10, prob50, prob90): колонки E/F/G листа "Одиночные..."."""
    return scn[prob - 1]


def single(i: Inputs) -> dict[str, float]:
    """Лист "Одиночные Предпосылки и Расчеты". Сценарий — по переключателю prob."""
    prod = _pick((i.production_10, i.production_50, i.production_90), i.prob)
    def_norm = i.defattingNorm_50 * {1: 0.5, 2: 1.0, 3: 1.5}[i.prob]
    acid_norm = i.acidNorm_50 * {1: 0.5, 2: 1.0, 3: 1.5}[i.prob]
    salt_norm = i.saltNorm_50 * {1: 0.5, 2: 1.0, 3: 1.5}[i.prob]
    zink_norm = i.zinkNorm_50 * {1: 0.5, 2: 1.0, 3: 1.5}[i.prob]
    # zinkUse и zinkMudPrice в формулах книги не участвуют — считаем для полноты
    zink_use = _pick((i.zinkUse_10, i.zinkUse_50, i.zinkUse_90), i.prob)
    zink_mud = _pick((i.zinkMudPrice_10, i.zinkMudPrice_50, i.zinkMudPrice_90), i.prob)
    water_norm = _pick((i.waterNorm_10, i.waterNorm_50, i.waterNorm_90), i.prob)
    comp_price = _pick((i.compIronZinkPrice_10, i.compIronZinkPrice_50, i.compIronZinkPrice_90), i.prob)
    dross_price = _pick((i.drossPrice_10, i.drossPrice_50, i.drossPrice_90), i.prob)

    prod_hour = prod / i.daysMonth / i.hoursDay
    run_h = i.hoursDay * i.shiftDay * i.daysMonth * MONTHS

    out: dict[str, float] = {}
    # реагенты: расход т/год и затраты с НДС, млн руб./год
    for name, norm, price, tank_num, prod_conc, tech_conc, first_fixed in (
        ("defatting", def_norm, i.defattingPrice, 1.0, 0.30, 0.10, None),
        ("acid", acid_norm, i.acidPrice, 8.0, 0.32, 0.15, None),
        ("salt", salt_norm, i.saltPrice, 1.0, 1.0, 0.585, None),
        ("zink", zink_norm, i.zinkPrice, None, None, None, i.zink1stPurch),
    ):
        use_ann = norm * prod * MONTHS / THOUSAND
        cost = price * use_ann / THOUSAND
        if first_fixed is None:
            first_purch = i.tankVolume * tech_conc / prod_conc * tank_num
        else:
            first_purch = first_fixed
        out[name + "UseAnn"] = use_ann
        out[name + "Cost"] = cost
        out[name + "1stPurch"] = first_purch
        out[name + "1stCost"] = price * first_purch / THOUSAND

    # топливо
    for name, use3t, nonwork, oth, price in (
        ("meth", i.methUseWork3T, i.methUseNonWork, i.methUseOth, i.methPrice),
        ("lng", i.lngUseWork3T, i.lngUseNonWork, i.lngUseOth, i.lngPrice),
    ):
        work = use3t / 3 * prod_hour
        use_ann = ((work + oth) * run_h + nonwork * (DAYS_YEAR * HOURS_DAY - run_h)) / THOUSAND
        out[name + "UseWork"] = work
        out[name + "UseAnn"] = use_ann
        out[name + "Cost"] = price * use_ann / THOUSAND

    out["fuelCost"] = (out["methCost"], out["lngCost"])[i.fuel - 1]
    # электричество
    out["powerUseAnn"] = i.powerTotal * run_h / THOUSAND
    out["powerCost"] = i.powerPrice * out["powerUseAnn"] / THOUSAND
    # вода (в Opex не входит — так в книге)
    out["waterUseAnn"] = water_norm * run_h / THOUSAND
    out["waterCost"] = i.waterPrice * out["waterUseAnn"] / THOUSAND
    # отходы
    out["dryAcidMug"] = i.dryAcidMug10t / 10000 * prod * MONTHS
    out["compIronZink"] = i.compIronZink10t / 10000 * prod * MONTHS
    out["dross"] = i.dross10t / 10000 * prod * MONTHS
    out["wasteCost"] = i.wastePrice * out["dryAcidMug"] / THOUSAND
    out["wasteRevenue"] = i.zinkPrice * (dross_price * out["dross"] + comp_price * out["compIronZink"]) / THOUSAND
    # персонал
    out["totalSalaryAnn"] = (i.numPeopleShift * i.averSalaryProd * i.shiftDay + i.averSalaryAdm * i.numPeopleAdm) * MONTHS / THOUSAND
    # оборудование, тыс. евро
    equip_items = [
        i.aTankPretr * i.numTankPretr, i.aBathHeat * i.numBathHeat, 72.5, 205.3, 84.2, 114.7,
        131.6, 99.5, 17.6, 14.7, 49.2, 8.0, 65.6, 29.2, 29.5, 168.0, 222.1,
        256.8 / 4 * 4, 74.0, 98.4, 100.0, 80.0,
    ]
    out["totalEquipm"] = float(sum(equip_items))
    out["production"] = prod
    out["productionHour"] = prod_hour
    out["zinkUse"] = zink_use
    out["zinkMudPrice"] = zink_mud
    out["waterNorm"] = water_norm
    out["compIronZinkPrice"] = comp_price
    out["drossPrice"] = dross_price
    out["defattingNorm"] = def_norm
    out["acidNorm"] = acid_norm
    out["saltNorm"] = salt_norm
    out["zinkNorm"] = zink_norm
    return out


def _prev(x: np.ndarray) -> np.ndarray:
    return np.concatenate(([0.0], x[:-1]))


def _prev_cum(x: np.ndarray) -> np.ndarray:
    return _prev(np.cumsum(x))


def annual(i: Inputs, s: dict[str, float], legacy: bool = True) -> dict[str, np.ndarray]:
    """Лист "Предпосылки и Расчета по Годам", столбцы D..T (17 лет, 2005..2021)."""
    idx = np.arange(N)
    first = idx == 0
    vat = i.taxRate_VAT
    r: dict[str, np.ndarray] = {}

    # календарь и инфляция
    cpi = np.empty(N)
    cpi[0] = i.cpi_2005
    cpi[1] = i.cpi_2006
    step = (i.cpi_2006 - i.cpi_2021) / (N - 2)
    for k in range(2, N):
        cpi[k] = cpi[k - 1] - step
    r["CPI"] = cpi
    infl = np.empty(N)
    infl[0] = cpi[0]
    for k in range(1, N):
        infl[k] = infl[k - 1] * cpi[k]
    r["Infl_Index"] = infl

    prod_series = np.where(first, 0.0, s["production"] * MONTHS / THOUSAND)
    r["ProdSeries"] = prod_series
    year_num = idx + 1

    flag = np.zeros(N)
    for k in range(N):
        if k == 0:
            flag[k] = 0 if prod_series[k] == 0 else flag[k - 1] + 1
        else:
            flag[k] = flag[k - 1] + 1 if prod_series[k] > 0 else 0
    r["Flag_CumProd"] = flag
    prod_flag = (flag > 0).astype(float)
    first_prod = (flag == 1).astype(float)
    r["ProdFlag"] = prod_flag
    r["FirstProdFlag"] = first_prod

    # капитальные затраты
    equip = np.zeros(N); equip[0] = s["totalEquipm"] * i.rateEuro / THOUSAND
    build = np.zeros(N); build[0] = i.buildings / (1 + vat)
    util = np.zeros(N); util[0] = i.utilities / (1 + vat)
    constr = build + util
    capex_real = equip + constr
    r.update(EquipSeries=equip, BuildSeries=build, UtilSeries=util, ConstrSeries=constr, CapexReal=capex_real)

    # текущие затраты (реальные, без НДС)
    defat = np.where(first, s["defatting1stCost"], s["defattingCost"]) / (1 + vat)
    acid = np.where(first, s["acid1stCost"], s["acidCost"]) / (1 + vat)
    salt = np.where(first, s["salt1stCost"], s["saltCost"]) / (1 + vat)
    zink = np.where(first, s["zink1stCost"], s["zinkCost"]) / (1 + vat)
    power = np.where(first, 0.0, s["powerCost"] + s["fuelCost"]) / (1 + vat)
    var_real = defat + acid + salt + zink + power
    var_nom = var_real * infl
    salary = np.where(first, 0.0, s["totalSalaryAnn"])
    overhead = np.where(first, 0.0, i.otherOverhead) / (1 + vat)
    fix_real = salary + overhead
    fix_nom = fix_real * infl
    # OpexReal: в книге для 2006+ стоит копия строки FixedCostNom (находка 9.4)
    opex_real = np.where(first, fix_real + var_real, fix_nom) if legacy else fix_real + var_real
    opex_nom = var_nom + fix_nom
    r.update(DefatSeries=defat, AcidSeries=acid, SaltSeries=salt, ZinkSeries=zink, PowerSeries=power,
             VariableCostReal=var_real, VariableCostNom=var_nom, SalarySeries=salary,
             OverheadSeries=overhead, FixedCostReal=fix_real, FixedCostNom=fix_nom,
             OpexReal=opex_real, OpexNom=opex_nom)

    capex = -capex_real
    opex = -opex_nom
    r["Capex"] = capex
    r["Opex"] = opex

    rev_main = i.priceZinking * prod_series * infl / (1 + vat)
    rev_waste = np.where(first, 0.0, s["wasteRevenue"] * infl) / (1 + vat)
    rev_tot = rev_main + rev_waste
    r.update(RevenueMain=rev_main, RevenueWaste=rev_waste, RevenueTot=rev_tot)
    r["PreTaxCashFlow"] = rev_tot + opex + capex

    # амортизируемая база: в первый год производства — всё накопленное
    def depr_base(series: np.ndarray) -> np.ndarray:
        return np.where(first_prod == 1, np.where(first, series, _prev_cum(series)),
                        np.where(prod_flag > 0, series, 0.0))

    base_b = depr_base(constr)
    base_e = depr_base(equip)
    r["DeprCapexBuild"] = base_b
    r["DeprCapexEquip"] = base_e

    def depreciation(base: np.ndarray, life: float) -> np.ndarray:
        out = np.zeros(N)
        R = int(life)
        for k in range(N):
            lo = max(0, k - R + 1)
            out[k] = base[lo:k + 1].sum() / life
        return out

    dep_b = depreciation(base_b, i.rateDeprBuild)
    dep_e = depreciation(base_e, i.rateDeprEquipm)
    r["DepreciationBuild"] = dep_b
    r["DepreciationEquip"] = dep_e

    nbv = np.cumsum(base_b) + np.cumsum(base_e) - np.cumsum(dep_b) - np.cumsum(dep_e)
    r["NBV"] = nbv
    aver = np.where(first, nbv, (_prev(nbv) + nbv) / 2)
    r["AverNBV"] = aver
    prop_tax = -aver * i.taxRate_Property
    r["PropTax"] = prop_tax

    vat_exp = (capex + opex) * vat
    vat_rev = rev_tot * vat
    vat_pbl = np.maximum(vat_rev + vat_exp, 0)
    vat_rcvbl = -np.minimum(vat_rev + vat_exp, 0)
    r.update(VATExp=vat_exp, VATRev=vat_rev, VATPbl=vat_pbl, VATRcvbl=vat_rcvbl)

    # налоговый блок идёт после прибыли, но в книге считаются циклически — считаем итеративно
    # ПТОИ/EBITDA нужны для CFO, налог на прибыль — для CFO. Считаем в порядке книги:
    costs = opex
    ebitda = rev_tot + costs
    r.update(Costs=costs, EBITDA=ebitda)

    sign = 1.0 if legacy else -1.0
    taxbl = rev_tot + opex * i.opexDeduct + prop_tax + sign * dep_b + sign * dep_e
    r["TaxblInc"] = taxbl

    nol_beg = np.zeros(N); nol_gen = np.zeros(N); nol_used = np.zeros(N); nol_exp = np.zeros(N)
    for k in range(N):
        nol_beg[k] = 0.0 if k == 0 else nol_beg[k - 1] + nol_gen[k - 1] + nol_used[k - 1] + nol_exp[k - 1]
        nol_gen[k] = -min(taxbl[k], 0.0)
        nol_used[k] = -min(taxbl[k], nol_beg[k]) if taxbl[k] > 0 else 0.0
        if k < i.lossCFYears:
            nol_exp[k] = 0.0
        else:
            old = nol_gen[: k - int(i.lossCFYears) + 1].sum()
            nol_exp[k] = min(-old - nol_used[: k + 1].sum() - nol_exp[:k].sum(), 0.0)
    r.update(NolBegBal=nol_beg, NolGenerated=nol_gen, NolUsed=nol_used, NolExpired=nol_exp)
    nol_end = nol_beg + nol_gen + nol_used + nol_exp
    r["NolEndBal"] = nol_end
    nol_adj = nol_gen + nol_used
    r["NolAdjustment"] = nol_adj
    adj_tax_income = taxbl + nol_adj
    r["AdjTaxIncome"] = adj_tax_income

    inc_tax_nom = adj_tax_income * i.taxRate_Profit
    r["IncomeTaxNom"] = inc_tax_nom
    r["IncomeTaxReal"] = inc_tax_nom / infl
    r["IncomeTaxDisc"] = inc_tax_nom / (1 + i.coc) ** (year_num - 1)
    r["TaxTotal"] = prop_tax - inc_tax_nom

    # дебиторка по НДС и федеральная доля
    fnd = inc_tax_nom * i.taxFed_Profit
    r["VATFndAvlbl"] = fnd
    vat_bal = np.zeros(N)
    for k in range(N):
        prev_bal = 0.0 if k == 0 else vat_bal[k - 1]
        vat_bal[k] = prev_bal + vat_rcvbl[k] - min(prev_bal + vat_rcvbl[k], vat_pbl[k] + fnd[k])
    r["VATBalance"] = vat_bal
    vat_wcc = -vat_bal + np.concatenate(([0.0], vat_bal[:-1]))
    r["VATWCC"] = vat_wcc

    pt_oi = ebitda - dep_b - dep_e + prop_tax
    atoi = pt_oi - inc_tax_nom
    cfo = rev_tot + costs + prop_tax - inc_tax_nom
    ncf = cfo + capex + vat_wcc
    r.update(PTOI=pt_oi, ATOI=atoi, CFO=cfo, WorkCap=vat_wcc, NCF=ncf)
    r["CumNCF"] = np.cumsum(ncf)
    disc = ncf / (1 + i.coc) ** idx
    r["DiscNCF"] = disc
    r["CumDiscNCF"] = np.cumsum(disc)
    r["NegNCF"] = -np.minimum(ncf, 0)
    r["NCFCheck"] = rev_tot + opex + capex + prop_tax + vat_wcc - inc_tax_nom - ncf
    r["ATOICheck"] = ncf - capex - dep_b - dep_e - vat_wcc - atoi
    return r


def metrics(i: Inputs, r: dict[str, np.ndarray]) -> dict[str, float]:
    ncf = r["NCF"]
    capex = r["Capex"]
    k = np.arange(1, N + 1)
    npv_excel = float((ncf / (1 + i.coc) ** k).sum())
    npv_capex = float((capex / (1 + i.coc) ** k).sum())
    out = {
        "ncf_sum": float(ncf.sum()),
        "npv_excel": npv_excel,
        "npv_t0": float(r["DiscNCF"].sum()),
        "pi": 1 - npv_excel / npv_capex if npv_capex else float("nan"),
        "capex_sum": float(capex.sum()),
    }
    out["irr"] = _irr(ncf)
    return out


def _irr(cf: np.ndarray) -> float:
    """IRR перебором по сетке + параболическим уточнением (без scipy)."""
    def f(rate: float) -> float:
        return float((cf / (1 + rate) ** np.arange(len(cf))).sum())

    lo, hi = -0.99, 10.0
    grid = np.linspace(lo, hi, 20000)
    vals = np.array([f(x) for x in grid])
    roots = np.where(np.sign(vals[:-1]) * np.sign(vals[1:]) < 0)[0]
    if len(roots) == 0:
        return float("nan")
    a, b = grid[roots[0]], grid[roots[0] + 1]
    for _ in range(200):
        m = (a + b) / 2
        if np.sign(f(a)) * np.sign(f(m)) <= 0:
            b = m
        else:
            a = m
    return (a + b) / 2


def main() -> None:
    """Печать базового прогона: сценарий, который сейчас стоит в книге."""
    i = Inputs(prob=1)
    s = single(i)
    r = annual(i, s, legacy=True)
    m = metrics(i, r)
    print("Производство:", f"{s['production']:.0f} т/мес")
    print(f"NPV (конвенция Excel, как на Сводной) {m['npv_excel']:.6f} млн руб.")
    print(f"NPV к моменту 0                      {m['npv_t0']:.6f} млн руб.")
    print(f"Сумма денежных потоков               {m['ncf_sum']:.6f} млн руб.")
    print(f"PI (индекс прибыльности)             {m['pi']:.6f}")
    print(f"IRR                                  {m['irr']:.6f}")
    print("NCF по годам:", [round(float(x), 4) for x in r["NCF"]])


if __name__ == "__main__":
    main()
