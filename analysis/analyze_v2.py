"""Analyse the second experiment (results_v2: occlusion series of 12 objects) -> analysis/report_v2.html.

    python analysis/analyze_v2.py                          # uses analysis/results_v2.csv
    python analysis/analyze_v2.py --csv other_export.csv
    python analysis/analyze_v2.py --keep-all               # do not exclude chance-level participants

Every image is one step of an occlusion series (`book_<object>_sNN`). Each image has its own
occlusion_percentage (0-90 %, from renders/occlusion_database.json); images with rotated_180 show the same
object turned around, so the book covers it from the other end. All answers are text (4AFC, chance 25 %).

Same statistics as analyze.py (its helpers are reused):
- accuracy with 95 % Wilson intervals; Fisher / chi-square on trials;
- RT = median of trials <= RT_LIMIT_MS; relative RT = trial RT / that participant's median (bootstrap CI);
- RT tests on per-person medians: Wilcoxon (within-subject) or Mann-Whitney (between-subject);
- logistic models (correct ~ occlusion [+ factor] [+ object + participant]) by maximum likelihood, Wald tests.
Participants with fewer than MIN_TRIALS answers, or whose accuracy is not significantly above chance, are excluded.
Also: zoom x device (per-person zoom gains, interaction model), speed vs accuracy for people and groups, learning
with and without the first WARMUP trials of each block, a table of how the slow-answer cut-off changes the RT
results (--rt-limit, default 6 s), and object-part importance: occlusion % is taken as the hidden share of the
object's length (from end A in the original series, from end B in the rotated one; ENDS names the ends), and a
penalised model estimates the accuracy/RT cost of hiding each tenth of the object.

The report loads plotly-2.35.2.min.js from this folder (downloaded once), so keep the two files together.
"""
import argparse
import json
import math
import re
import shutil
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

from analyze import (AGE_ORDER, DEVICE_ORDER, PLOTLY_FILE, PLOTLY_URL, comparison, compare_tests,
                     group_stats, median_ci, rt_stats, wilson)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHANCE = 0.25
HALFWAY = (1 + CHANCE) / 2          # 62.5 %: halfway between perfect and guessing
MIN_TRIALS = 20                     # people who gave fewer answers are left out
BINS = [-1, 15, 25, 35, 45, 55, 65, 75, 85, 100]
BIN_LABELS = ["0–15", "20", "30", "40", "50", "60", "70", "80", "90"]
BIN_MID = [8, 20, 30, 40, 50, 60, 70, 80, 90]
CATEGORY = {"pen": "writing tools", "marker": "writing tools", "pencil": "writing tools", "ruler": "writing tools",
            "hammer": "tools", "screwdriver": "tools", "pliers": "tools", "wrench": "tools",
            "spoon": "kitchen", "spatula": "kitchen", "whisk": "kitchen", "tongs": "kitchen"}
CAT_ORDER = ["writing tools", "tools", "kitchen"]
SIZE_BINS = [0, 450, 650, 850, 5000]
PUBLIC_DIR = ROOT / "docs" / "results"
SIZE_LABELS = ["< 450 px", "450–650 px", "650–850 px", "> 850 px"]
RT_LIMIT_MS = 6000                  # answers slower than this are left out of RT statistics (kept for accuracy)
WARMUP = 4                          # first trials of each block (new answer buttons) left out in the learning variant
SEGMENTS = 10                       # object length split into 10 parts for the part-importance model
# end A = the end the book covers first in the original series (rotated series cover from end B)
ENDS = {"pen": ("back end", "nib"), "marker": ("back end", "cap"), "pencil": ("back end", "tip"),
        "ruler": ("end A", "end B"), "hammer": ("head", "handle end"), "screwdriver": ("handle", "tip"),
        "pliers": ("handles", "jaws"), "wrench": ("end A", "open end"), "spoon": ("bowl", "handle end"),
        "spatula": ("blade", "handle end"), "whisk": ("handle", "wire loops"), "tongs": ("hinge end", "tips")}


# ---------------------------------------------------------------- models
def logit_fit(X, y):
    """Logistic regression by Newton-Raphson (small ridge for stability); coefficients and standard errors."""
    X = np.column_stack([np.ones(len(y)), X]).astype(float)
    b = np.zeros(X.shape[1])
    for _ in range(100):
        p = 1 / (1 + np.exp(-np.clip(X @ b, -30, 30)))
        w = p * (1 - p) + 1e-9
        h = X.T @ (X * w[:, None]) + 1e-4 * np.eye(X.shape[1])
        step = np.linalg.solve(h, X.T @ (y - p) - 1e-4 * b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b, np.sqrt(np.diag(np.linalg.inv(h)))


def wald_p(b, se):
    return float(2 * stats.norm.sf(abs(b / se)))


def ols_fit(X, y):
    X = np.column_stack([np.ones(len(y)), X]).astype(float)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ b
    dof = len(y) - X.shape[1]
    cov = resid @ resid / dof * np.linalg.pinv(X.T @ X)
    return b, np.sqrt(np.diag(cov)), dof


def dummies(df, cols):
    return pd.get_dummies(df[cols].astype(str), drop_first=True).astype(float).values if cols else np.empty((len(df), 0))


def occ_models(df):
    """Effect of +10 % occlusion on accuracy (odds ratio) and on RT of correct answers (% change), plain and
    controlled for object and participant (fixed effects)."""
    y = df.is_correct.values
    out = {}
    for name, ctrl in [("plain", []), ("controlled", ["object", "participant"])]:
        b, se = logit_fit(np.column_stack([df.occ / 10, dummies(df, ctrl)]), y)
        out[name] = {"or10": math.exp(b[1]), "lo": math.exp(b[1] - 1.96 * se[1]), "hi": math.exp(b[1] + 1.96 * se[1]),
                     "p": wald_p(b[1], se[1])}
    ok = df[df.rt_ok & (df.is_correct == 1)]
    b, se, dof = ols_fit(np.column_stack([ok.occ / 10, dummies(ok, ["object", "participant"])]), np.log(ok.reaction_time_ms.values))
    out["rt"] = {"pct10": (math.exp(b[1]) - 1) * 100, "lo": (math.exp(b[1] - 1.96 * se[1]) - 1) * 100,
                 "hi": (math.exp(b[1] + 1.96 * se[1]) - 1) * 100, "p": float(2 * stats.t.sf(abs(b[1] / se[1]), dof))}
    b, se = logit_fit(df[["occ"]].values / 10, y)
    out["curve"] = {"b0": float(b[0]), "b10": float(b[1])}
    return out


def factor_effect(df, col, level, controls=("object", "participant")):
    """Odds ratio of `col == level`, controlling for occlusion (+ object and participant)."""
    b, se = logit_fit(np.column_stack([df.occ / 10, (df[col] == level).astype(float), dummies(df, list(controls))]), df.is_correct.values)
    return {"or": math.exp(b[2]), "lo": math.exp(b[2] - 1.96 * se[2]), "hi": math.exp(b[2] + 1.96 * se[2]), "p": wald_p(b[2], se[2])}


# ---------------------------------------------------------------- load
def px(s, k):
    m = re.match(r"(\d+)x(\d+)", str(s))
    return float(m.group(k)) if m else math.nan


def load(csv):
    df = pd.read_csv(csv, dtype={"participant": str, "age_group": str, "device": str, "screen": str})
    df = df.drop_duplicates(["participant", "trial_order"])
    db = pd.DataFrame(json.loads((ROOT / "renders" / "occlusion_database.json").read_text(encoding="utf-8"))["images"]).set_index("id")
    df["object"] = df.image_id.map(db.object)
    df["occ"] = df.image_id.map(db.occlusion_percentage).astype(float)
    df["rotated"] = df.image_id.map(db.rotated_180).astype("boolean").fillna(False).astype(bool)
    df["orientation"] = np.where(df.rotated, "rotated 180°", "original")
    df["image"] = df.image_id.map(db.image_path)
    df["step"] = df.image_id.str.extract(r"_s(\d\d)$")[0].astype(int)
    df["occ_bin"] = pd.cut(df.occ, BINS, labels=BIN_LABELS).astype(str)
    df["is_correct"] = df.is_correct.astype(int)
    df["rt_ok"] = df.reaction_time_ms <= RT_LIMIT_MS
    df = df.sort_values(["participant", "trial_order"])
    df["pib"] = df.groupby(["participant", "block"]).cumcount() + 1      # position within the block
    df["category"] = df.object.map(CATEGORY)
    df["result"] = np.where(df.is_correct == 1, "correct", "wrong")
    # displayed image size: width of the image element in CSS px, times the zoom = how large the scene appeared
    df["img_w"] = df.image_px.map(lambda s: px(s, 1)) if "image_px" in df else math.nan
    df["shown_w"] = df.img_w * df.zoom
    df["size_bin"] = pd.cut(df.shown_w, SIZE_BINS, labels=SIZE_LABELS).astype(str)
    df["n_trials"] = df.groupby("participant").trial_order.transform("max")
    return df


def add_rel(df):
    person_median = df[df.rt_ok].groupby("participant").reaction_time_ms.median()
    return df.assign(rel=df.reaction_time_ms / df.participant.map(person_median))


def participants(df):
    p = df.groupby("participant").agg(n=("is_correct", "size"), k=("is_correct", "sum"), device=("device", "first"),
                                      age=("age_group", "first"), lang=("language", "first"), screen=("screen", "first"),
                                      img=("img_w", "median"), dpr=("dpr", "first") if "dpr" in df else ("device", "first"),
                                      rt=("reaction_time_ms", lambda s: float(s[s <= RT_LIMIT_MS].median()))).reset_index()
    p["acc"] = p.k / p.n
    p["p_chance"] = [stats.binomtest(int(k), int(n), CHANCE, alternative="greater").pvalue for k, n in zip(p.k, p.n)]
    p["reason"] = np.where(p.n < MIN_TRIALS, "short", np.where(p.p_chance >= 0.05, "chance", ""))
    p["excluded"] = p.reason != ""
    return p.sort_values("acc")


# ---------------------------------------------------------------- build
def counts(P, col, order):
    vc = P[col].value_counts()
    levels = [x for x in order if x in vc] + [x for x in vc.index if x not in order]
    return [{"level": str(lv), "count": int(vc.get(lv, 0))} for lv in levels]


def image_row(g):
    k, n = int(g.is_correct.sum()), len(g)
    lo, hi = wilson(k, n)
    wrong = g.loc[g.is_correct == 0, "chosen_answer"].value_counts()
    return {"image": g.image_id.iloc[0], "object": g.object.iloc[0], "occ": float(g.occ.iloc[0]), "rotated": bool(g.rotated.iloc[0]),
            "step": int(g.step.iloc[0]), "n": n, "correct": k, "acc": k / n, "lo": lo, "hi": hi, **rt_stats(g),
            "src": "../" + g.image.iloc[0], "wrong": ", ".join(f"{a} ×{c}" for a, c in wrong.items())}


def learning(df):
    """Accuracy/RT by position in the test, plus trends; used for all trials and without the block warm-up."""
    d = df.assign(bin=((df.trial_order - 1) // 10) * 10 + 1)
    rows = []
    for b0, g in d.groupby("bin"):
        k, n = int(g.is_correct.sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({"level": f"{int(b0)}–{int(b0) + 9}", "n": n, "acc": k / n, "lo": lo, "hi": hi, **rt_stats(g),
                     "participants": int(g.participant.nunique())})
    ok = df[df.rt_ok]
    rho, rho_p = stats.spearmanr(ok.trial_order, ok.reaction_time_ms)
    rho_w, rho_w_p = stats.spearmanr(ok.trial_order, ok.rel)
    first, second = df[df.trial_order <= df.n_trials / 2].is_correct, df[df.trial_order > df.n_trials / 2].is_correct
    acc_p = stats.fisher_exact([[first.sum(), len(first) - first.sum()], [second.sum(), len(second) - second.sum()]])[1]
    b, se = logit_fit(np.column_stack([df.occ / 10, df.trial_order / 10, dummies(df, ["object", "participant"])]), df.is_correct.values)
    ok_c = ok[ok.is_correct == 1]
    bl, sl, dof = ols_fit(np.column_stack([ok_c.occ / 10, ok_c.trial_order / 10, dummies(ok_c, ["object", "participant"])]), np.log(ok_c.reaction_time_ms.values))
    return {"rows": rows, "n": len(df), "rho": rho, "rho_p": rho_p, "rho_w": rho_w, "rho_w_p": rho_w_p,
            "acc_first": float(first.mean()), "acc_second": float(second.mean()), "acc_p": acc_p,
            "or10": math.exp(b[2]), "or10_p": wald_p(b[2], se[2]),
            "rt10": (math.exp(bl[2]) - 1) * 100, "rt10_p": float(2 * stats.t.sf(abs(bl[2] / sl[2]), dof)),
            "by_block": group_stats(df, "block", [1, 2, 3])}


def block_position(df):
    """Accuracy and RT by position within a block (1-20): how long the warm-up after new answer buttons lasts."""
    rows = group_stats(df, "pib", list(range(1, 21)))
    warm, rest = df[df.pib <= WARMUP], df[df.pib > WARMUP]
    k1, n1, k2, n2 = warm.is_correct.sum(), len(warm), rest.is_correct.sum(), len(rest)
    per = df[df.rt_ok].assign(w=df.pib <= WARMUP).groupby(["participant", "w"]).rel.median().unstack().dropna()
    return {"rows": rows, "acc_warm": k1 / n1, "acc_rest": k2 / n2, "acc_p": stats.fisher_exact([[k1, n1 - k1], [k2, n2 - k2]])[1],
            "rel_warm": float(per[True].median()), "rel_rest": float(per[False].median()),
            "rt_p": float(stats.wilcoxon(per[True], per[False]).pvalue), "people": len(per)}


def zoom_by_device(df):
    """Does zooming in help more on some devices? Rows per device x zoom, per-person zoom gains and an interaction model."""
    d = df.assign(dz=df.device + " · " + df.zoom.astype(str) + "×")
    order = [f"{dv} · {z}×" for dv in DEVICE_ORDER for z in (1, 2)]
    rows = group_stats(d, "dz", order)
    for r in rows:
        r["device"], r["zoom"] = r["level"].split(" · ")
    # per person: accuracy and median RT at 2x minus 1x
    per = []
    for pid, g in df.groupby("participant"):
        if g.zoom.nunique() < 2:
            continue
        a1, a2 = g[g.zoom == 1].is_correct.mean(), g[g.zoom == 2].is_correct.mean()
        ok = g[g.rt_ok]
        r1, r2 = ok[ok.zoom == 1].reaction_time_ms.median(), ok[ok.zoom == 2].reaction_time_ms.median()
        per.append({"pid": pid, "device": g.device.iloc[0], "n": len(g), "img": float(g.img_w.median()) if g.img_w.notna().any() else None,
                    "acc_gain": a2 - a1, "rt_ratio": r2 / r1 if r1 else None})
    P = pd.DataFrame(per)
    ph, pc = P[P.device == "phone"], P[P.device == "computer"]
    tests = {"acc_p": float(stats.mannwhitneyu(ph.acc_gain, pc.acc_gain).pvalue),
             "rt_p": float(stats.mannwhitneyu(ph.rt_ratio.dropna(), pc.rt_ratio.dropna()).pvalue),
             "phone_gain": float(ph.acc_gain.median()), "computer_gain": float(pc.acc_gain.median()),
             "phone_rt": float(ph.rt_ratio.median()), "computer_rt": float(pc.rt_ratio.median()),
             "n_phone": len(ph), "n_computer": len(pc)}
    # trial-level model on phone + computer: occlusion + object + participant + zoom + zoom x phone
    m = df[df.device.isin(["phone", "computer"])]
    z2, phone = (m.zoom == 2).astype(float), (m.device == "phone").astype(float)
    b, se = logit_fit(np.column_stack([m.occ / 10, z2, z2 * phone, dummies(m, ["object", "participant"])]), m.is_correct.values)
    model = {"or_computer": math.exp(b[2]), "or_computer_p": wald_p(b[2], se[2]), "or_phone": math.exp(b[2] + b[3]),
             "ratio": math.exp(b[3]), "ratio_lo": math.exp(b[3] - 1.96 * se[3]), "ratio_hi": math.exp(b[3] + 1.96 * se[3]), "p": wald_p(b[3], se[3])}
    return {"rows": rows, "people": per, "tests": tests, "model": model}


def speed_accuracy(df):
    """Speed vs accuracy at three levels: trials of one person, images, people/groups."""
    p = df.groupby("participant").agg(acc=("is_correct", "mean"), n=("is_correct", "size"), age=("age_group", "first"),
                                      device=("device", "first"))
    p["rt"] = df[df.rt_ok].groupby("participant").reaction_time_ms.median()
    p = p[p.n >= 20]
    rho, rho_p = stats.spearmanr(p.rt, p.acc)
    groups = []
    for col, order in [("age", AGE_ORDER), ("device", DEVICE_ORDER)]:
        for lv in [x for x in order if x in set(p[col])]:
            g = p[p[col] == lv]
            groups.append({"factor": col, "level": lv, "people": len(g), "acc": float(g.acc.median()), "rt": float(g.rt.median())})
    within = []
    for lv in [x for x in AGE_ORDER if x in set(p.age)]:
        g = p[p.age == lv]
        if len(g) >= 5:
            r, rp = stats.spearmanr(g.rt, g.acc)
            within.append({"level": lv, "rho": r, "p": rp, "people": len(g)})
    return {"people": [{"pid": i, **r} for i, r in p.reset_index().set_index("participant").to_dict("index").items()],
            "rho": rho, "rho_p": rho_p, "groups": groups, "within_age": within}


def speed_strategy(df):
    """How speed and errors go together: (a) are wrong answers slower even on the same image, (b) are faster people
    less accurate, (c) what each person does: accuracy by their own speed, and how slow their errors are."""
    ok = df[df.rt_ok].copy()
    ok["lrel"] = np.log(ok.rel)
    # (a) wrong vs correct within the same image and person speed removed (log relative RT ~ wrong + image)
    b, se, dof = ols_fit(np.column_stack([1 - ok.is_correct.values, dummies(ok, ["image_id"])]), ok.lrel.values)
    wrong_img = {"pct": (math.exp(b[1]) - 1) * 100, "lo": (math.exp(b[1] - 1.96 * se[1]) - 1) * 100,
                 "hi": (math.exp(b[1] + 1.96 * se[1]) - 1) * 100, "p": float(2 * stats.t.sf(abs(b[1] / se[1]), dof))}
    # (c) accuracy by each person's own speed: fifths of their own RT
    ok["fifth"] = ok.groupby("participant").rel.transform(lambda r: pd.qcut(r.rank(method="first"), 5, labels=False)) + 1
    caf = []
    for q, g in ok.groupby("fifth"):
        per = g.groupby("participant").is_correct.mean()       # bootstrap over people
        boot = [per.sample(len(per), replace=True, random_state=i).mean() for i in range(400)]
        caf.append({"fifth": int(q), "acc": float(per.mean()), "n": len(g), "lo": float(np.percentile(boot, 2.5)),
                    "hi": float(np.percentile(boot, 97.5)), "rel": float(g.rel.median())})
    # per person: speed, accuracy, how slow their errors are, accuracy of their fastest vs slowest fifth
    people = []
    for pid, g in ok.groupby("participant"):
        w, c = g[g.is_correct == 0], g[g.is_correct == 1]
        row = {"pid": pid, "n": len(g), "errors": len(w), "acc": float(df[df.participant == pid].is_correct.mean()),
               "rt": float(g.reaction_time_ms.median()), "age": g.age_group.iloc[0], "device": g.device.iloc[0],
               "acc_fast": float(g[g.fifth <= 2].is_correct.mean()), "acc_slow": float(g[g.fifth >= 4].is_correct.mean())}
        if len(w) >= 3:
            row["err_ratio"] = float(w.reaction_time_ms.median() / c.reaction_time_ms.median())
            row["fast_err"] = float((w.rel < 1).mean())         # share of errors faster than their own median
            row["p"] = float(stats.mannwhitneyu(w.reaction_time_ms, c.reaction_time_ms).pvalue)
        people.append(row)
    P = pd.DataFrame(people)
    E = P[P.err_ratio.notna()]
    slower = int((E.err_ratio > 1).sum())
    rho_ratio, p_ratio = stats.spearmanr(E.rt, E.err_ratio)
    rho_fast, p_fast = stats.spearmanr(E.rt, E.fast_err)
    rho_acc, p_acc = stats.spearmanr(E.acc, E.err_ratio)
    big = P[P.n >= 20]
    rho, rho_p = stats.spearmanr(big.rt, big.acc)
    slope, icpt = np.polyfit(big.rt / 1000, big.acc, 1)
    # does the between-person link survive image difficulty? accuracy relative to the image's average
    img_acc = df.groupby("image_id").is_correct.transform("mean")
    adj = (df.is_correct - img_acc).groupby(df.participant).mean()
    big = big.assign(adj=big.pid.map(adj))
    rho_adj, p_adj = stats.spearmanr(big.rt, big.adj)
    return {"wrong_img": wrong_img, "caf": caf, "people": people,
            "errors": {"people": len(E), "slower": slower, "sign_p": float(stats.binomtest(slower, len(E)).pvalue),
                       "median_ratio": float(E.err_ratio.median()), "sig": int((E.p < 0.05).sum()),
                       "rho_ratio": rho_ratio, "p_ratio": p_ratio, "rho_fast": rho_fast, "p_fast": p_fast,
                       "median_fast_err": float(E.fast_err.median()), "rho_acc": rho_acc, "p_acc": p_acc,
                       "fast_guessers": int((E.err_ratio < 1).sum())},
            "between": {"rho": rho, "p": rho_p, "slope": slope, "icpt": icpt, "people": len(big),
                        "rho_adj": rho_adj, "p_adj": p_adj,
                        "fast_vs_slow_p": float(stats.wilcoxon(P.acc_fast, P.acc_slow).pvalue),
                        "fast_better": int((P.acc_fast > P.acc_slow).sum()), "fast_worse": int((P.acc_fast < P.acc_slow).sum())}}


def rt_sensitivity(df):
    """Key RT results under different rules for leaving out slow answers."""
    rules = [("none", np.inf, None), ("> 10 s", 10000, None), ("> 6 s", 6000, None), ("> 4 s", 4000, None),
             ("> 3 s", 3000, None), ("> 3× own median", np.inf, 3)]
    out = []
    for name, lim, mult in rules:
        own = df.groupby("participant").reaction_time_ms.transform("median")
        ok_mask = (df.reaction_time_ms <= lim) & ((df.reaction_time_ms <= mult * own) if mult else True)
        d = add_rel(df.assign(rt_ok=ok_mask))
        ok = d[d.rt_ok]
        c = ok[ok.is_correct == 1]
        b, se, dof = ols_fit(np.column_stack([c.occ / 10, dummies(c, ["object", "participant"])]), np.log(c.reaction_time_ms.values))
        per = ok.groupby(["participant", "zoom"]).reaction_time_ms.median().unstack().dropna()
        pw = ok.groupby(["participant", "is_correct"]).rel.median().unstack().dropna()
        if lim == RT_LIMIT_MS:
            name += " (used)"
        out.append({"rule": name, "dropped": int((~ok_mask).sum()), "dropped_pct": float((~ok_mask).mean()),
                    "dropped_acc": float(d[~ok_mask].is_correct.mean()) if (~ok_mask).any() else None,
                    "median": float(ok.reaction_time_ms.median()), "wrong_rel": float(pw[0].median()),
                    "occ_pct": (math.exp(b[1]) - 1) * 100, "occ_p": float(2 * stats.t.sf(abs(b[1] / se[1]), dof)),
                    "zoom_p": float(stats.wilcoxon(per[1], per[2]).pvalue)})
    return out


def _coverage(occ, rotated):
    """Fraction of each length segment hidden; segment 0 is at end A (covered first in the original series)."""
    edges = np.linspace(0, 1, SEGMENTS + 1)
    o = occ / 100
    lo = np.where(rotated, 1 - o, 0.0)
    hi = np.where(rotated, 1.0, o)
    return np.clip((np.minimum(hi[:, None], edges[1:]) - np.maximum(lo[:, None], edges[:-1])) * SEGMENTS, 0, 1)


def _ridge_logit(X, y, off, lam=2.0, lam0=0.3):
    k = X.shape[1]
    D = np.diff(np.eye(k), axis=0)
    P = np.zeros((k + 1, k + 1))
    P[1:, 1:] = lam * D.T @ D + lam0 * np.eye(k)
    Xa = np.column_stack([np.ones(len(y)), X])
    b = np.zeros(k + 1)
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(Xa @ b + off, -30, 30)))
        h = Xa.T @ (Xa * (p * (1 - p) + 1e-9)[:, None]) + P
        step = np.linalg.solve(h, Xa.T @ (y - p) - P @ b)
        b += step
        if np.abs(step).max() < 1e-7:
            break
    return b


def _ridge_ols(X, y, lam=2.0, lam0=0.3):
    k = X.shape[1]
    D = np.diff(np.eye(k), axis=0)
    P = np.zeros((k + 1, k + 1))
    P[1:, 1:] = (lam * D.T @ D + lam0 * np.eye(k)) * len(y) / 50
    Xa = np.column_stack([np.ones(len(y)), X])
    return np.linalg.solve(Xa.T @ Xa + P, Xa.T @ y)


def _nn_logit(X, y, off, lam=1.0, lam0=0.1):
    """Penalised logistic with non-negative 'harm' coefficients: logit = b0 + off - X @ g, g >= 0."""
    k = X.shape[1]
    DtD = np.diff(np.eye(k), axis=0)
    P = lam * DtD.T @ DtD + lam0 * np.eye(k)

    def f(t):
        b0, gg = t[0], t[1:]
        eta = np.clip(b0 + off - X @ gg, -30, 30)
        p = 1 / (1 + np.exp(-eta))
        nll = np.sum(np.logaddexp(0, eta) - y * eta) + 0.5 * gg @ P @ gg
        r = p - y
        return nll, np.concatenate([[r.sum()], -X.T @ r + P @ gg])
    res = optimize.minimize(f, np.zeros(k + 1), jac=True, method="L-BFGS-B", bounds=[(None, None)] + [(0, None)] * k)
    return res.x[0], res.x[1:]


def _nn_ols(X, y, lam=1.0, lam0=0.1):
    """Penalised least squares with non-negative slowing coefficients (intercept free)."""
    k = X.shape[1]
    DtD = np.diff(np.eye(k), axis=0)
    s = math.sqrt(len(y) / 50)
    A = np.vstack([np.column_stack([np.ones(len(y)), X]),
                   np.column_stack([np.zeros(k - 1), math.sqrt(lam) * s * DtD]),
                   np.column_stack([np.zeros(k), math.sqrt(lam0) * s * np.eye(k)])])
    b = np.concatenate([y, np.zeros(2 * k - 1)])
    return optimize.lsq_linear(A, b, bounds=([-np.inf] + [0] * k, [np.inf] * (k + 1))).x[1:]


def part_importance(df, constrained, n_boot=300, n_perm=200, seed=1):
    """How much each tenth of an object's length matters: penalised logistic / linear models of correct (and log
    relative RT of correct answers) on the share of each segment hidden by the book. A participant's ability enters
    as an offset (logit of their accuracy on the other objects).
    constrained=True: hiding a part may only lower accuracy / slow answers (coefficients >= 0), which is physically
    the only sensible direction; constrained=False shows the raw estimates, whose negative cells are noise.
    Bootstrap over participants -> 95 % interval. Permutation (images shuffled across trials, so occlusion carries no
    information) -> noise floor = 95th percentile of what each cell shows by chance."""
    rng = np.random.default_rng(seed)
    ab = df.groupby(["participant", "object"]).is_correct.agg(["sum", "size"])
    tot = ab.groupby("participant").sum()
    out = []
    for obj, g in df.groupby("object"):
        g = g.reset_index(drop=True)
        X = _coverage(g.occ.values, g.rotated.values)
        varies = X.std(0) > 1e-6
        Xv = X[:, varies]
        oth = tot.loc[g.participant].values - ab.loc[list(zip(g.participant, g.object))].values
        pa = (oth[:, 0] + 1) / (oth[:, 1] + 2)
        off = np.log(pa / (1 - pa)) - np.log(df.is_correct.mean() / (1 - df.is_correct.mean()))
        y = g.is_correct.values.astype(float)
        okc = (g.rt_ok & (g.is_correct == 1)).values
        y_rt = np.log(g.rel.values)

        def fit(idx, Xs):
            if constrained:
                b0, harm = _nn_logit(Xs[idx], y[idx], off[idx])
            else:
                b = _ridge_logit(Xs[idx], y[idx], off[idx])
                b0, harm = b[0], -b[1:]
            eta = (b0 + off[idx] - Xs[idx] @ harm).mean()            # typical state of this object's images
            loss = 1 / (1 + np.exp(-(eta + harm))) - 1 / (1 + np.exp(-eta))   # points lost when this part gets hidden
            j = idx[okc[idx]]
            slow = _nn_ols(Xs[j], y_rt[j]) if constrained else _ridge_ols(Xs[j], y_rt[j])[1:]
            return loss, (np.exp(slow) - 1) * 100
        allidx = np.arange(len(g))
        acc0, rt0 = fit(allidx, Xv)
        pids = g.participant.unique()
        rows_of = {p: np.flatnonzero(g.participant.values == p) for p in pids}
        BA, BR = zip(*[fit(np.concatenate([rows_of[p] for p in rng.choice(pids, len(pids))]), Xv) for _ in range(n_boot)])
        NA, NR = zip(*[fit(allidx, Xv[rng.permutation(len(g))]) for _ in range(n_perm)])
        BA, BR, NA, NR = map(np.array, (BA, BR, NA, NR))

        def expand(est, B, N):
            full = [None] * SEGMENTS
            for k, j in enumerate(np.flatnonzero(varies)):
                lo, hi = np.percentile(B[:, k], [2.5, 97.5])
                noise = float(np.percentile(N[:, k] if constrained else np.abs(N[:, k]), 95))
                p_perm = float((np.sum((N[:, k] if constrained else np.abs(N[:, k])) >= (est[k] if constrained else abs(est[k]))) + 1) / (len(N) + 1))
                full[j] = {"est": float(est[k]), "lo": float(lo), "hi": float(hi), "sd": float(B[:, k].std()),
                           "noise": noise, "p": p_perm, "sig": bool(p_perm < 0.05)}
            return full
        out.append({"object": obj, "ends": ENDS[obj], "both": bool(g.rotated.nunique() == 2), "n": len(g),
                    "acc": expand(acc0, BA, NA), "rt": expand(rt0, BR, NR)})
    return out


def part_combined(df, n_boot=500, seed=2):
    """Model-free combined view along each object: for every tenth of the length, compare the images where it is
    hidden (>= half covered) with the images where it is visible, pooled over both covering directions.
    Accuracy points lost and % slower (relative RT of correct answers), with participant-bootstrap intervals."""
    rng = np.random.default_rng(seed)
    out = []
    for obj, g in df.groupby("object"):
        g = g.reset_index(drop=True)
        H = _coverage(g.occ.values, g.rotated.values) >= 0.5
        y = g.is_correct.values.astype(float)
        okc = (g.rt_ok & (g.is_correct == 1)).values
        rel = g.rel.values
        pids = g.participant.unique()
        rows_of = {p: np.flatnonzero(g.participant.values == p) for p in pids}

        def stat(idx):
            a, r = np.full(SEGMENTS, np.nan), np.full(SEGMENTS, np.nan)
            for j in range(SEGMENTS):
                h, v = idx[H[idx, j]], idx[~H[idx, j]]
                if len(h) >= 5 and len(v) >= 5:
                    a[j] = y[v].mean() - y[h].mean()
                    hc, vc = h[okc[h]], v[okc[v]]
                    if len(hc) >= 5 and len(vc) >= 5:
                        r[j] = (np.median(rel[hc]) / np.median(rel[vc]) - 1) * 100
            return a, r
        a0, r0 = stat(np.arange(len(g)))
        B = [stat(np.concatenate([rows_of[p] for p in rng.choice(pids, len(pids))])) for _ in range(n_boot)]
        BA, BR = np.array([b[0] for b in B]), np.array([b[1] for b in B])
        cells = []
        for j in range(SEGMENTS):
            if np.isnan(a0[j]):
                cells.append(None)
                continue
            alo, ahi = np.nanpercentile(BA[:, j], [2.5, 97.5])
            c = {"acc": float(a0[j]), "acc_lo": float(alo), "acc_hi": float(ahi), "acc_sig": bool(alo > 0 or ahi < 0),
                 "n_hidden": int(H[:, j].sum()), "n_visible": int((~H[:, j]).sum()), "rt": None}
            if not np.isnan(r0[j]):
                rlo, rhi = np.nanpercentile(BR[:, j], [2.5, 97.5])
                c.update({"rt": float(r0[j]), "rt_lo": float(rlo), "rt_hi": float(rhi), "rt_sig": bool(rlo > 0 or rhi < 0)})
            cells.append(c)
        out.append({"object": obj, "ends": ENDS[obj], "cells": cells})
    return out


# ---------------------------------------------------------------- how many people would we need?
GRID = [30, 45, 60, 80, 100, 130, 160, 200, 260, 330, 400, 500]


def _power_curve(units, test, groups=None, n_sim=400, seed=3):
    """Resample participants (with replacement, keeping group shares) up to N people, rerun the test, count p < .05.
    Treats the observed effect as the true one, so it is an optimistic guide, not a guarantee."""
    rng = np.random.default_rng(seed)
    if groups is None:
        groups = {"all": units}
    share = {k: len(v) / sum(len(v) for v in groups.values()) for k, v in groups.items()}
    curve = []
    for N in GRID:
        hits = 0
        for _ in range(n_sim):
            sample = {k: [v[i] for i in rng.integers(0, len(v), max(3, round(N * share[k])))] for k, v in groups.items()}
            try:
                p = test(sample)
            except ValueError:
                p = 1.0
            hits += (p is not None and p < 0.05)
        curve.append({"n": N, "power": hits / n_sim})
    need = next((c["n"] for c in curve if c["power"] >= 0.8), None)
    return curve, need


def power_analysis(df):
    """For the effects that are not (or only just) significant: how many participants for 80 % power?
    All tests on per-person values, so resampling people is the right unit."""
    d = df
    per = []
    nowarm = d[d.pib > WARMUP]
    for pid, g in d.groupby("participant"):
        ok = g[g.rt_ok]
        r = {"pid": pid, "device": g.device.iloc[0], "age": g.age_group.iloc[0], "acc": g.is_correct.mean(),
             "rt": ok.reaction_time_ms.median(), "n": len(g)}
        if g.zoom.nunique() == 2:
            r["zgain"] = g[g.zoom == 2].is_correct.mean() - g[g.zoom == 1].is_correct.mean()
            r["z1"], r["z2"] = ok[ok.zoom == 1].reaction_time_ms.median(), ok[ok.zoom == 2].reaction_time_ms.median()
        w = nowarm[nowarm.participant == pid]
        if len(w) >= 20:
            half = w.trial_order <= w.trial_order.median()
            r["h1"], r["h2"] = w[half].is_correct.mean(), w[~half].is_correct.mean()
        for obj in ["hammer", "pliers", "screwdriver", "spoon"]:
            o = g[g.object == obj]
            if o.rotated.nunique() == 2:
                r["rot_" + obj] = o[~o.rotated].is_correct.mean() - o[o.rotated].is_correct.mean()
        per.append(r)
    P = pd.DataFrame(per)
    big = P[P.n >= 20]

    def mw(col, a, b):
        return lambda s: stats.mannwhitneyu([u[col] for u in s[a]], [u[col] for u in s[b]]).pvalue

    def wil(f):
        return lambda s: stats.wilcoxon([f(u) for u in s["all"]]).pvalue

    def rec(frame, cols):
        return frame.dropna(subset=cols).to_dict("records")
    zp = rec(P[P.device == "phone"], ["zgain"]); zc = rec(P[P.device == "computer"], ["zgain"])
    young = rec(big[big.age == "<20"], ["acc"]); mid = rec(big[big.age == "20-29"], ["acc"])
    ph = rec(big[big.device == "phone"], ["acc"]); co = rec(big[big.device == "computer"], ["acc"])
    tests = [
        ("Zoom helps more on computer than phone (zoom gain, phone vs computer)", "zoom × device",
         {"phone": zp, "computer": zc}, mw("zgain", "phone", "computer"),
         f"gain {np.median([u['zgain'] for u in zc]) * 100:.0f} vs {np.median([u['zgain'] for u in zp]) * 100:.0f} points"),
        ("Zoom makes answers faster (RT 1× vs 2×, paired)", "zoom RT", {"all": rec(P, ["z1", "z2"])},
         wil(lambda u: u["z2"] - u["z1"]), f"median {np.median((P.z2 - P.z1).dropna()):.0f} ms per person"),
        ("Accuracy improves during the test, without warm-up (1st vs 2nd half, paired)", "learning (accuracy)",
         {"all": rec(P, ["h1", "h2"])}, wil(lambda u: u["h2"] - u["h1"]),
         f"median {np.median((P.h2 - P.h1).dropna()) * 100:+.1f} points per person"),
        ("Under-20s less accurate than 20–29 (per-person accuracy)", "age (accuracy)", {"<20": young, "20-29": mid},
         mw("acc", "<20", "20-29"), f"{np.median([u['acc'] for u in young]) * 100:.0f} vs {np.median([u['acc'] for u in mid]) * 100:.0f} %"),
        ("Under-20s faster than 20–29 (per-person median RT)", "age (RT)", {"<20": young, "20-29": mid},
         mw("rt", "<20", "20-29"), f"{np.median([u['rt'] for u in young]):.0f} vs {np.median([u['rt'] for u in mid]):.0f} ms"),
        ("Phone users less accurate than computer users (per-person accuracy)", "device (accuracy)", {"phone": ph, "computer": co},
         mw("acc", "phone", "computer"), f"{np.median([u['acc'] for u in ph]) * 100:.0f} vs {np.median([u['acc'] for u in co]) * 100:.0f} %"),
        ("Slower people are less accurate (Spearman, people)", "speed–accuracy (people)", {"all": rec(big, ["acc", "rt"])},
         lambda s: stats.spearmanr([u["rt"] for u in s["all"]], [u["acc"] for u in s["all"]]).pvalue,
         f"ρ = {stats.spearmanr(big.rt, big.acc)[0]:.2f}"),
    ]
    for obj in ["hammer", "pliers", "screwdriver", "spoon"]:
        col = "rot_" + obj
        if col in P:
            tests.append((f"Rotation changes {obj} accuracy (original − rotated, paired)", f"rotation: {obj}",
                          {"all": rec(P, [col])}, wil(lambda u, c=col: u[c]), f"median {P[col].median() * 100:+.0f} points"))
    out = []
    for label, short, groups, test, effect in tests:
        n_now = sum(len(v) for v in groups.values())
        try:
            p_now = float(test(groups))
        except ValueError:
            p_now = None
        curve, need = _power_curve(None, test, groups)
        out.append({"label": label, "short": short, "effect": effect, "n_now": n_now, "p_now": p_now,
                    "curve": curve, "need": need, "groups": {k: len(v) for k, v in groups.items()}})
    return out


def heat_raw(df):
    """Model-free view: accuracy and relative RT per object x orientation x occlusion bin."""
    rows = []
    for (obj, rot), g in df.groupby(["object", "rotated"]):
        cells = []
        for lv in BIN_LABELS:
            c = g[g.occ_bin == lv]
            ok = c[c.rt_ok]
            cells.append(None if c.empty else {"n": len(c), "acc": float(c.is_correct.mean()),
                                               "rel": float(ok.rel.median()) if len(ok) else None})
        hidden = ENDS[obj][1] if rot else ENDS[obj][0]
        rows.append({"object": obj, "rotated": bool(rot), "label": f"{obj} · {hidden} hidden first", "cells": cells})
    return rows



def build(df, keep_all=False):
    people = participants(df)
    excluded = people[people.excluded]
    if not keep_all:
        df = df[~df.participant.isin(excluded.participant)]
    df = add_rel(df)
    P = df.drop_duplicates("participant")
    out = {"overview": {"participants": int(df.participant.nunique()), "trials": len(df), "accuracy": float(df.is_correct.mean()),
                        "median_rt": float(df.loc[df.rt_ok, "reaction_time_ms"].median()), "objects": int(df.object.nunique()),
                        "images": int(df.image_id.nunique()), "first": str(df.received_at.min())[:10],
                        "last": str(df.received_at.max())[:10], "rt_excluded": int((~df.rt_ok).sum()), "rt_limit": RT_LIMIT_MS,
                        "trials_per_person": float(df.groupby("participant").size().median())},
           "excluded": [] if keep_all else [{"pid": r.participant, "n": int(r.n), "acc": float(r.acc), "device": r.device, "age": r.age, "reason": r.reason}
                                            for r in excluded.itertuples()],
           "ages": counts(P, "age_group", AGE_ORDER), "devices": counts(P, "device", DEVICE_ORDER),
           "languages": counts(P, "language", ["cs", "en"]),
           "people": [{"pid": r.participant, "n": int(r.n), "acc": float(r.acc), "device": r.device, "age": r.age, "lang": r.lang,
                       "screen": r.screen, "img": None if pd.isna(r.img) else float(r.img), "rt": float(r.rt),
                       "excluded": bool(r.excluded)} for r in people.itertuples()]}

    # occlusion
    out["models"] = occ_models(df)
    out["occ"] = group_stats(df, "occ_bin", BIN_LABELS)
    for r, mid in zip(out["occ"], BIN_MID):
        r["mid"] = mid
    out["occ_cat"] = {c: group_stats(df[df.category == c], "occ_bin", BIN_LABELS) for c in CAT_ORDER}

    # objects: overall stats, per-image series (both orientations), logistic slope and halfway point
    objects = []
    for obj, g in df.groupby("object"):
        b, se = logit_fit(g[["occ"]].values / 10, g.is_correct.values)
        half = (math.log(HALFWAY / (1 - HALFWAY)) - b[0]) / b[1] * 10 if b[1] < 0 else None
        st = group_stats(g.assign(all="all"), "all")[0]
        rot = None
        if g.rotated.nunique() == 2:
            per = g.groupby(["participant", "orientation"]).is_correct.mean().unstack().dropna()
            rot = {**factor_effect(g, "orientation", "rotated 180°", controls=("participant",)),
                   "people": len(per),
                   "wilcoxon_p": float(stats.wilcoxon(per["original"], per["rotated 180°"]).pvalue) if len(per) >= 5 and (per["original"] != per["rotated 180°"]).any() else None,
                   "rows": group_stats(g, "orientation", ["original", "rotated 180°"])}
        objects.append({"object": obj, "category": CATEGORY[obj], **st, "b10": float(b[1]), "p": wald_p(b[1], se[1]),
                        "half_occ": half, "b0": float(b[0]), "rotation": rot,
                        "images": [image_row(gi) for _, gi in g.groupby("image_id")]})
    out["objects"] = sorted(objects, key=lambda o: -o["acc"])
    out["category"] = comparison(df, "category", "Category", order=CAT_ORDER)

    # confusion matrices per category (row = shown object, column = answer)
    conf = []
    for cat in CAT_ORDER:
        g = df[df.category == cat]
        names = sorted(g.correct_answer.unique())
        m = pd.crosstab(g.correct_answer, g.chosen_answer).reindex(index=names, columns=names, fill_value=0)
        conf.append({"category": cat, "names": names, "counts": m.values.tolist()})
    out["confusion"] = conf

    # factors (same comparison format as analyze.py) + occlusion-controlled effects
    out["device"] = comparison(df, "device", "Device", order=DEVICE_ORDER, within=False)
    out["zoom"] = comparison(df, "zoom", "Zoom", order=[1, 2], labels={"1": "1× (whole image)", "2": "2× (zoomed in)"})
    out["zoom"]["model"] = factor_effect(df, "zoom", 2)
    out["age"] = comparison(df, "age_group", "Age group", order=AGE_ORDER, within=False)
    out["language"] = comparison(df, "language", "Language", order=["cs", "en"], labels={"cs": "Czech", "en": "English"}, within=False)
    out["orientation"] = comparison(df[df.object.isin([o["object"] for o in objects if o["rotation"]])], "orientation",
                                    "Orientation (objects with both)", order=["original", "rotated 180°"])
    sized = df[df.shown_w.notna()]
    out["size"] = comparison(sized, "size_bin", "Displayed image width", order=SIZE_LABELS, within=False)
    b, se = logit_fit(np.column_stack([sized.occ / 10, sized.shown_w / 100, dummies(sized, ["object"])]), sized.is_correct.values)
    out["size"]["model"] = {"or100": math.exp(b[2]), "lo": math.exp(b[2] - 1.96 * se[2]), "hi": math.exp(b[2] + 1.96 * se[2]), "p": wald_p(b[2], se[2])}
    out["size"]["range"] = [float(sized.shown_w.min()), float(sized.shown_w.max())]

    # learning (all trials, and without the first WARMUP trials of each block)
    out["warmup"] = WARMUP
    out["learning"] = learning(df)
    out["learning_nowarm"] = learning(df[df.pib > WARMUP])
    out["block_pos"] = block_position(df)
    out["zoom_device"] = zoom_by_device(df)
    out["speed"] = speed_accuracy(df)
    out["strategy"] = speed_strategy(df)
    out["rt_rules"] = rt_sensitivity(df)
    out["parts"] = part_importance(df, constrained=True)
    out["parts_free"] = part_importance(df, constrained=False)
    out["parts_combined"] = part_combined(df)
    out["power"] = power_analysis(df)
    out["heat"] = heat_raw(df)
    ok = df[df.rt_ok]

    # reaction time in detail
    res = {"trials": [{"rt": int(r.reaction_time_ms), "correct": int(r.is_correct)} for r in ok.itertuples()]}
    res["result"] = comparison(df, "result", "Correct vs wrong answers", order=["correct", "wrong"])
    res["people"] = sorted([{"id": pid, "device": g.device.iloc[0], "n": len(g), "rt": float(g.reaction_time_ms.median()),
                             "rt_q1": float(g.reaction_time_ms.quantile(.25)), "rt_q3": float(g.reaction_time_ms.quantile(.75)),
                             "acc": float(df[df.participant == pid].is_correct.mean())} for pid, g in ok.groupby("participant")],
                           key=lambda p: p["rt"])
    conds = []

    def add(group, frame, col, order, labels=None):
        for r in group_stats(frame, col, order):
            conds.append({"group": group, **r, "level": (labels or {}).get(r["level"], r["level"])})
    add("Occlusion %", df, "occ_bin", BIN_LABELS)
    add("Orientation", df[df.object.isin([o["object"] for o in objects if o["rotation"]])], "orientation", ["original", "rotated 180°"])
    add("Category", df, "category", CAT_ORDER)
    add("Zoom", df, "zoom", [1, 2], {"1": "1×", "2": "2×"})
    add("Device", df, "device", DEVICE_ORDER)
    add("Result", df, "result", ["correct", "wrong"])
    third = pd.cut(df.trial_order / df.n_trials, [0, 1 / 3, 2 / 3, 1], labels=["first third", "middle third", "last third"]).astype(str)
    add("Test position", df.assign(third=third), "third", ["first third", "middle third", "last third"])
    res["conditions"] = conds
    per_img = df.groupby("image_id").agg(acc=("is_correct", "mean"), object=("object", "first"))
    per_img["rt"] = ok.groupby("image_id").reaction_time_ms.median()
    per_img = per_img.dropna()
    res["sa_rho"], res["sa_rho_p"] = [float(x) for x in stats.spearmanr(per_img.acc, per_img.rt)]
    res["sa"] = [{"image": i, "object": r.object, "acc": float(r.acc), "rt": float(r.rt)} for i, r in per_img.iterrows()]
    res["occ_rho"], res["occ_rho_p"] = [float(x) for x in stats.spearmanr(ok.occ, ok.rel)]
    out["rt"] = res
    return out


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not math.isfinite(o) else round(float(o), 5)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def publish(data):
    """Copy of the report data that is safe to put online: anonymous participant labels, no screen sizes,
    image paths that work inside docs/."""
    ids = [p["pid"] for p in sorted(data["people"], key=lambda p: p["pid"])]
    label = {pid: f"P{i + 1:02d}" for i, pid in enumerate(ids)}
    text = json.dumps(data, ensure_ascii=False)
    for pid, lab in label.items():
        text = text.replace(f'"{pid}"', f'"{lab}"')
    pub = json.loads(text)
    for p in pub["people"]:
        p.pop("screen", None)
    for o in pub["objects"]:
        for im in o["images"]:
            im["src"] = f"../images/{im['image']}.webp"
    pub["public"] = True
    return pub


def main():
    global RT_LIMIT_MS
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(HERE / "results_v2.csv"))
    ap.add_argument("--out", default="report_v2.html")
    ap.add_argument("--keep-all", action="store_true", help="do not exclude anyone (short or chance-level)")
    ap.add_argument("--no-publish", action="store_true", help="do not write the public copy to docs/results/")
    ap.add_argument("--rt-limit", type=int, default=RT_LIMIT_MS, help="leave answers slower than this (ms) out of RT statistics")
    ap.add_argument("--print", action="store_true", help="print the numbers instead of writing the report")
    args = ap.parse_args()
    RT_LIMIT_MS = args.rt_limit
    data = clean(build(load(args.csv), args.keep_all))
    if args.print:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return
    if not (HERE / PLOTLY_FILE).exists():
        urllib.request.urlretrieve(PLOTLY_URL, HERE / PLOTLY_FILE)
    template = (HERE / "report_v2_template.html").read_text(encoding="utf-8")

    def write(path, d):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(template.replace("/*__DATA__*/null", json.dumps(d, ensure_ascii=False)), encoding="utf-8")
        print("wrote", path, f"({path.stat().st_size // 1024} kB)")
    write(HERE / args.out, {**data, "public": False})
    if not args.no_publish:
        # Public copy for GitHub Pages (linked from the experiment's end screen): images from docs/images,
        # participant IDs replaced by P01, P02, ... and screen sizes dropped.
        pub = publish(data)
        write(PUBLIC_DIR / "index.html", pub)
        shutil.copyfile(HERE / PLOTLY_FILE, PUBLIC_DIR / PLOTLY_FILE)
        print("public copy -> docs/results/ ; to put it online:  git add docs/results && git commit -m \"Update results\" && git push")

if __name__ == "__main__":
    main()
