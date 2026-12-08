# Webpage Specifications

Living list of requirements for the experiment webpage. Update this file with every requested change.
Current state: **minimum viable product** for local testing.

## Requirements

### Content & flow
- [x] Opening the page picks a random seed and builds the image order + answer order from it (server-side).
- [x] Intro screen lets the participant choose the language (Čeština / English) before starting, and explains the task: images are shown briefly, choose which object was hidden, answer quickly and accurately, guess if unsure. All images preload while the participant reads it.
- [x] The intro shows the estimated test length as a range of minutes (e.g. "3–4 min"), computed from the participant's number of images and blocks: images × (exposure + `SECONDS_PER_ANSWER`) + blocks × `SECONDS_PER_TRAINING` (settings in `app.py`).
- [x] Intro screen also asks (both required, radio buttons) for the **age group** (`<20`, `20-29`, `30-49`, `50+`) and the **device** (`phone`, `tablet`, `computer`, `other`); the screen size in px is recorded automatically. All three are saved with every trial (`age_group`, `device`, `screen` columns). Lists: `AGE_GROUPS` / `DEVICES` in `app.py`, labels in `translations.py`.
- [x] Trials are grouped into **blocks, one per category** (4 objects each); block order and image order within a block are random per seed.
- [x] At most **30 images per block** per participant (`MAX_PER_BLOCK` in `app.py`). A bigger block gets a random subset (from the seed), spread evenly over its 4 objects (e.g. 49 writing-tool images -> 7 or 8 per object).
- [x] At most **60 images in total** per participant (`MAX_TOTAL` in `app.py`). If the blocks add up to more, the biggest block gives up one image at a time until the total fits, so blocks stay as even as possible; no block is dropped.
- [x] Before each block a training screen ("Skupina i / n") shows that block's 4 objects – unoccluded training image + name – in exactly the grid and order of the answer buttons that follow, so participants can learn the button positions.
- [x] Each image is shown for **1 s** (`EXPOSURE_MS`), then hidden; the 4 answer options appear.
- [x] Answer type (`ANSWER_MODE`): **`text` (current)** = every block answers with item names. `image` = answer with training images; `random` = per block, half text and half image, assignment random per participant. The training screen tells which type the block uses; the CSV `answer_mode` column records it per trial. Answers and training cards always use the same 2 × 2 grid (desktop and phone); the hidden test image gives up its space, so all answers fit on screen without scrolling.
- [x] 4 options (4AFC): the correct object + 3 other items from the **same category** of the item list (`ITEMS_FILE`, default `dataset_items.md`).
- [x] Answer positions stay fixed during a test: the answer order is shuffled once per participant (seed) and kept for every trial, from the training screen through the whole block.
- [x] Alternate item list `alternate_items.md` (repo root, same format): replaces items whose names get mixed up (e.g. Zvýrazňovač → Křída, because people call a highlighter "fix"). Switch with `ITEMS_FILE = "alternate_items.md"`.
- [x] The intro says what is stored (answers, answer times, age group, device type, screen size – no personal data, used only for the experiment) and that continuing means consent (`instr_data`).
- [x] End screen with a short summary (correct count, total time).
- [x] No participant ID input – an anonymous random ID is generated.

### Sequence generation
- [x] `generate_sequence.py` builds the sequence; the same seed always gives the same image and answer order.
- [x] The app calls it directly; the CLI can still export `sequences/seed_<seed>.json` (e.g. to give the AI the same trials).
- [x] Expanded dataset: 21 images of 16 objects in `renders/occlusion_database.json`. `dataset_items.md` (repo root) groups exactly these 16 objects into 4 categories of 4 (Psací potřeby, Nářadí, Kuchyňské náčiní, Úklid a zahrada), so every answer option is a real dataset object.
- [x] Series renders: 10 numbered renders each of marker, pen, pencil and ruler (`renders/<Object>-.../<Object>/0001..0010_compressed.png`) added to the database as `book_<object>_s01..s10`. Their `occlusion_percentage` and `key_parts_shown` are still `null` – fill in before analysis.
- [x] Series renders of 12 objects (writing tools, tools, kitchen; 182 images) in `renders/<Object>/00NN_compressed.webp`, in the database as `book_<object>_sNN`. All database entries point at the git-tracked `*_compressed.webp` renders. The database has 203 images (182 series + 21 single renders).
- [x] Series occlusion: `occlusion_percentage` = covered share from the frame number (10–90 %; frames 11+ rotated 180°, `rotated_180`), with per-object exceptions checked on the images (hammer, spatula, spoon) – see the database note.
- [x] `IMAGE_SET` in `app.py`: `"series"` (default) uses only the series renders, `"all"` also the single renders. With `"series"` the cleaning/garden category has no images, so the test has 3 blocks (20 images each with `MAX_TOTAL = 60`).
- [x] Database objects map to Czech item names in `OBJECT_NAMES` (`generate_sequence.py`).

### Measurement & storage
- [x] Reaction time is measured in the browser, from the moment the answers appear to the click (ms).
- [x] Total test time is measured.
- [x] Each answered trial is appended immediately to `results/<participant>.csv` on the server (partial data kept).
- CSV columns: `participant, seed, language, trial_order, block, image_id, occlusion_percentage, key_parts_shown, options, correct_answer, chosen_answer, is_correct, reaction_time_ms, exposure_ms, zoom, answer_mode, colors, timestamp, image_px, viewport, dpr`.
- `screen` = whole screen in CSS px (`screen.width x screen.height`, i.e. physical px ÷ display scaling). Per trial also: `image_px` = size of the shown test image in CSS px (before the 2× zoom), `viewport` = browser window in CSS px, `dpr` = `devicePixelRatio` (image in physical px = `image_px × dpr`). No mm: browsers don't know the physical size without a calibration step.
- Google Sheets (static version): answers go to `results_v2` / `test_v2` (`RESULTS_SHEET` / `TEST_SHEET` in `google_apps_script.gs`); the old `results` / `test` sheets (42-image version, no size columns) are kept untouched.
- Answers are always stored by their Czech item name (from `assets/items.md`), whatever language was shown.
- [x] Double-submits / back button cannot record the same trial twice.

### Display
- [x] Czech and English UI; all text and item names live in `translations.py`.
- [x] Zoom into the image centre is applied per trial: each trial gets a level from `ZOOM_LEVELS` (default 1× and 2×), balanced across trials, order random per seed. `[1]` disables it. The zoomed image is cropped to its frame; the level is in the CSV.
- [x] Works on desktop and mobile browsers (responsive layout, large touch targets).
- [x] No participant-controlled zoom – stimulus size should stay as constant as possible (KSY.pdf: constant viewing conditions).
- [x] Colour theme: dark grey base, white / light grey text, one blue accent colour.
- [x] Images are shown in **grayscale by default** (`IMAGE_COLORS = "gray"`; test images, training and answer images). `"color"` shows the originals.

### Settings and test mode
- [x] All experiment settings are constants at the top of `app.py`: `TEST_MODE`, `EXPOSURE_MS`, `NEXT_DELAY_S`, `ZOOM_LEVELS`, `ANSWER_MODE`, `IMAGE_COLORS`, `ITEMS_FILE`.
- [x] `TEST_MODE = True` turns on the test panel, countdowns and the Flask debugger; `False` turns them off (for real participants). Auto-reload is always on, so saving `app.py` applies changes to a running server.
- [x] Red panel at the top: language, colour theme (dark / light / contrast), desktop / phone view (390 px), zoom (random / 1× / 2×), answer type (random / text / image), images gray / colour (overrides `IMAGE_COLORS`), exposure time (ms) and next-image delay (s), restart; shows participant ID and seed.
- [x] Visible countdown of the image exposure; correct answer and image ID shown.
- [x] After answering, the right/wrong answer is highlighted and the next image comes after a countdown (`NEXT_DELAY_S`, changeable in the panel).
- [x] Results are saved as `results/test_<participant>.csv` so they don't mix with real data.

### Performance
- [x] Images are served as WebP, resized to max 1920 px wide (`convert_images.py` → `static/images/`).

### Training images
- [x] Training images for all 16 objects. `render_training.py` (Blender 5.x) opens each object's test scene (`book_*.blend`, list in `SCENES`), hides the book and zooms the scene camera onto the object by focal length + lens shift only – same pose, perspective, lighting and table as in the test, just unoccluded and larger.
- [x] Output `renders/training/<object>.png` → `static/images/training/<object>.webp` via `convert_images.py`.
- [x] Training screen shows up to 4 examples per item as a 2 × 2 box inside its card (`TRAINING_EXAMPLES` in `app.py`, `training_examples` in `docs/data.json`). Examples are read from `static/images/training/examples/<object>/*.webp` (from `renders/training/examples/<object>/*.png` via `convert_images.py`); an item without examples falls back to its single training image.
- [x] Examples are 4 **other models** of each item than the one in the test images, all **public domain (CC0)**: Poly Haven models (`assets/training_models/polyhaven/<id>/`, with `LICENSE.txt`) where they exist – screwdriver 4, pencil 3, hammer 3, pen 2, pliers 2, wrench 2, broom 2, bucket 1, shovel 1 – and our own procedural models (`training_models.py`, CC0) for the rest. Examples of one item must differ visibly: e.g. rulers = straight ruler, 45° set square, protractor, carpenter's L-square; spatulas = silicone scraper, offset palette knife, dough scraper, spoonula; spoons = teaspoon, children's spoon, measuring spoon, latte spoon; pencils include a flat carpenter's pencil; tongs = kitchen tongs with silicone heads, wooden toast tongs, salad tongs (spoon + fork head), BBQ tongs with grips. Shovel blades are dished and bent towards their concave side; whisks are round balloons. `render_training_examples.py` (Blender 5.x, list in `EXAMPLES`) puts each model into the item's test scene in place of the test object: it is laid on the table as it would physically come to rest (no floating – on a face of its convex hull with the centre of mass above it, the lowest such pose; between near-equal poses the modelled top side stays up), turned to the test object's direction and scaled to its size (longest dimension); buckets stay upright. The book is hidden; 1280 × 720, object filling 85 % of the frame. Output `renders/training/examples/<object>/<NN>_<model>.png` + `credits.json` (source and licence of every example).

### Code
- [x] Python + Flask; HTML via Jinja templates. The only JavaScript is `static/trial.js` (timing + test-mode countdowns).
- [x] All code and comments in English.
- [x] Runs locally (we use the existing `../RPZ/.venv`); can later be hosted for participants on their own devices.
- [x] Cross-platform (Windows + Linux): all paths are built relative to the script files with `pathlib`, no fixed absolute paths, no shell-specific scripts.

## Open questions / not yet implemented
- Occlusion levels in renders (10 %, 25 %) differ from KSY.pdf (0 / 25 / 50 / 75 %); no 0 % baseline yet.
- "Key part visible" condition exists in renders but is not mentioned in KSY.pdf.
- Whether `occlusion_percentage` means covered or visible area is still unverified.
- The number in the render filenames (`occlusion_percentage`) looks like the *visible* share of the object, not the covered share – verify.
- The 15 new renders use a different (closer, angled) camera than the first 6 renders.
- Online hosting: needs a real `SECRET_KEY` env var and persistent storage for `results/`.
- [x] End screen: **comparison with other participants** – own accuracy and median RT vs. the others (“better than X % of participants”, average / typical values) each followed by a ranking chart: everyone (others + the participant) sorted worst → best (accuracy, and speed), the participant's bar highlighted; with more than 20 people each bar is a 5 % slice. x axis = rank (last … 1st), y axis on the left = the value (accuracy in 5 % steps, answer time in 0.1 s steps, faster = taller), starting just below the worst value so it stays readable when nearly everyone scores 90–100 %. The caption gives the participant's place ("25. místo z 41"). Below the speed chart: the variability of the answer times – sample standard deviation (n − 1) and variance (= SD², in s²), e.g. "0,19 s (rozptyl 0,036 s²)", compared with the others' standard deviations ("vyrovnanější než u X %", typical SD). Needs at least 2 answers; computed the same way in Python, JS and the Apps Script. Counts only participants with at least `COMPARE_MIN_ANSWERS` (10) answers, shown once there are `COMPARE_MIN_OTHERS` (3); RTs over `RT_LIMIT_MS` (10 s) are ignored, as in `analysis/analyze.py`. Flask reads `results/*.csv` (test mode: `test_*.csv`); the static version asks the Apps Script (`?stats=1`), which returns only anonymous [accuracy, median RT] pairs, cached for a minute.
