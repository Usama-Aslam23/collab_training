# Colab training – Tactical motif classifier

Self-contained training code for Google Colab. Clone this repo (or copy the `colab_training` folder) in Colab and run precompute + train.

## 1. In Colab: clone and install

```bash
# Clone your repo (replace with your repo URL)
!git clone https://github.com/YOUR_USER/chessapp.git
%cd chessapp/colab_training

# Install dependencies (Colab has torch; install the rest)
!pip install -q pandas numpy scikit-learn tqdm python-chess pyarrow
```

## 2. Add your data

You need:

- **cleaned_puzzles.parquet** – cleaned puzzle dataset (FEN + labels).
- **final_labels.json** – list of tactical labels (from your main repo `training/artifacts/final_labels.json`).

Options:

- **Upload:** Colab → Files (left) → Upload `cleaned_puzzles.parquet` and `final_labels.json` into the same folder as the scripts (e.g. `colab_training/`).
- **Google Drive:** Mount Drive and copy from there, e.g.  
  `!cp "/content/drive/MyDrive/cleaned_puzzles.parquet" .`  
  `!cp "/content/drive/MyDrive/final_labels.json" .`

## 3. Precompute tensors (recommended for large data)

Runs on CPU; use a subset if you hit memory limits:

```bash
# Full dataset (adjust paths if you uploaded elsewhere)
!python precompute_tensors.py --data cleaned_puzzles.parquet --labels final_labels.json --output-dir training_data

# Quick test (e.g. 50k rows)
!python precompute_tensors.py --data cleaned_puzzles.parquet --labels final_labels.json --output-dir training_data --sample-limit 50000
```

## 4. Train

**From precomputed shards (faster):**

```bash
!python train.py --precomputed-dir training_data --epochs 10 --batch-size 256 --num-workers 2 --output-dir output
```

**From parquet (no precompute):**

```bash
!python train.py --data cleaned_puzzles.parquet --labels final_labels.json --epochs 10 --output-dir output
```

**Resume from checkpoint:**

```bash
!python train.py --precomputed-dir training_data --resume output/last_model.pt --epochs 20 --output-dir output
```

## 5. Download results

After training you’ll have in `output/`:

- **best_model.pt** – best checkpoint (by validation micro F1)
- **last_model.pt** – latest checkpoint (for resume)
- **metrics.json**, **final_labels.json**

Download via Colab Files or copy to Drive:

```bash
# Copy to Drive so you can download later
!cp -r output /content/drive/MyDrive/chessapp_training_output
```

## Folder layout (after clone)

```
colab_training/
  train.py
  precompute_tensors.py
  dataset.py
  model.py
  encode_board.py
  labels.py
  evaluate.py
  config.py
  utils.py
  requirements.txt
  README.md
  run_colab.ipynb   # optional notebook
```

## Notes

- Enable **GPU** in Colab (Runtime → Change runtime type → T4/GPU) for faster training.
- For very large parquet files, precompute with `--sample-limit` first to confirm everything runs, then run without it or in chunks.
- `--num-workers` 2 is usually enough in Colab; increase to 4 if you have enough RAM.
