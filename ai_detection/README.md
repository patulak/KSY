# AI tests on the occlusion images

AI models answer the same 4-option question as people ("which object is partly hidden behind the book?") on the
same 182 grayscale images of the human web test. **What is done and what is missing: [COVERAGE.md](COVERAGE.md).**

## Files

| File | What it does |
| --- | --- |
| `run_ai.py` | Language models (Claude, Gemini) and the old CLIP run: asks the trials, appends each answer to a CSV |
| `run_local.py` | Local vision models (CLIP, SigLIP 2, DINOv3) on a GPU, a few minutes per model |
| `coverage.py` | Writes `COVERAGE.md`: every condition, how much is done, the command for the rest |
| `compare.py` | AI vs people on the same images -> `results/comparison.csv` |
| `report.py` | The AI analysis as a page: `report_ai.html` (charts, paired tests, confusions, coverage). Not on the results website; re-run after new results |
| `summarize.py` | Quick accuracy summary per result file |
| `results/` | One CSV per backend + model (+ one per person with `--tag`), one row per answer |

## Setup

1. Python with the packages from the repo (`pillow`, `pandas`, `scipy`, `scikit-learn`; `google-genai` for Gemini;
   `torch`, `open_clip_torch`, `timm`, `transformers` for the local models).
2. **Claude** runs through the Claude Code CLI on your own Claude login: `claude auth login` once. It uses your plan's
   usage limit; one trial with training photos is about 5,400 input tokens, ~4 s.
3. **Gemini** needs a free API key from https://aistudio.google.com in `api_keys/gemini.txt` (see
   `api_keys/readme.md`). The free tier allows **500 requests a day per model**, reset at midnight Pacific time
   (09:00 in Prague in winter). One trial with training photos is about 19,000 input tokens.

## Conditions

| Setting | Values | Flag |
| --- | --- | --- |
| Priming | `none` = item names only · `training` = names + the 4 training photos per object that people see · `both` = training photos + one photo of the exact test model per object, what people know once every object of the block has appeared in the test (compared only with those answers of people) · `images` = exact model photo alone: **do not run** (old answers kept for comparison) | `--reference` |
| Thinking | `off` = as little as the model allows · `on` = high effort | `--thinking` |
| Zoom | `1` = whole image · `2` = centre crop, as when the page zooms in | `--zoom` |
| Answer order | the 4 options rotated so the correct one is in every position once | `--rotations` (default all 4) |

> **Do not run `--reference images`.** The conditions with a people equivalent are `none`, `training` and `both`.

## Running a missing cell

Pick a row in [COVERAGE.md](COVERAGE.md) that is not complete and run its command from the repo root, with your
name as the tag:

```
python ai_detection/run_ai.py claude --model sonnet --reference training --thinking on --zoom 2 --tag anna --limit 100
```

- `--tag anna` writes to `results/claude_sonnet__anna.csv`. Answers in **every** file of that model count as done,
  so nobody repeats anyone's trials, and each person commits only their own file: no git conflicts.
- `--limit N` asks at most N new trials; stop any time with Ctrl+C. Running the same command again continues.
- `--images "book_hammer_s*"` restricts to some images; `--pair-with none/on` only asks trials that already have an
  answer in that condition (for paired comparisons; `training/on@1` pairs a 2x zoom run with 1x answers).
- `--dry-run` prints how many trials are left and the first prompt, without asking anything.

Afterwards:

```
python ai_detection/coverage.py      # update COVERAGE.md
git add ai_detection/results/*__anna.csv ai_detection/COVERAGE.md
git commit -m "AI tests: <what you ran>"
```

## A new model

`--model` takes any model the backend offers (for example `run_ai.py claude --model opus`); it gets its own result
file and shows up in `COVERAGE.md` automatically. A new local model is one line in `MODELS` in `run_local.py`.
