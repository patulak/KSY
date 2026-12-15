# AI test coverage

Generated 2026-12-15 18:49 by `python ai_detection/coverage.py` from `ai_detection/results/`. Re-run it after a test run to update this page.

Priming: **none** = names only; **training** = names + 4 training photos per object (what people see); **images** = one photo of the exact test model. DO NOT RUN: people never get this, so it is not comparable. Thinking: **off** = as little as the model allows, **on** = high effort. Zoom: **2×** = the centre crop people see when the page zooms in.

> **Do not run `--reference images`.** It shows the model a photo of the exact object used in the test, which people never see. Its existing answers are kept only as an upper bound.

## Language models

One cell = 182 images × 4 answer orders = 728 trials. Run the command in the last column to fill a cell; add `--limit N` for a smaller batch.

### claude / sonnet

2,494 answers

| Priming | Thinking | Zoom | Done | of 728 | Images | Command for the rest |
| --- | --- | --- | --- | --- | --- | --- |
| none | off | 1× | ████░░░░░░ 36 % | 264 | 66 | `python ai_detection/run_ai.py claude --model sonnet --reference none --thinking off --zoom 1 --tag YOURNAME` |
| none | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference none --thinking off --zoom 2 --tag YOURNAME` |
| none | on | 1× | █████████░ 87 % | 633 | 182 | `python ai_detection/run_ai.py claude --model sonnet --reference none --thinking on --zoom 1 --tag YOURNAME` |
| none | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference none --thinking on --zoom 2 --tag YOURNAME` |
| training | off | 1× | ██░░░░░░░░ 22 % | 159 | 77 | `python ai_detection/run_ai.py claude --model sonnet --reference training --thinking off --zoom 1 --tag YOURNAME` |
| training | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference training --thinking off --zoom 2 --tag YOURNAME` |
| training | on | 1× | ██████░░░░ 61 % | 441 | 151 | `python ai_detection/run_ai.py claude --model sonnet --reference training --thinking on --zoom 1 --tag YOURNAME` |
| training | on | 2× | █░░░░░░░░░ 11 % | 80 | 67 | `python ai_detection/run_ai.py claude --model sonnet --reference training --thinking on --zoom 2 --tag YOURNAME` |
| images | off | 1× | ████░░░░░░ 36 % | 264 | 66 | **do not run** (exact model photo, not comparable to people) |
| images | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (exact model photo, not comparable to people) |
| images | on | 1× | █████████░ 90 % | 653 | 182 | **do not run** (exact model photo, not comparable to people) |
| images | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (exact model photo, not comparable to people) |

### gemini / gemini-3.5-flash-lite

2,569 answers · files by: key2

| Priming | Thinking | Zoom | Done | of 728 | Images | Command for the rest |
| --- | --- | --- | --- | --- | --- | --- |
| none | off | 1× | █████░░░░░ 54 % | 393 | 154 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking off --zoom 1 --tag YOURNAME` |
| none | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking off --zoom 2 --tag YOURNAME` |
| none | on | 1× | ██████░░░░ 55 % | 402 | 168 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking on --zoom 1 --tag YOURNAME` |
| none | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking on --zoom 2 --tag YOURNAME` |
| training | off | 1× | █████████░ 86 % | 626 | 182 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking off --zoom 1 --tag YOURNAME` |
| training | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking off --zoom 2 --tag YOURNAME` |
| training | on | 1× | █████████░ 88 % | 642 | 182 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking on --zoom 1 --tag YOURNAME` |
| training | on | 2× | ░░░░░░░░░░ 1 % | 9 | 8 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking on --zoom 2 --tag YOURNAME` |
| images | off | 1× | ███░░░░░░░ 35 % | 252 | 66 | **do not run** (exact model photo, not comparable to people) |
| images | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (exact model photo, not comparable to people) |
| images | on | 1× | ███░░░░░░░ 34 % | 245 | 145 | **do not run** (exact model photo, not comparable to people) |
| images | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (exact model photo, not comparable to people) |

## Local vision models

Deterministic: one answer per image, so a cell = 182 trials. A whole model runs in a few minutes on a GPU (`python ai_detection/run_local.py --models <key>`).

| Model | View | Zoom | names only | training photos | exact model photo |
| --- | --- | --- | --- | --- | --- |
| clip | full | 1× | done | done | done |
| clip | full | 2× | done | done | done |
| clip | crop | 1× | done | done | done |
| clip | crop | 2× | done | done | done |
| siglip2 | full | 1× | done | done | done |
| siglip2 | full | 2× | done | done | done |
| siglip2 | crop | 1× | done | done | done |
| siglip2 | crop | 2× | done | done | done |
| dinov3 | full | 1× | no text input | done | done |
| dinov3 | full | 2× | no text input | done | done |
| dinov3 | crop | 1× | no text input | done | done |
| dinov3 | crop | 2× | no text input | done | done |

## How to run tests

See `ai_detection/README.md`.
