"""Lokale Auswertung eines MST50-Exports des Topas 65TY91 (V2.33A)."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
from stations import parse


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datei", type=Path)
    args = parser.parse_args()
    rows = parse(args.datei.read_bytes())
    target = args.datei.with_suffix(".csv")
    with target.open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(("Art", "Liste", "Programmplatz", "Sender-ID", "Sendername"))
        for row in rows:
            writer.writerow(["'" + v if isinstance(v, str) and v.lstrip().startswith(
                ("=", "+", "-", "@")) else v for v in row])
    print(f"{len(rows)} Einträge in {target}")
