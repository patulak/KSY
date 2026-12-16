# AI test coverage

Generated 2026-12-16 14:44 by `python ai_detection/coverage.py` from `ai_detection/results/`. Re-run it after a test run to update this page.

Priming: **none** = names only; **training** = names + 4 training photos per object (what people see); **both** = names + training photos + one photo of the exact test model per object (what people know once every object of the block has appeared in the test; compared only with those answers of people); **images** = one photo of the exact test model only. DO NOT RUN: people always also saw the training photos. Thinking: **off** = as little as the model allows, **on** = high effort. Zoom: **2×** = the centre crop people see when the page zooms in.

> **Do not run `--reference images`** (exact model photo alone): people always also see the training photos. To give the AI the exact models, use `--reference both`; it is compared with people who have already seen all four objects of the block.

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
| both | off | 1× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference both --thinking off --zoom 1 --tag YOURNAME` |
| both | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference both --thinking off --zoom 2 --tag YOURNAME` |
| both | on | 1× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference both --thinking on --zoom 1 --tag YOURNAME` |
| both | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py claude --model sonnet --reference both --thinking on --zoom 2 --tag YOURNAME` |
| images | off | 1× | ████░░░░░░ 36 % | 264 | 66 | **do not run** (use `both` instead) |
| images | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (use `both` instead) |
| images | on | 1× | █████████░ 90 % | 653 | 182 | **do not run** (use `both` instead) |
| images | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (use `both` instead) |

### gemini / gemini-3.5-flash-lite

2,976 answers · files by: key2, patrik

| Priming | Thinking | Zoom | Done | of 728 | Images | Command for the rest |
| --- | --- | --- | --- | --- | --- | --- |
| none | off | 1× | ██████░░░░ 64 % | 463 | 170 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking off --zoom 1 --tag YOURNAME` |
| none | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking off --zoom 2 --tag YOURNAME` |
| none | on | 1× | ██████░░░░ 64 % | 464 | 174 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking on --zoom 1 --tag YOURNAME` |
| none | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference none --thinking on --zoom 2 --tag YOURNAME` |
| training | off | 1× | ██████████ 97 % | 707 | 182 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking off --zoom 1 --tag YOURNAME` |
| training | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking off --zoom 2 --tag YOURNAME` |
| training | on | 1× | ██████████ 98 % | 711 | 182 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking on --zoom 1 --tag YOURNAME` |
| training | on | 2× | ██░░░░░░░░ 18 % | 134 | 104 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference training --thinking on --zoom 2 --tag YOURNAME` |
| both | off | 1× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference both --thinking off --zoom 1 --tag YOURNAME` |
| both | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference both --thinking off --zoom 2 --tag YOURNAME` |
| both | on | 1× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference both --thinking on --zoom 1 --tag YOURNAME` |
| both | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | `python ai_detection/run_ai.py gemini --model gemini-3.5-flash-lite --reference both --thinking on --zoom 2 --tag YOURNAME` |
| images | off | 1× | ███░░░░░░░ 35 % | 252 | 66 | **do not run** (use `both` instead) |
| images | off | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (use `both` instead) |
| images | on | 1× | ███░░░░░░░ 34 % | 245 | 145 | **do not run** (use `both` instead) |
| images | on | 2× | ░░░░░░░░░░ 0 % | 0 | 0 | **do not run** (use `both` instead) |

## Local vision models

Deterministic: one answer per image, so a cell = 182 trials. A whole model runs in a few minutes on a GPU (`python ai_detection/run_local.py --models <key>`).

| Model | View | Zoom | names only | training photos | exact model photo |
| --- | --- | --- | --- | --- | --- |
| clip | full | 1× | done | done | done | done |
| clip | full | 2× | done | done | done | done |
| clip | crop | 1× | done | done | done | done |
| clip | crop | 2× | done | done | done | done |
| siglip2 | full | 1× | done | done | done | done |
| siglip2 | full | 2× | done | done | done | done |
| siglip2 | crop | 1× | done | done | done | done |
| siglip2 | crop | 2× | done | done | done | done |
| dinov3 | full | 1× | no text input | done | done | done |
| dinov3 | full | 2× | no text input | done | done | done |
| dinov3 | crop | 1× | no text input | done | done | done |
| dinov3 | crop | 2× | no text input | done | done | done |

## How to run tests

See `ai_detection/README.md`.
