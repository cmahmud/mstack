"""Export normalized social records, keeping the first copy across pages."""
import csv
import json
import sys
from pathlib import Path


def cell(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(source, destination):
    records = {}
    with source.open(encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            row = json.loads(line)
            platform = row["platform"].strip().lower()
            identifier = row["id"]
            if not platform or not isinstance(identifier, str) or not identifier.strip():
                raise ValueError(f"Invalid platform or ID on line {n}")
            records.setdefault((platform, identifier), row)
    if destination.suffix not in (".json", ".csv"):
        raise ValueError("Choose .json or .csv")
    with destination.open("x", encoding="utf-8", newline="") as out:
        if destination.suffix == ".json":
            json.dump(list(records.values()), out, ensure_ascii=False, indent=2)
        else:
            fields = list(dict.fromkeys(k for row in records.values() for k in row))
            writer = csv.writer(out)
            writer.writerow(map(cell, fields))
            for row in records.values():
                writer.writerow(cell(row.get(k)) for k in fields)
    print(f"{len(records)} unique records")


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
