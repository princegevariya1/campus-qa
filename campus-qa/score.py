import csv
import sys

WEIGHTS = {"ai_courses": 25, "students": 20, "ai_labs_partners": 20,
           "ability_to_invest": 20, "naac_nirf": 15}
REQUIRED = {"university", "state", "ownership", "sources", "reason", *WEIGHTS}

with open("universities.csv", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    missing = REQUIRED - set(reader.fieldnames or [])
    if missing:
        raise SystemExit(f"universities.csv is missing columns: {', '.join(sorted(missing))}")
    rows = [r for r in reader if r["university"].strip()]

if len(rows) != 25:
    raise SystemExit(f"Add exactly 25 universities; found {len(rows)}.")

for r in rows:
    if not r["sources"].strip() or not r["reason"].strip():
        raise SystemExit(f"Add public sources and a reason for {r['university']}.")
    try:
        scores = {k: float(r[k]) for k in WEIGHTS}
    except ValueError:
        raise SystemExit(f"Scores for {r['university']} must be numbers from 0 to 5.")
    if any(v < 0 or v > 5 for v in scores.values()):
        raise SystemExit(f"Scores for {r['university']} must be between 0 and 5.")
    r["score"] = round(sum(scores[k] / 5 * weight for k, weight in WEIGHTS.items()), 1)

rows.sort(key=lambda r: (-r["score"], r["university"].casefold()))
for rank, r in enumerate(rows, start=1):
    r["rank"] = rank

fieldnames = ["rank", "university", "state", "ownership", *WEIGHTS, "score", "sources", "reason"]
with open("university_scores.csv", "w", newline="", encoding="utf-8-sig") as f:
    out = csv.DictWriter(f, fieldnames=fieldnames)
    out.writeheader()
    out.writerows(rows)

print("Saved university_scores.csv")
print("Top five (weighted screening score):")
for r in rows[:5]:
    print(f"{r['rank']}. {r['university']} — {r['score']}")
