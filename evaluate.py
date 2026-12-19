"""Measure pairwise grouping quality, either on the sample or on a full weekly import."""
import argparse
from collections import Counter
from pathlib import Path
from engine import Store, parse


def evaluate(store, labels):
    rows = store.db.execute("SELECT id,issue FROM reports")
    pairs = Counter((labels[r["id"]], r["issue"]) for r in rows if r["id"] in labels)
    truth, pred = Counter(), Counter()
    for (t, p), n in pairs.items():
        truth[t] += n
        pred[p] += n
    choose2 = lambda n: n * (n - 1) // 2
    tp = sum(map(choose2, pairs.values()))
    pp = sum(map(choose2, pred.values()))
    ap = sum(map(choose2, truth.values()))
    precision = tp / pp if pp else float(not ap)
    recall = tp / ap if ap else float(not pp)
    return dict(labelled_reports=sum(truth.values()), true_issues=len(truth), predicted_issues=len(pred),
                precision=precision, recall=recall, f1=2*precision*recall/(precision+recall) if precision+recall else 0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("labelled_sample", type=Path)
    p.add_argument("--weekly", nargs="+", type=Path, help="Optional full weekly files, in order, instead of sample")
    a = p.parse_args()
    sample = a.labelled_sample.read_text(encoding="utf-8-sig")
    labels = {r["id"]: r["issue_id"] for r in parse(sample)[0] if r.get("issue_id")}
    if not labels:
        raise SystemExit("No labels found")
    s = Store(":memory:")
    try:
        for f in a.weekly or [a.labelled_sample]:
            print(f.name, s.ingest(f.read_text(encoding="utf-8-sig"), f.name))
        result = evaluate(s, labels)
        print(f"Labelled reports: {result['labelled_reports']}/{len(labels)}; true issues: {result['true_issues']}; predicted issues: {result['predicted_issues']}")
        print(f"Pairwise precision: {result['precision']:.4f}; recall: {result['recall']:.4f}; F1: {result['f1']:.4f}")
    finally:
        s.close()


if __name__ == "__main__":
    main()
