#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""csvfix — clean messy Excel/CSV files in one command.

Handles the things that actually break real-world spreadsheets:
  * merged header cells (value only in the top-left cell)
  * title rows / blank rows above the real header
  * multi-sheet workbooks with different layouts
  * GBK / GB18030 / UTF-8-SIG encoded CSVs
  * numbers stored as text with commas, currency signs, full-width chars
  * trailing/leading spaces, duplicate column names, fully empty rows/cols
  * duplicate data rows

Usage:
  python clean.py messy.xlsx              -> messy_clean.xlsx
  python clean.py messy.csv -o out.xlsx
  python clean.py messy.xlsx --dedupe --sheet Sales
"""
import argparse
import os
import re
import sys

import pandas as pd

ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "latin-1")
CURRENCY = "￥$€£¥\u00a0\u3000　" + " \t"
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def repair_mojibake(s):
    """Reverse CJK text that was once decoded with latin-1/cp1252 (姓名 -> ÐÕÃû)."""
    if not isinstance(s, str) or not s:
        return s
    if CJK_RE.search(s):
        return s  # already contains CJK, nothing to repair
    if not any("\u0080" <= c <= "\u00ff" for c in s):
        return s  # pure ASCII
    for src in ("latin-1", "cp1252"):
        try:
            b = s.encode(src)
        except (UnicodeEncodeError, UnicodeError):
            continue
        for dst in ("gb18030", "big5", "utf-8"):
            try:
                t = b.decode(dst)
            except (UnicodeDecodeError, UnicodeError):
                continue
            cjk = len(CJK_RE.findall(t))
            alpha = sum(1 for c in t if c.isalpha() or c.isdigit())
            if cjk >= 1 and cjk / max(1, alpha) >= 0.6:
                return t
    return s


def read_csv_any(path):
    """Decode with the first encoding that works, then parse ragged rows safely."""
    import csv as _csv
    last = None
    text = None
    used = None
    for enc in ENCODINGS:
        try:
            with open(path, encoding=enc) as f:
                text = f.read()
            used = enc
            break
        except (UnicodeDecodeError, UnicodeError) as e:
            last = e
    if text is None:
        raise RuntimeError(f"cannot decode {path}: {last}")
    rows, blank = [], 0
    for r in _csv.reader(text.splitlines()):
        if any(c.strip() for c in r):
            rows.append(r)
        else:
            blank += 1
    width = max((len(r) for r in rows), default=0)
    padded = [r + [None] * (width - len(r)) for r in rows]
    return pd.DataFrame(padded, dtype=object), used, blank


def unmerge(df, merged_ranges):
    """Propagate merged-cell values: value lives in the top-left cell."""
    for rng in merged_ranges:
        r0, c0 = rng.min_row - 1, rng.min_col - 1
        if r0 >= len(df) or c0 >= df.shape[1]:
            continue
        val = df.iat[r0, c0]
        for r in range(r0, min(rng.max_row, len(df))):
            for c in range(c0, min(rng.max_col, df.shape[1])):
                df.iat[r, c] = val
    return df


def find_header(df, max_scan=25):
    """Score candidate header rows: many non-empty text cells, no duplicates."""
    best_i, best_score = 0, -1.0
    limit = min(max_scan, len(df))
    for i in range(limit):
        row = df.iloc[i]
        vals = [str(v).strip() for v in row if str(v).strip() not in ("", "nan", "None")]
        if len(vals) < 2:
            continue
        head_like = sum(1 for v in vals if not re.fullmatch(r"[-+]?[\d,\.%]+", v))
        uniq = len(set(vals)) / len(vals)
        short = sum(1 for v in vals if len(v) <= 40) / len(vals)
        score = len(vals) * 0.5 + head_like + uniq * 2 + short
        if score > best_score:
            best_i, best_score = i, score
    return best_i


def norm_cols(cols):
    out, seen = [], {}
    for c in cols:
        name = re.sub(r"\s+", " ", str(c)).strip()
        if not name or name.lower() == "nan":
            name = "col"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        out.append(name)
    return out


def to_number(v):
    if not isinstance(v, str):
        return v
    s = v.strip().strip(CURRENCY).replace(",", "").replace("，", "")
    s = s.replace("％", "%")
    if re.fullmatch(r"[-+]?\d+(\.\d+)?%", s):
        try:
            return float(s.rstrip("%")) / 100.0
        except ValueError:
            return v
    if re.fullmatch(r"[-+]?\d+(\.\d+)?", s):
        try:
            f = float(s)
            return int(f) if f.is_integer() and abs(f) < 1e15 else f
        except ValueError:
            return v
    return v.strip()


KEEP_TEXT = re.compile(r"电话|手机|phone|mobile|tel|邮编|zip|postal|身份证|id|编号|code|账号|卡号", re.I)


def coerce(df):
    """Convert numeric-looking text columns to numbers when it is safe (>80%)."""
    for col in df.columns:
        if KEEP_TEXT.search(str(col)):
            df[col] = df[col].map(lambda x: None if x is None else str(x).strip())
            continue
        s = df[col]
        non_empty = s.map(lambda x: str(x).strip() not in ("", "nan", "None", "-"))
        n = int(non_empty.sum())
        if n < 2:
            continue
        cand = s.where(non_empty).map(to_number)
        ok = cand.map(lambda x: isinstance(x, (int, float))).sum()
        if ok / max(n, 1) >= 0.8:
            df[col] = cand.where(non_empty, None)
    return df


def clean_frame(raw, dedupe=True):
    """raw: DataFrame read with header=None -> (clean_df, stats dict)."""
    stats = {"rows_in": 0, "rows_out": 0, "blank_rows": 0, "dup_rows": 0, "cols": 0}
    df = raw.copy().dropna(axis=1, how="all")
    stats["blank_rows"] = int(df.isna().all(axis=1).sum())
    df = df.dropna(how="all")
    stats["rows_in"] = len(df)
    if df.empty:
        return df, stats

    h = find_header(df)
    header = [repair_mojibake(str(v).strip()) for v in df.iloc[h]]
    body = df.iloc[h + 1:].reset_index(drop=True)

    # drop columns with no header AND no data
    keep = [c for c in body.columns if str(header[c]) not in ("", "nan", "None")
            or body[c].astype(str).str.strip().replace({"nan": ""}).ne("").any()]
    body = body[keep]
    header = [header[c] for c in keep]
    body.columns = norm_cols(header)

    # drop rows that are a repeated header line (common in multi-page exports)
    hdr_norm = [str(c).strip() for c in body.columns]
    need = max(2, len(hdr_norm) - 1)

    def _is_repeat(row):
        vals = [str(v).strip() for v in row.tolist()]
        return sum(1 for a, b in zip(vals, hdr_norm) if a == b) >= need

    body = body[~body.apply(_is_repeat, axis=1)]

    fixed = [0]

    def _fix(x):
        if isinstance(x, str):
            x0 = x.strip()
            y = repair_mojibake(x0)
            if y != x0:
                fixed[0] += 1
            return y
        return x

    body = body.map(_fix)
    stats["moji_fixed"] = fixed[0]
    body = body.replace({"": None, "nan": None, "None": None, "-": None})
    body = body.dropna(how="all")

    stats["dup_rows"] = int(body.duplicated().sum())
    if dedupe:
        body = body.drop_duplicates()

    body = coerce(body)
    stats["rows_out"] = len(body)
    stats["cols"] = body.shape[1]
    return body, stats


def clean_excel(path, out_path, sheets=None, dedupe=True):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    xl = pd.ExcelFile(path)
    targets = sheets or xl.sheet_names
    report, frames = [], {}
    with xl:
        for name in targets:
            if name not in xl.sheet_names:
                continue
            ws = wb[name]
            raw = pd.read_excel(xl, sheet_name=name, header=None, dtype=object)
            raw = unmerge(raw, list(ws.merged_cells.ranges))
            df, st = clean_frame(raw, dedupe=dedupe)
            st["sheet"] = name
            report.append(st)
            frames[name] = df
    with pd.ExcelWriter(out_path, engine="openpyxl") as w:
        for name, df in frames.items():
            df.to_excel(w, sheet_name=name[:31] or "Sheet", index=False)
        pd.DataFrame(report).to_excel(w, sheet_name="clean_report", index=False)
    return report


def clean_csv(path, out_path, dedupe=True):
    raw, enc, blank = read_csv_any(path)
    df, st = clean_frame(raw, dedupe=dedupe)
    st["blank_rows"] += blank
    st["sheet"] = f"{os.path.basename(path)} ({enc})"
    if out_path.lower().endswith((".csv", ".tsv")):
        df.to_csv(out_path, index=False, encoding="utf-8-sig",
                  sep="\t" if out_path.lower().endswith(".tsv") else ",")
        return [st]
    with pd.ExcelWriter(out_path, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="clean", index=False)
        pd.DataFrame([st]).to_excel(w, sheet_name="clean_report", index=False)
    return [st]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Clean messy Excel/CSV files.")
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    ap.add_argument("--sheet", action="append", help="only these sheet names")
    ap.add_argument("--dedupe", action="store_true", help="drop duplicate rows")
    a = ap.parse_args(argv)

    src = a.input
    if not os.path.exists(src):
        sys.exit(f"not found: {src}")
    base, _ = os.path.splitext(src)
    out = a.output or f"{base}_clean.xlsx"

    if src.lower().endswith((".xlsx", ".xls", ".xlsm")):
        rep = clean_excel(src, out, a.sheet, a.dedupe)
    else:
        rep = clean_csv(src, out, a.dedupe)

    total_in = sum(r["rows_in"] for r in rep)
    total_out = sum(r["rows_out"] for r in rep)
    print(f"OK  {src} -> {out}")
    for r in rep:
        line = (f"  [{r['sheet']}] rows {r['rows_in']} -> {r['rows_out']}, "
                f"cols {r['cols']}, dupes {r['dup_rows']}{'' if a.dedupe else ' (kept)'}")
        if r.get("moji_fixed"):
            line += f", mojibake cell fixed {r['moji_fixed']}"
        print(line)
    print(f"  total rows {total_in} -> {total_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
