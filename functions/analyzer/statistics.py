import csv
import io
import json
import math

import pandas as pd

from shared.datasets import MAX_UPLOAD_BYTES

MAX_ROWS = 20_000
MAX_COLUMNS = 32
MAX_RESULT_BYTES = 150_000


class InvalidCsv(ValueError):
    pass


def _read_csv(content):
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise InvalidCsv("Use a nonempty CSV no larger than 2 MiB.")
    try:
        text = content.decode("utf-8-sig")
        if "\x00" in text:
            raise InvalidCsv("CSV files cannot contain NUL bytes.")
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        headers = [value.strip() for value in next(reader, [])]
        if not (1 <= len(headers) <= MAX_COLUMNS):
            raise InvalidCsv("Add a header with between 1 and 32 columns.")
        if any(not name or len(name) > 80 for name in headers) or len(set(headers)) != len(headers):
            raise InvalidCsv("Column names must be unique, nonempty, and at most 80 characters.")
        rows = []
        for row in reader:
            if not row:
                continue
            if len(rows) >= MAX_ROWS:
                raise InvalidCsv("Keep the dataset at or below 20,000 rows.")
            if len(row) != len(headers) or any(len(value) > 4096 for value in row):
                raise InvalidCsv("Every row must match the header and each field must fit 4,096 characters.")
            rows.append([field.strip() or None for field in row])
    except (UnicodeDecodeError, csv.Error):
        raise InvalidCsv("Save a valid, comma-separated CSV encoded as UTF-8.") from None
    if not rows:
        raise InvalidCsv("Add at least one data row beneath the header.")
    return pd.DataFrame(rows, columns=headers, dtype=object)


def _numeric_summary(values):
    finite = values[values.map(math.isfinite)].astype(float)
    if finite.empty:
        return dict(count=0, min=None, max=None, mean=None, median=None)
    minimum, maximum = float(finite.min()), float(finite.max())
    scale = max(abs(minimum), abs(maximum))
    scaled = finite / scale if scale else finite
    return {
        "count": int(finite.size), "min": minimum, "max": maximum,
        "mean": float(scaled.mean()) * scale, "median": float(scaled.median()) * scale,
    }


def analyze_csv(content: bytes) -> str:
    frame = _read_csv(content)
    profiles = []
    for name, column in frame.items():
        filled = column.dropna()
        profile = {"name": name, "missing": int(len(column) - len(filled))}
        # Keep leading zeros in identifiers such as postal codes.
        numbers = pd.to_numeric(filled, errors="coerce")
        leading_zero = filled.str.match(r"^[+-]?0\d+$").any() if not filled.empty else False
        if not filled.empty and not leading_zero and numbers.notna().all():
            profile.update(kind="numeric", numeric=_numeric_summary(numbers))
        else:
            counts = filled.value_counts(sort=False)
            top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8]
            profile.update(
                kind="categorical", distinct=int(len(counts)),
                categories=[
                    {"value": value if len(value) <= 100 else value[:99] + "…", "count": int(count)}
                    for value, count in top
                ],
                other_count=int(len(filled) - sum(count for _, count in top)),
            )
        profiles.append(profile)
    result = json.dumps(
        {"rows": int(len(frame)), "columns": int(len(profiles)), "profiles": profiles},
        allow_nan=False, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    if len(result.encode("utf-8")) > MAX_RESULT_BYTES:
        raise InvalidCsv("The analysis exceeds the result limit. Use fewer or shorter columns.")
    return result
