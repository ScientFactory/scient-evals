# Share of flagged samples, as a percentage.
flagged = [r for r in rows if r["status"] == "flagged"]
print(f"{100 * len(flagged) / len(rows):.1f}")
