"""Convert the testing group's object_typos.json into typo/correct-name pairs.

Input:  {"Correct name": ["typo one", "typo two", ...], ...}
Output: one JSON object per line: {"typo": "...", "correct_name": "..."}

Usage:
    python scripts/convert_object_typos.py INPUT.json OUTPUT.jsonl
"""

import argparse
import json
from pathlib import Path


def normalized(text: str) -> str:
    return " ".join(text.casefold().replace("ё", "е").split())


def convert(source: Path, output: Path) -> tuple[int, int]:
    if source.resolve() == output.resolve():
        raise ValueError("Input and output must be different files")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")

    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Input must be an object: correct name -> list of typos")

    seen_typos: dict[str, str] = {}
    rows = []
    for correct_name, variants in data.items():
        if not isinstance(correct_name, str) or not correct_name.strip():
            raise ValueError("Every correct name must be a nonempty string")
        if not isinstance(variants, list):
            raise ValueError(f"Typos for {correct_name!r} must be a list")
        for typo in variants:
            if not isinstance(typo, str) or not typo.strip():
                raise ValueError(f"Invalid typo for {correct_name!r}")
            key = normalized(typo)
            previous = seen_typos.get(key)
            if previous is not None:
                raise ValueError(
                    f"Typo {typo!r} occurs more than once: {previous!r}, {correct_name!r}"
                )
            seen_typos[key] = correct_name
            rows.append({"typo": typo, "correct_name": correct_name})

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(data), len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="The testing group's object_typos.json")
    parser.add_argument("output", type=Path, help="Output JSONL file with typo/correct_name pairs")
    args = parser.parse_args()
    names, pairs = convert(args.input, args.output)
    print(f"Converted {names} correct names into {pairs} typo pairs: {args.output}")


if __name__ == "__main__":
    main()
