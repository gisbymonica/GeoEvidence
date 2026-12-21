"""Ingest real Earth Search Sentinel-2 L2A footprints into GeoNeMo."""
import argparse
import hashlib
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

STAC = "https://earth-search.aws.element84.com/v1"
COLLECTION = "public-sentinel-2"
DEFAULT_BBOX = "-75.32,38.24,-75.21,38.33"
DEFAULT_WINDOW = "2026-11-01T00:00:00Z/2026-12-03T23:59:59Z"


def fetch(url, payload=None, extra=None):
    headers = {"Accept": "application/json", "User-Agent": "GeoEvidenceExplorer/1.0"}
    headers.update(extra or {})
    raw = None
    if payload is not None:
        raw = json.dumps(payload, sort_keys=True).encode()
        headers["Content-Type"] = "application/json"
    with urlopen(Request(url, data=raw, headers=headers), timeout=35) as result:
        return json.load(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bbox", default=DEFAULT_BBOX)
    p.add_argument("--window", default=DEFAULT_WINDOW)
    p.add_argument("--limit", type=int, default=12, choices=range(1, 31), metavar="1..30")
    args = p.parse_args()
    start, end = args.window.split("/")
    bbox = [float(n) for n in args.bbox.split(",")]
    endpoint = os.environ.get("GEONEMO_URL", "http://127.0.0.1:8101").rstrip("/")
    headers = {"X-GeoNemo-Project-ID": "geo-evidence"}
    if token := os.environ.get("GEONEMO_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    q = urlencode({"collections": "sentinel-2-l2a", "bbox": args.bbox,
                   "datetime": args.window, "limit": args.limit})
    items = fetch(f"{STAC}/search?{q}")["features"]
    records = []
    for item in items:
        prop, assets = item["properties"], item["assets"]
        visual = assets.get("visual", {}).get("href")
        if not (visual and item.get("geometry") and prop.get("datetime")):
            continue
        records.append({
            "id": item["id"], "source_uri": visual,
            "geometry": item["geometry"], "acquired_at": prop["datetime"],
            "text": f"Copernicus Sentinel-2 L2A {item['id']}",
            "metadata": {
                "platform": prop.get("platform"), "cloud_cover": prop.get("eo:cloud_cover"),
                "source_item": f"{STAC}/collections/sentinel-2-l2a/items/{item['id']}",
                "thumbnail": assets.get("thumbnail", {}).get("href"), "visual": visual,
            },
        })
    if not records:
        raise SystemExit("No valid Sentinel-2 items found. Try different dates or bounds.")
    request = {"collection": COLLECTION, "records": records}
    key = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    receipt = fetch(f"{endpoint}/v1/catalog/ingest", request, {**headers, "Idempotency-Key": key})
    search = fetch(f"{endpoint}/v1/catalog/search", {
        "collection": COLLECTION, "bbox": bbox, "when_from": start, "when_to": end, "limit": 30,
    }, headers)
    hits = search if isinstance(search, list) else search.get("items", [])
    expected = {r["id"] for r in records}
    got = {hit["id"] for hit in hits}
    if not expected.intersection(got):
        raise SystemExit(f"Ingest returned {receipt}, but spatial/time query returned no ingested IDs")
    print(json.dumps({"receipt": receipt, "matched": len(got), "verified_new_batch": sorted(expected & got)}, indent=2))


if __name__ == "__main__":
    main()
