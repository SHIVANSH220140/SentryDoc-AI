"""Detection evaluation harness. Computes precision/recall/F1 on YOUR labelled dataset; ships with no results.

Dataset: eval/dataset/labels.csv with columns  file,label   (label = genuine | altered | inconclusive)
Only use lawfully obtained, anonymised or synthetic documents. Needs GEMINI_API_KEY.
Usage: python -m eval.run_eval [--threshold 50] [--model gemini-2.5-flash-lite]
"""
import argparse, csv, sys
from pathlib import Path
from app import gemini
from app.config import load_settings
from app.files import process_upload

ap = argparse.ArgumentParser(); ap.add_argument("--threshold", type=int, default=50); ap.add_argument("--model")
a = ap.parse_args()
s = load_settings(); d = Path(__file__).parent / "dataset"; tp = fp = fn = tn = skipped = 0
for row in csv.DictReader(open(d / "labels.csv")):
    if row["label"] not in ("genuine", "altered"):
        skipped += 1; continue
    p = d / row["file"]
    pages = process_upload(p.read_bytes(), p.name, None, s).pages
    rep = gemini.analyze(pages, a.model or s.default_model, s)
    pred = rep["risk_category"] != "inconclusive" and rep["risk_score"] >= a.threshold
    truth = row["label"] == "altered"
    tp += pred and truth; fp += pred and not truth; fn += (not pred) and truth; tn += (not pred) and not truth
    print(f"{row['file']}: label={row['label']} score={rep['risk_score']} category={rep['risk_category']}")
prec = tp / (tp + fp) if tp + fp else float("nan"); rec = tp / (tp + fn) if tp + fn else float("nan")
f1 = 2 * prec * rec / (prec + rec) if prec == prec and rec == rec and prec + rec else float("nan")
print(f"n={tp+fp+fn+tn} (skipped inconclusive={skipped}) TP={tp} FP={fp} FN={fn} TN={tn} precision={prec:.2f} recall={rec:.2f} f1={f1:.2f}")
print("Report dataset size and composition alongside these numbers; small samples are not evidence of general accuracy.")
