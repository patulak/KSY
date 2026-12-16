"""Which AI test conditions are done and which are missing -> ai_detection/COVERAGE.md.

The full design (182 images of the human test):

  language models   model x priming (none / training / images) x thinking (off / on) x zoom (1 / 2),
                    each cell = 182 images x 4 answer orders = 728 trials
  local models      model x view (full / crop) x priming x zoom, each cell = 182 trials (deterministic)

Every cell gets its done count and, if not complete, the exact command that runs the rest. Results of all
people are counted together (results/<backend>_<model>.csv and every results/<backend>_<model>__<tag>.csv).

Usage (repo root, RPZ venv):   python ai_detection/coverage.py
"""

import csv
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
OUT = HERE / "COVERAGE.md"
sys.path.insert(0, str(HERE))
from run_ai import build_trials  # noqa: E402

SERIES = {t["image_id"] for t in build_trials({"zoom": [1], "reference": ["none"], "thinking": ["off"], "rotation": [0]}, 1)}
N_IMAGES = len(SERIES)
LLM_CELL = N_IMAGES * 4

# Language models always listed (others appear automatically once someone runs them): (backend, --model value)
LLMS = [("claude", "sonnet"), ("gemini", "gemini-3.5-flash-lite")]
PRIMING = [("none", "names only"), ("training", "names + 4 training photos per object (what people see)"),
           ("both", "names + training photos + one photo of the exact test model per object (what people know once "
                    "every object of the block has appeared in the test; compared only with those answers of people)"),
           ("images", "one photo of the exact test model only. DO NOT RUN: people always also saw the training photos")]
LOCAL = [("clip", "clip-ViT-L-14"), ("siglip2", "siglip2-so400m-384"), ("dinov3", "dinov3-vitl16")]


def read(paths):
    rows = []
    for p in paths:
        with p.open(encoding="utf-8", newline="") as f:
            rows += [r for r in csv.DictReader(f) if r["image_id"] in SERIES]
    return rows


def bar(done, total, width=10):
    k = round(width * done / total) if total else 0
    return "█" * k + "░" * (width - k)


def llm_section(lines):
    files = defaultdict(list)
    for p in sorted(RESULTS.glob("*.csv")):
        m = re.match(r"(claude|gemini)_(.+?)(__.+)?$", p.stem)
        if m:
            files[(m.group(1), m.group(2))].append(p)
    models = [(b, re.sub(r"[^A-Za-z0-9.-]+", "-", m)) for b, m in LLMS]
    models += [k for k in files if k not in models]
    lines += ["## Language models", "",
              f"One cell = {N_IMAGES} images × 4 answer orders = {LLM_CELL} trials. "
              "Run the command in the last column to fill a cell; add `--limit N` for a smaller batch.", ""]
    for backend, model in models:
        rows = read(files.get((backend, model), []))
        tags = sorted({p.stem.split("__", 1)[1] for p in files.get((backend, model), []) if "__" in p.stem})
        keys = {(r["reference"], r["thinking"], r["zoom"]): set() for r in rows}
        for r in rows:
            keys[(r["reference"], r["thinking"], r["zoom"])].add((r["image_id"], r["rotation"], r["repeat"]))
        total = sum(len(v) for v in keys.values())
        lines += [f"### {backend} / {model}", "",
                  f"{total:,} answers" + (f" · files by: {', '.join(tags)}" if tags else ""), "",
                  "| Priming | Thinking | Zoom | Done | of 728 | Images | Command for the rest |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for ref, _ in PRIMING:
            for think in ("off", "on"):
                for zoom in ("1", "2"):
                    done = keys.get((ref, think, zoom), set())
                    n = len({k for k in done if k[2] == "0"})
                    imgs = len({k[0] for k in done})
                    cmd = ("**do not run** (use `both` instead)" if ref == "images" else
                           "complete" if n >= LLM_CELL else
                           f"`python ai_detection/run_ai.py {backend} --model {model} --reference {ref} "
                           f"--thinking {think} --zoom {zoom} --tag YOURNAME`")
                    lines.append(f"| {ref} | {think} | {zoom}× | {bar(n, LLM_CELL)} {100 * n / LLM_CELL:.0f} % | "
                                 f"{n} | {imgs} | {cmd} |")
        lines.append("")


def local_section(lines):
    lines += ["## Local vision models", "",
              f"Deterministic: one answer per image, so a cell = {N_IMAGES} trials. "
              "A whole model runs in a few minutes on a GPU (`python ai_detection/run_local.py --models <key>`).", "",
              "| Model | View | Zoom | names only | training photos | exact model photo |",
              "| --- | --- | --- | --- | --- | --- |"]
    for key, label in LOCAL:
        for view in ("full", "crop"):
            path = RESULTS / f"local_{label}-{view}.csv"
            rows = read([path]) if path.exists() else []
            c = Counter((r["reference"], r["zoom"]) for r in rows)
            for zoom in ("1", "2"):
                cells = []
                for ref, _ in PRIMING:
                    if key == "dinov3" and ref == "none":
                        cells.append("no text input")
                    else:
                        n = c.get((ref, zoom), 0)
                        cells.append("done" if n >= N_IMAGES else f"{n} / {N_IMAGES}")
                lines.append(f"| {key} | {view} | {zoom}× | " + " | ".join(cells) + " |")
    lines.append("")


def main() -> None:
    lines = ["# AI test coverage", "",
             f"Generated {datetime.now():%Y-%m-%d %H:%M} by `python ai_detection/coverage.py` from `ai_detection/results/`. "
             "Re-run it after a test run to update this page.", "",
             "Priming: " + "; ".join(f"**{k}** = {v}" for k, v in PRIMING) + ". "
             "Thinking: **off** = as little as the model allows, **on** = high effort. "
             "Zoom: **2×** = the centre crop people see when the page zooms in.", "",
             "> **Do not run `--reference images`** (exact model photo alone): people always also see the training photos. "
             "To give the AI the exact models, use `--reference both`; it is compared with people who have already seen all four "
             "objects of the block.", ""]
    llm_section(lines)
    local_section(lines)
    lines += ["## How to run tests", "", "See `ai_detection/README.md`.", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
