"""Line-delimited numeric observations only. Run with isolated Python (-I)."""

import json
import sys

from reverse.domain import contracts as c
from reverse.science.wls import analyze


def restrict(event: str, args: tuple) -> None:
    """Block accidental file access after imports. Not an OS security sandbox."""
    if event == "open":
        raise PermissionError("file access disabled during reconstruction")


def decode(rows: list) -> c.ReconstructionInput:
    if type(rows) is not list or any(type(row) is not list or len(row) != 4 for row in rows):
        raise ValueError("expected arrays of time, axis, value and sigma")
    return c.ReconstructionInput(
        tuple(c.Measurement(t, c.Axis(a), v, c.Uncertainty(s)) for t, a, v, s in rows),
        c.ModelAssumptions(True, True, True, True),
    )


def main() -> None:
    sys.addaudithook(restrict)
    try:
        with open("truth.json"):
            pass
    except PermissionError:
        pass
    else:
        raise RuntimeError("file access guard failed")
    for line in sys.stdin:
        try:
            record = analyze(decode(json.loads(line)))
            print(json.dumps(record, allow_nan=False), flush=True)
        except (TypeError, ValueError, OverflowError) as exc:
            print(json.dumps({"error": str(exc)}), flush=True)


if __name__ == "__main__":
    main()
