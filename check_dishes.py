"""Validate dishes.csv against stores.csv.

Usage: python check_dishes.py [data/dishes.csv] [data/stores.csv]
"""
import csv
import sys
from collections import Counter

dishes_path = sys.argv[1] if len(sys.argv) > 1 else "data/dishes.csv"
stores_path = sys.argv[2] if len(sys.argv) > 2 else "data/stores.csv"

with open(stores_path, encoding="utf-8", newline="") as f:
    store_ids = {r["store_id"] for r in csv.DictReader(f)}

with open(dishes_path, encoding="utf-8", newline="") as f:
    rows = list(csv.reader(f))

header, body = rows[0], rows[1:]
errors = []

# 1. same column count on every row
for n, r in enumerate(body, start=2):
    if len(r) != len(header):
        errors.append(f"line {n}: {len(r)} columns, header has {len(header)}")

idx = {name: i for i, name in enumerate(header)}
for n, r in enumerate(body, start=2):
    if len(r) != len(header):
        continue
    # 2. store_id exists
    if r[idx["store_id"]] not in store_ids:
        errors.append(f"line {n}: store_id {r[idx['store_id']]!r} not in stores.csv")
    # 3. price_twd numeric
    try:
        float(r[idx["price_twd"]])
    except ValueError:
        errors.append(f"line {n}: price_twd {r[idx['price_twd']]!r} is not a number")

# 4. no duplicate dish_id
dup = [k for k, c in Counter(r[0] for r in body).items() if c > 1]
if dup:
    errors.append(f"duplicate dish_id: {dup}")

print(f"rows: {len(body)}, columns: {len(header)}, stores: {len(store_ids)}")
if errors:
    print("FAIL")
    print("\n".join(errors))
    sys.exit(1)
print("PASS: column counts, store_id, price_twd, dish_id uniqueness all OK")
