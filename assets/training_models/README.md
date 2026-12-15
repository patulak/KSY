# Training example models (not in git)

The 3D models behind the training photos (the 4 other models per object that people see before each block)
are **not stored in git** (about 51 MB). Only this README is. To re-render the training photos, download them:

1. Open each model's page on Poly Haven (all CC0, public domain) and download the **Blender, 1k** version.
2. Unzip it into `assets/training_models/polyhaven/<id>/`, so that you get
   `assets/training_models/polyhaven/<id>/<id>_1k.blend` plus its `textures/` folder. Keep the `LICENSE.txt`.

| id | page |
| --- | --- |
| `adjustable_wrench` | https://polyhaven.com/a/adjustable_wrench |
| `combination_wrench` | https://polyhaven.com/a/combination_wrench |
| `cross_pein_hammer` | https://polyhaven.com/a/cross_pein_hammer |
| `flathead_screwdriver` | https://polyhaven.com/a/flathead_screwdriver |
| `plastic_broom` | https://polyhaven.com/a/plastic_broom |
| `pliers` | https://polyhaven.com/a/pliers |
| `rusted_spade_01` | https://polyhaven.com/a/rusted_spade_01 |
| `screwdriver` | https://polyhaven.com/a/screwdriver |
| `screwdrivers_02` | https://polyhaven.com/a/screwdrivers_02 |
| `sledgehammer_01` | https://polyhaven.com/a/sledgehammer_01 |
| `stationery_supplies` | https://polyhaven.com/a/stationery_supplies |
| `tongue_groove_pliers` | https://polyhaven.com/a/tongue_groove_pliers |
| `wooden_broom` | https://polyhaven.com/a/wooden_broom |
| `wooden_bucket_01` | https://polyhaven.com/a/wooden_bucket_01 |
| `wooden_bucket_02` | https://polyhaven.com/a/wooden_bucket_02 |
| `wooden_hammer_01` | https://polyhaven.com/a/wooden_hammer_01 |

Models marked "own" in `EXAMPLES` are built in code (`webpage/training_models.py`, CC0) and need no download.
Which model is used for which object: `EXAMPLES` in `webpage/render_training_examples.py`; credits of every
rendered photo: `renders/training/examples/credits.json`.

Render and convert (repo root, Blender 5.x):

```
blender -b -P webpage/render_training_examples.py
python webpage/convert_images.py
```
