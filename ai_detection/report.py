"""AI vs people on the occlusion test -> ai_detection/report_ai.html (in the repo, not on the results website).

Reads every result file in ai_detection/results/ (all --tag shards of a model count together) and the human
answers in analysis/results_v2.csv (same participant filter as the human report). Priming with the exact test
model ("images" alone, or "both" = training photos + exact model) is compared only with people's answers given
after they had seen all four objects of that block at least once in the test ("Seen the exact models").

Usage (repo root, RPZ venv):   python ai_detection/report.py
"""

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import binomtest, spearmanr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
OUT = HERE / "report_ai.html"
TEMPLATE = HERE / "report_template.html"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "analysis"))
import analyze_v2 as A  # noqa: E402

NAMES = {"Kladivo": "hammer", "Šroubovák": "screwdriver", "Kleště": "pliers", "Klíč na matice": "wrench",
         "Lžička": "spoon", "Stěrka": "spatula", "Metla": "whisk", "Kleštičky": "tongs",
         "Pero": "pen", "Fix": "marker", "Tužka": "pencil", "Pravítko": "ruler"}
GROUP = {"hammer": "tools", "screwdriver": "tools", "pliers": "tools", "wrench": "tools",
         "spoon": "kitchen", "spatula": "kitchen", "whisk": "kitchen", "tongs": "kitchen",
         "pen": "writing", "marker": "writing", "pencil": "writing", "ruler": "writing"}
CATEGORIES = {"tools": ["hammer", "screwdriver", "pliers", "wrench"], "kitchen": ["spoon", "spatula", "whisk", "tongs"],
              "writing": ["pen", "marker", "pencil", "ruler"]}
LLM_LABEL = {"claude_sonnet": "Claude Sonnet", "gemini_gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite"}
FAIR = ["none", "training"]
BINS, BIN_LABELS = [0, 30, 50, 70, 101], ["under 30 %", "30–50 %", "50–70 %", "70 % and more"]


def humans() -> pd.DataFrame:
    df = A.load(ROOT / "analysis" / "results_v2.csv")
    people = A.participants(df)
    df = df[df.participant.isin(people.loc[~people.excluded, "participant"])].copy()
    df["chosen"] = df.chosen_answer.map(NAMES)
    # experience within a block: has this object / have all four objects already appeared in an earlier trial?
    df = df.sort_values(["participant", "trial_order"])
    df["seen_target"] = df.groupby(["participant", "block", "object"]).cumcount() > 0
    df["n_seen"] = df.groupby(["participant", "block"]).object.transform(lambda o: [len(set(o.iloc[:i])) for i in range(len(o))])
    df["seen_all"] = df.n_seen == 4
    return df


def load_llms(series: set) -> dict:
    groups = {}
    for p in sorted(RESULTS.glob("*.csv")):
        if re.match(r"(claude|gemini)_", p.stem):
            groups.setdefault(p.stem.split("__")[0], []).append(p)
    out = {}
    for base, paths in groups.items():
        d = pd.concat([pd.read_csv(x) for x in paths], ignore_index=True)
        d = d[d.image_id.isin(series)].copy()
        d["object"] = d.image_id.str.extract(r"book_(\w+)_s", expand=False)
        d["chosen"] = d.chosen_answer.map(NAMES)
        d["zoom"] = d.zoom.astype(int)
        d = d.drop_duplicates(["image_id", "zoom", "reference", "thinking", "rotation", "repeat"])  # same trial run by two people
        out[LLM_LABEL.get(base, base)] = d
    return out


def sign_test(p: pd.DataFrame, a, b) -> dict:
    wa, wb = int((p[a] > p[b]).sum()), int((p[b] > p[a]).sum())
    return {"n": len(p), "acc_a": float(p[a].mean()), "acc_b": float(p[b].mean()), "only_a": wa, "only_b": wb,
            "p": float(binomtest(wa, wa + wb).pvalue) if wa + wb else None}


def paired(d: pd.DataFrame, col: str, a, b, match: list) -> dict | None:
    d = d.copy()
    d["k"] = d[match].astype(str).agg("|".join, axis=1)
    p = d.pivot_table(index="k", columns=col, values="is_correct", aggfunc="mean")
    if a not in p or b not in p:
        return None
    p = p.dropna(subset=[a, b])
    if len(p) < 10:
        return None
    res = sign_test(p, a, b)
    p["grp"] = p.index.str.extract(r"book_(\w+)_s", expand=False).map(GROUP).values
    res["groups"] = [{"group": g, **sign_test(x, a, b)} for g, x in p.groupby("grp") if len(x) >= 10]
    return res


def human_on(H1: pd.DataFrame, d: pd.DataFrame) -> float:
    """People's accuracy on the same image mix (weighted by how often each image occurs in the AI rows)."""
    w = d.image_id.value_counts()
    hi = H1.groupby("image_id").is_correct.mean().reindex(w.index)
    return float((hi * w).sum() / w[hi.notna()].sum())


def build() -> dict:
    H = humans()
    series = set(H.image_id)
    H1 = H[H.zoom == 1]
    L = load_llms(series)
    occ = H.drop_duplicates("image_id").set_index("image_id").occ
    data = {"generated": f"{datetime.now():%Y-%m-%d %H:%M}",
            "people": {"n": int(H.participant.nunique()), "answers": len(H), "acc": float(H.is_correct.mean()),
                       "last": str(H.received_at.max())[:10]},
            "models": list(L)}

    # coverage of the full design
    cov = []
    for m, d in L.items():
        for ref in ["none", "training", "both", "images"]:
            for think in ["off", "on"]:
                for zoom in [1, 2]:
                    x = d[(d.reference == ref) & (d.thinking == think) & (d.zoom == zoom) & (d.repeat == 0)]
                    cov.append({"model": m, "ref": ref, "think": think, "zoom": zoom,
                                "done": int(x.drop_duplicates(["image_id", "rotation"]).shape[0]),
                                "images": int(x.image_id.nunique())})
    data["coverage"] = {"cell": len(series) * 4, "rows": cov}
    data["answers"] = {m: int(len(d)) for m, d in L.items()}

    # accuracy vs people (1x zoom, thinking pooled)
    acc = []
    for m, d in L.items():
        for ref, lab in [("none", "names only"), ("training", "training photos")]:
            x = d[(d.reference == ref) & (d.zoom == 1)]
            if len(x):
                acc.append({"label": f"{m} · {lab}", "kind": "llm", "ai": float(x.is_correct.mean()),
                            "human": human_on(H1, x), "n": len(x)})
    local = []
    for key, label in [("SigLIP 2", "siglip2-so400m-384"), ("CLIP ViT-L/14", "clip-ViT-L-14"), ("DINOv3", "dinov3-vitl16")]:
        for view, vlab in [("crop", "book crop"), ("full", "whole photo")]:
            p = RESULTS / f"local_{label}-{view}.csv"
            if not p.exists():
                continue
            x = pd.read_csv(p)
            x = x[x.image_id.isin(series)]
            row = {"model": key, "view": vlab}
            for ref in ["none", "training"]:
                for zoom in [1, 2]:
                    y = x[(x.reference == ref) & (x.zoom == zoom)]
                    row[f"{ref}_{zoom}"] = float(y.is_correct.mean()) if len(y) else None
            local.append(row)
            y = x[(x.zoom == 1) & x.reference.isin(FAIR)]
            if len(y):
                best = max(FAIR, key=lambda r: y[y.reference == r].is_correct.mean() if (y.reference == r).any() else -1)
                z = y[y.reference == best]
                acc.append({"label": f"{key}, {vlab} · {'names only' if best == 'none' else 'training photos'}",
                            "kind": "local", "ai": float(z.is_correct.mean()), "human": human_on(H1, z), "n": len(z)})
    data["accuracy"], data["local"] = acc, local

    # seen the exact models: people before / after all four objects of the block appeared once, vs AI primings
    first, seen = H1[~H1.seen_target], H1[H1.seen_all]
    pp = H.groupby(["participant", "seen_all"]).is_correct.mean().unstack().dropna()
    X = np.column_stack([H.seen_all, H.pib, H.occ / 10, A.dummies(H, ["object", "participant"])]).astype(float)
    b, se = A.logit_fit(X, H.is_correct.values)
    Xn = np.column_stack([H.seen_all, H.occ / 10, A.dummies(H, ["object", "participant"])]).astype(float)
    bn, sen = A.logit_fit(Xn, H.is_correct.values)
    exp = {"people": {"first": float(H[~H.seen_target].is_correct.mean()), "n_first": int((~H.seen_target).sum()),
                      "seen": float(H[H.seen_all].is_correct.mean()), "n_seen": int(H.seen_all.sum()),
                      "between": float(H[H.seen_target & ~H.seen_all].is_correct.mean()), "n_between": int((H.seen_target & ~H.seen_all).sum()),
                      "pib_first": float(H[~H.seen_target].pib.median()), "pib_seen": float(H[H.seen_all].pib.median()),
                      "pp_before": float(pp[False].median()), "pp_after": float(pp[True].median()), "pp_n": len(pp),
                      "pp_up": int((pp[True] > pp[False]).sum()), "pp_down": int((pp[True] < pp[False]).sum()),
                      "pp_p": float(stats.wilcoxon(pp[True], pp[False]).pvalue),
                      "or_seen": float(np.exp(bn[1])), "p_seen": float(A.wald_p(bn[1], sen[1])),
                      "or_seen_pos": float(np.exp(b[1])), "p_seen_pos": float(A.wald_p(b[1], se[1])),
                      "or_pos": float(np.exp(b[2])), "p_pos": float(A.wald_p(b[2], se[2]))},
           "rows": []}
    for m, d in L.items():
        for ref, lab, ppl, plab in [("training", "training photos", first, "people, first time they see that object"),
                                    ("both", "training photos + exact models", seen, "people who have seen all four"),
                                    ("images", "exact models only", seen, "people who have seen all four")]:
            x = d[(d.reference == ref) & (d.zoom == 1)]
            if len(x) >= 20:
                exp["rows"].append({"label": f"{m} · {lab}", "kind": "llm", "ai": float(x.is_correct.mean()), "n": len(x),
                                    "human": human_on(ppl, x), "people": plab, "human_all": human_on(H1, x)})
    for key, label in [("SigLIP 2", "siglip2-so400m-384"), ("CLIP ViT-L/14", "clip-ViT-L-14"), ("DINOv3", "dinov3-vitl16")]:
        p_ = RESULTS / f"local_{label}-crop.csv"
        if p_.exists():
            x = pd.read_csv(p_)
            x = x[x.image_id.isin(series) & (x.zoom == 1)]
            for ref, lab, ppl, plab in [("training", "training photos", first, "people, first time they see that object"),
                                        ("both", "training photos + exact models", seen, "people who have seen all four")]:
                y = x[x.reference == ref]
                if len(y):
                    exp["rows"].append({"label": f"{key}, book crop · {lab}", "kind": "local", "ai": float(y.is_correct.mean()), "n": len(y),
                                        "human": human_on(ppl, y), "people": plab, "human_all": human_on(H1, y)})
    # paired: does adding the exact models help the AI? (both vs training, same image/rotation/thinking)
    exp["tests"] = []
    for m, d in L.items():
        r = paired(d[d.reference.isin(["training", "both"]) & (d.zoom == 1)], "reference", "both", "training", ["image_id", "rotation", "thinking"])
        if r:
            exp["tests"].append({"model": m, **r})
    data["experience"] = exp

    # answer-position bias: how often each letter is chosen, and accuracy by where the correct answer sits.
    # Every image is asked with the correct answer at A, B, C and D (rotations), so without bias each is 25 %.
    bias = []
    for m, d in L.items():
        x = d[d.chosen_letter.isin(list("ABCD"))]
        for (ref, think), g in [(("all", "all"), x), *x.groupby(["reference", "thinking"])]:
            if len(g) < 100:
                continue
            obs = g.chosen_letter.value_counts().reindex(list("ABCD"), fill_value=0)
            chi = stats.chisquare(obs)
            bias.append({"model": m, "reference": ref, "thinking": think, "n": len(g),
                         "chosen": (obs / obs.sum()).tolist(), "chi_p": float(chi.pvalue),
                         "acc_by_pos": [float(g[g.correct_letter == L_].is_correct.mean()) for L_ in "ABCD"],
                         "acc_p": float(stats.chi2_contingency(pd.crosstab(g.correct_letter, g.is_correct))[1]),
                         "errors_chosen": (g[g.is_correct == 0].chosen_letter.value_counts(normalize=True)
                                           .reindex(list("ABCD"), fill_value=0)).tolist()})
    data["position_bias"] = bias

    # occlusion curves
    def bins(df):
        g = df.groupby(pd.cut(df.occ, BINS, right=False, labels=BIN_LABELS), observed=False).is_correct
        return {"acc": [None if np.isnan(v) else float(v) for v in g.mean()], "n": [int(v) for v in g.size()]}
    occ_series = [{"name": "People", **bins(H)}]
    for m, d in L.items():
        x = d[d.reference.isin(FAIR) & (d.zoom == 1)].copy()
        x["occ"] = x.image_id.map(occ)
        occ_series.append({"name": m, **bins(x)})
    sp = RESULTS / "local_siglip2-so400m-384-crop.csv"
    if sp.exists():
        x = pd.read_csv(sp)
        x = x[(x.reference == "none") & x.image_id.isin(series)].copy()
        x["occ"] = x.image_id.map(occ)
        occ_series.append({"name": "SigLIP 2 (book crop)", **bins(x)})
    data["occlusion"] = {"bins": BIN_LABELS, "series": occ_series}

    # paired tests
    tests = []
    for m, d in L.items():
        f = d[d.reference.isin(FAIR)]
        for name, col, a, b, match, la, lb in [
            ("Training photos vs names only", "reference", "training", "none", ["image_id", "rotation", "thinking", "zoom"],
             "training photos", "names only"),
            ("Thinking on vs off", "thinking", "on", "off", ["image_id", "rotation", "reference", "zoom"], "thinking on", "thinking off"),
            ("2× zoom vs 1×", "zoom", 2, 1, ["image_id", "rotation", "reference", "thinking"], "2× zoom", "1× zoom")]:
            r = paired(f, col, a, b, match)
            if r:
                tests.append({"model": m, "test": name, "a": la, "b": lb, **r})
    zoom_h = H.copy()
    zoom_h["k"] = zoom_h.image_id
    data["tests"] = tests
    data["people_zoom"] = {str(z): float(g.is_correct.mean()) for z, g in H.groupby("zoom")}

    # per object
    objs = []
    hobj = H.groupby("object").is_correct.agg(["mean", "size"])
    for o in hobj.sort_values("mean", ascending=False).index:
        row = {"object": o, "group": GROUP[o], "People": float(hobj.loc[o, "mean"]), "n_People": int(hobj.loc[o, "size"])}
        for m, d in L.items():
            x = d[(d.object == o) & d.reference.isin(FAIR) & (d.zoom == 1)]
            row[m], row[f"n_{m}"] = (float(x.is_correct.mean()) if len(x) else None), len(x)
        objs.append(row)
    data["objects"] = objs

    # confusion matrices (share of answers), per category
    conf = {}
    for cat, items in CATEGORIES.items():
        conf[cat] = {"items": items}
        for who, df in [("People", H), *[(m, d[d.reference.isin(FAIR) & (d.zoom == 1)]) for m, d in L.items()]]:
            x = df[df.object.isin(items)]
            ct = pd.crosstab(x.object, x.chosen, normalize="index").reindex(index=items, columns=items).fillna(0)
            conf[cat][who] = ct.values.round(3).tolist()
    data["confusion"] = conf

    # per image
    himg = H1.groupby("image_id").is_correct.agg(["mean", "size"])
    imgs = []
    for img in sorted(series):
        row = {"image": img, "object": img.split("_")[1], "occ": float(occ[img]),
               "People": float(himg.loc[img, "mean"]) if img in himg.index else None,
               "n_People": int(himg.loc[img, "size"]) if img in himg.index else 0}
        for m, d in L.items():
            x = d[(d.image_id == img) & d.reference.isin(FAIR) & (d.zoom == 1)]
            row[m], row[f"n_{m}"] = (float(x.is_correct.mean()) if len(x) else None), len(x)
        imgs.append(row)
    data["images"] = imgs
    corr = []
    for m in L:
        x = [(r["People"], r[m]) for r in imgs if r["People"] is not None and r[m] is not None]
        if len(x) > 10:
            corr.append({"model": m, "images": len(x), "rho": float(spearmanr(*zip(*x)).statistic)})
    data["correlation"] = corr
    return data


def main() -> None:
    data = build()
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    plotly = ROOT / "analysis" / "plotly-2.35.2.min.js"
    if plotly.exists() and not (HERE / plotly.name).exists():
        shutil.copy(plotly, HERE / plotly.name)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} kB)")


if __name__ == "__main__":
    main()
