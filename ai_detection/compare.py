"""Compare every AI model / condition with the human results on the same images.

For each model x reference x thinking x zoom (rows of ai_detection/results/*.csv, series images only):
  acc            AI accuracy (chance 25 %)
  human          human accuracy on exactly the same images and zoom level (people used in analyze_v2.py)
  r_items        Spearman correlation between AI and human accuracy per image: does the AI find the same
                 images hard? (AI per-image value = mean correct over rotations/repeats, or p_correct for the
                 deterministic local models, which answer each image once)
  occ_OR         odds ratio of a correct answer per +10 % occlusion (logistic fit; humans: 0.78 controlled)
  occ50          occlusion % at which the fitted accuracy falls halfway between 100 % and chance
  bins           accuracy in occlusion bins 0-30 / 30-60 / 60-90 %

Usage:  python ai_detection/compare.py [--min-n 100]
Writes ai_detection/results/comparison.csv.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "ai_detection" / "results"
sys.path.insert(0, str(ROOT / "analysis"))
import analyze_v2 as A  # noqa: E402


def humans() -> pd.DataFrame:
    df = A.load(ROOT / "analysis" / "results_v2.csv")
    people = A.participants(df)
    return df[df.participant.isin(people.loc[~people.excluded, "participant"])]


def occ_fit(occ: np.ndarray, y: np.ndarray):
    if y.min() == y.max():
        return np.nan, np.nan
    m = LogisticRegression(penalty=None).fit(occ.reshape(-1, 1) / 10, y)
    b0, b1 = m.intercept_[0], m.coef_[0, 0]
    # halfway between 100 % and chance (62.5 %): logit(0.625) = 0.51
    occ50 = (np.log(0.625 / 0.375) - b0) / b1 * 10 if b1 < 0 else np.nan
    if not 0 <= occ50 <= 100:          # curve does not cross halfway inside the tested range
        occ50 = np.nan
    return float(np.exp(b1)), float(occ50)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--min-n", type=int, default=100, help="Skip conditions with fewer answers.")
    args = parser.parse_args()

    H = humans()
    h_img = {z: g.groupby("image_id").is_correct.mean() for z, g in H.groupby("zoom")}
    h_all = H.groupby("image_id").is_correct.mean()
    occ = H.drop_duplicates("image_id").set_index("image_id").occ

    rows = []
    ho, hy = H.occ.values, H.is_correct.values
    hOR, h50 = occ_fit(ho, hy)
    rows.append({"model": "HUMANS", "reference": "-", "thinking": "-", "zoom": "all", "n": len(H),
                 "images": H.image_id.nunique(), "acc": hy.mean(), "human": hy.mean(), "r_items": 1.0,
                 "occ_OR": hOR, "occ50": h50,
                 **{f"acc_{a}-{b}": hy[(ho >= a) & (ho < b)].mean() for a, b in ((0, 30), (30, 60), (60, 101))}})

    groups = {}                     # <backend>_<model>.csv + every <backend>_<model>__<tag>.csv = one model
    for path in sorted(RESULTS.glob("*.csv")):
        if path.name != "comparison.csv":
            groups.setdefault(path.stem.split("__")[0], []).append(path)
    for name, paths in groups.items():
        d = pd.concat([pd.read_csv(x) for x in paths], ignore_index=True)
        d = d[d.image_id.isin(occ.index)]
        if d.empty:
            continue
        d["occ"] = d.image_id.map(occ)
        for (ref, think, zoom), g in d.groupby(["reference", "thinking", "zoom"]):
            if len(g) < args.min_n:
                continue
            per = g.groupby("image_id").is_correct.mean()
            if g.groupby("image_id").size().max() == 1 and g.p_correct.notna().all():
                per = g.groupby("image_id").p_correct.mean()       # deterministic model: graded score
            hz = h_img.get(int(zoom), h_all)
            common = per.index.intersection(hz.index)
            r = spearmanr(per[common], hz[common]).statistic if len(common) > 10 else np.nan
            o, y = g.occ.values, g.is_correct.values.astype(int)
            OR, o50 = occ_fit(o, y)
            human = H[H.image_id.isin(g.image_id.unique()) & (H.zoom == int(zoom))].is_correct.mean()
            rows.append({"model": name, "reference": ref, "thinking": think, "zoom": zoom, "n": len(g),
                         "images": g.image_id.nunique(), "acc": y.mean(), "human": human, "r_items": r,
                         "occ_OR": OR, "occ50": o50,
                         **{f"acc_{a}-{b}": y[(o >= a) & (o < b)].mean() for a, b in ((0, 30), (30, 60), (60, 101))}})

    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "comparison.csv", index=False)
    show = out.copy()
    for c in ["acc", "human", "acc_0-30", "acc_30-60", "acc_60-101"]:
        show[c] = (show[c] * 100).round(0)
    show[["r_items", "occ_OR"]] = show[["r_items", "occ_OR"]].round(2)
    show["occ50"] = show.occ50.round(0)
    show["model"] = show.model.str.replace("local_", "").str.replace("gemini_gemini-", "gemini-")
    with pd.option_context("display.width", 220, "display.max_rows", 200):
        print(show.to_string(index=False))


if __name__ == "__main__":
    main()
