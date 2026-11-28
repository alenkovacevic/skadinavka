"""Check a puzzle against the spec's grid rules. Used by tests and the CLI."""
from __future__ import annotations

from typing import Dict, List

from .cells import TOKEN_ID
from .pack import Pack
from .puzzle import decode_answers


def check_puzzle(puzzle: Dict, pack: Pack) -> List[str]:
    W, H = puzzle["width"], puzzle["height"]
    kinds = puzzle["cells"]
    tokens = decode_answers(puzzle["answers"], puzzle["code"])
    area = puzzle.get("titleArea")
    ar, ac = (area["rows"], area["cols"]) if area else (0, 0)
    errors: List[str] = []

    def k(r: int, c: int) -> str:
        return kinds[r * W + c]

    def in_area(r: int, c: int) -> bool:
        return r < ar and c < ac

    def is_frame(r: int, c: int) -> bool:
        return r == 0 or c == 0 or (area and ((c == ac and r < ar) or (r == ar and c < ac)))

    for r in range(H):
        for c in range(W):
            kind = k(r, c)
            if in_area(r, c):
                if kind != "F":
                    errors.append(f"({r},{c}) inside the title area is {kind}")
                continue
            if is_frame(r, c) and kind not in ("C", "B"):
                errors.append(f"({r},{c}) frame cell holds a letter")
            if kind == "B" and not is_frame(r, c):
                errors.append(f"({r},{c}) blank cell inside the grid")

    def run(r: int, c: int, dr: int, dc: int) -> List[str]:
        out = []
        while r < H and c < W and k(r, c) == "L":
            out.append(tokens[r * W + c])
            r, c = r + dr, c + dc
        return out

    covered = set()
    seen: Dict[tuple, str] = {}
    lookup = {w.cells: w for w in pack.words}
    clue_ids = {cl["id"] for cl in puzzle["clues"]}
    for r in range(H):
        for c in range(W):
            if k(r, c) != "C":
                continue
            starts = 0
            for d, dr, dc in (("r", 0, 1), ("d", 1, 0)):
                cells = run(r + dr, c + dc, dr, dc)
                if len(cells) < 2:
                    continue
                starts += 1
                for j in range(len(cells)):
                    covered.add((r + dr * (j + 1), c + dc * (j + 1)))
                key = tuple(cells)
                if key not in lookup:
                    errors.append(f"({r},{c}) {d}: {''.join(cells)} is not in the pack")
                if key in seen:
                    errors.append(f"({r},{c}) {d}: {''.join(cells)} repeats")
                seen[key] = d
                if f"{d}{r}-{c}" not in clue_ids:
                    errors.append(f"({r},{c}) {d}: no clue text")
            if starts == 0:
                errors.append(f"({r},{c}) clue cell starts no word")

    for r in range(H):
        for c in range(W):
            if k(r, c) == "L":
                if (r, c) not in covered:
                    errors.append(f"({r},{c}) letter is in no word")
                if tokens[r * W + c] not in TOKEN_ID:
                    errors.append(f"({r},{c}) bad token {tokens[r * W + c]!r}")
            # every letter run of 2+ must be preceded by a clue cell
            if k(r, c) == "L" and (c == 0 or k(r, c - 1) != "L") and len(run(r, c, 0, 1)) >= 2:
                if c == 0 or k(r, c - 1) != "C":
                    errors.append(f"({r},{c}) across word has no clue cell")
            if k(r, c) == "L" and (r == 0 or k(r - 1, c) != "L") and len(run(r, c, 1, 0)) >= 2:
                if r == 0 or k(r - 1, c) != "C":
                    errors.append(f"({r},{c}) down word has no clue cell")

    sol = puzzle.get("solution")
    if sol:
        cells = [tuple(x) for x in sol["cells"]]
        if len(set(cells)) != len(cells):
            errors.append("solution uses a cell twice")
        if any(k(r, c) != "L" for r, c in cells):
            errors.append("solution cell is not a letter")
    return errors
