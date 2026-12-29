#!/usr/bin/env python3
"""Update store/products.json from a Shop Manager export.

Usage: python3 tools/sync_store.py SHOP_MAIN.json
  SHOP_MAIN.json is the Shop Manager document `shop/main` (the object that holds
  `inv` and `sales`), or a db_get file whose lines hold {"data": {...}}.

What it changes:
  - price (p), unit (u), category (c) and in-stock flag (s) of every item
  - best-seller score (k) from the sales log
  - new stock items are added (photo falls back to a neat placeholder until one is added)
  - items deleted from Shop Manager are removed
It keeps each item's cleaned display name and photo, so the store keeps looking the same.
Never exports cost prices or stock counts.
"""
import json, re, sys, collections, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'store' / 'products.json'
HIDDEN = ROOT / 'store' / 'hidden.json'   # ids kept off the store (supplies, unclear names)
SKIP_WORDS = ('name unclear',)


def load_shop(path):
    text = pathlib.Path(path).read_text('utf-8')
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        doc = None
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('{'):
                try:
                    doc = json.loads(line)
                    break
                except json.JSONDecodeError:
                    pass
    if doc is None:
        sys.exit('Could not read the Shop Manager export')
    if 'data' in doc and isinstance(doc['data'], dict):
        doc = doc['data']
    if 'inv' not in doc:
        sys.exit('Export has no inv list')
    return doc


def clean_name(n):
    n = re.sub(r'\s*\b\d+\s*/-\s*MRP\b', '', n, flags=re.I)
    n = re.sub(r'\s*\(MRP\s*\d+\)', '', n, flags=re.I)
    n = re.sub(r'\s*\bMRP[- ]?\d+\b', '', n, flags=re.I)
    n = re.sub(r'\s*\b\d+\s*MRP\b', '', n, flags=re.I)
    n = re.sub(r'\s*\bRS-?\s?\d+\b', '', n, flags=re.I)
    n = re.sub(r'\s*\b\d+\s*rs\b\.?', '', n, flags=re.I)
    n = re.sub(r'\s+', ' ', n).strip(' -')
    if n and n == n.lower():
        n = ' '.join(w[:1].upper() + w[1:] for w in n.split())
    return n[:1].upper() + n[1:] if n else n


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    shop = load_shop(sys.argv[1])
    inv = [x for x in shop.get('inv', []) if x.get('id') and x.get('n')]
    if len(inv) < 50:
        sys.exit(f'Only {len(inv)} items in the export; refusing to overwrite the store')
    old = {o['id']: o for o in json.loads(OUT.read_text('utf-8'))}
    hidden = set(json.loads(HIDDEN.read_text('utf-8'))) if HIDDEN.exists() else set()

    sold = collections.Counter()
    for s in shop.get('sales', []):
        q = s.get('q', 1)
        q = q if isinstance(q, (int, float)) and q > 0 else 1
        key = s.get('iid') or str(s.get('s', '')).strip().lower()
        sold[key] += q

    out, added, removed = [], [], set(old) - {x['id'] for x in inv}
    for x in inv:
        if x['id'] in hidden or any(w in x['n'].lower() for w in SKIP_WORDS):
            continue
        prev = old.get(x['id'])
        p = x.get('p') or 0
        name = prev['n'] if prev else clean_name(x['n'])
        if not p:
            m = re.search(r'MRP[\s-]*(\d+)', x['n'], re.I)
            if m:
                p = int(m.group(1))
        item = {
            'id': x['id'], 'n': name, 'c': x.get('cat') or 'Other',
            'p': p if isinstance(p, (int, float)) and p >= 0 else 0,
            'u': x.get('u') or 'pcs', 's': 1 if (x.get('q') or 0) > 0 else 0,
            'b': prev.get('b', '') if prev else '',
            'k': int(sold.get(x['id'], 0) + sold.get(x['n'].strip().lower(), 0)),
        }
        if prev and prev.get('ig'):
            item['ig'] = 1
        if not prev:
            added.append(name)
        out.append(item)

    new_text = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
    if new_text == OUT.read_text('utf-8').strip():
        print('No changes')
        return
    OUT.write_text(new_text, 'utf-8')
    print(f'{len(out)} items · {len(added)} new · {len(removed)} removed')
    for a in added[:50]:
        print('  + ' + a)


if __name__ == '__main__':
    main()
