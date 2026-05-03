#!/usr/bin/env python3
"""
Generate submission.jsonl — compose messages for all 30 canonical test pairs.

Usage:
    python generate_submission.py --dataset-dir expanded --out submission.jsonl
"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from composer import Composer


def load_expanded_dataset(dataset_dir: Path):
    """Load the expanded dataset."""
    categories = {}
    for f in (dataset_dir / "categories").glob("*.json"):
        with open(f) as fp:
            data = json.load(fp)
            categories[data.get("slug", f.stem)] = data

    merchants = {}
    merchants_dir = dataset_dir / "merchants"
    if merchants_dir.exists():
        for f in merchants_dir.glob("*.json"):
            with open(f) as fp:
                data = json.load(fp)
                merchants[data.get("merchant_id", f.stem)] = data

    customers = {}
    customers_dir = dataset_dir / "customers"
    if customers_dir.exists():
        for f in customers_dir.glob("*.json"):
            with open(f) as fp:
                data = json.load(fp)
                customers[data.get("customer_id", f.stem)] = data

    triggers = {}
    triggers_dir = dataset_dir / "triggers"
    if triggers_dir.exists():
        for f in triggers_dir.glob("*.json"):
            with open(f) as fp:
                data = json.load(fp)
                triggers[data.get("id", f.stem)] = data

    test_pairs = []
    tp_path = dataset_dir / "test_pairs.json"
    if tp_path.exists():
        with open(tp_path) as fp:
            test_pairs = json.load(fp).get("pairs", [])

    return categories, merchants, customers, triggers, test_pairs


def main():
    parser = argparse.ArgumentParser(description="Generate submission.jsonl")
    parser.add_argument("--dataset-dir", default="expanded", help="Expanded dataset directory")
    parser.add_argument("--out", default="submission.jsonl", help="Output JSONL file")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset_dir).resolve()
    if not dataset_dir.exists():
        print(f"ERROR: Dataset directory {dataset_dir} not found.")
        print("Run: python dataset/generate_dataset.py --seed-dir dataset --out expanded")
        sys.exit(1)

    print(f"Loading dataset from {dataset_dir}...")
    categories, merchants, customers, triggers, test_pairs = load_expanded_dataset(dataset_dir)
    print(f"  Loaded: {len(categories)} categories, {len(merchants)} merchants, "
          f"{len(customers)} customers, {len(triggers)} triggers, {len(test_pairs)} test pairs")

    if not test_pairs:
        print("ERROR: No test pairs found. Ensure test_pairs.json exists in the dataset.")
        sys.exit(1)

    comp = Composer()
    results = []

    for i, pair in enumerate(test_pairs):
        test_id = pair["test_id"]
        trigger_id = pair["trigger_id"]
        merchant_id = pair["merchant_id"]
        customer_id = pair.get("customer_id")

        print(f"  [{i+1}/{len(test_pairs)}] Composing {test_id}: {trigger_id}...")

        trigger = triggers.get(trigger_id, {})
        merchant = merchants.get(merchant_id, {})
        cat_slug = merchant.get("category_slug", trigger.get("payload", {}).get("category", ""))
        category = categories.get(cat_slug, {})
        customer = customers.get(customer_id) if customer_id else None

        try:
            result = comp.compose(category, merchant, trigger, customer)
            results.append({
                "test_id": test_id,
                "body": result.get("body", ""),
                "cta": result.get("cta", "open_ended"),
                "send_as": result.get("send_as", "vera"),
                "suppression_key": result.get("suppression_key", ""),
                "rationale": result.get("rationale", ""),
            })
        except Exception as e:
            print(f"    ERROR: {e}")
            results.append({
                "test_id": test_id,
                "body": f"Hi, I have an update for you regarding {trigger.get('kind', 'your business')}.",
                "cta": "open_ended",
                "send_as": "vera",
                "suppression_key": trigger.get("suppression_key", ""),
                "rationale": f"Fallback due to error: {e}",
            })
            
        import time
        time.sleep(1.5)  # Add delay to respect rate limits

    out_path = Path(args.out).resolve()
    with open(out_path, "w", encoding="utf-8") as fp:
        for r in results:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\nDone! Wrote {len(results)} entries to {out_path}")


if __name__ == "__main__":
    main()
