# csvfix

> Clean messy Excel/CSV files in one command.

**Try it without installing anything:** <https://daoyewochengla.github.io/csvfix/clean.html>
— the same cleaning rules running in the browser, 100% client-side (your file is never uploaded).
CSV only; use the CLI below for `.xlsx` workbooks.

Real-world spreadsheets break naive parsers. `csvfix` handles the usual suspects:

| Problem | What csvfix does |
|---|---|
| Title rows above the real header | Scores candidate rows, picks the real header |
| Merged header cells | Propagates the merged value into every cell of the range |
| Repeated header rows mid-file | Detected and removed |
| GBK / GB18030 / UTF-8-BOM CSVs | Tries encodings in order, decodes the first that works |
| Text mangled by a wrong encoding (``"ÐÕÃû"``) | Repaired cell-by-cell and in headers (`moji_fixed` in the report) |
| Ragged CSV rows (different field counts) | Padded instead of crashing |
| Numbers stored as text | `"1,200.50"`, `"￥3,400"`, `"12.5%"` -> real numbers |
| Phone numbers / IDs / zip codes | Kept as **text** so leading zeros survive |
| Duplicate records, blank rows/cols | Dropped (dedupe is opt-in) |
| Multi-sheet workbooks | Every sheet cleaned, plus a `clean_report` sheet |

## Install

```bash
# CLI + library in one line (Python 3.9+; pulls pandas/openpyxl itself)
pip install https://github.com/DaoYewochengla/csvfix/releases/download/v1.1.0/csvfix_toolkit-1.1.0-py3-none-any.whl
```

## 10-second proof (mojibake)

`ÐÕÃû` is what `姓名` looks like after a GBK file's bytes were decoded as
latin-1/cp1252 and re-saved as UTF-8 — the most common way Chinese exports break.

```python
>>> from csvfix_toolkit.clean import repair_mojibake
>>> repair_mojibake("ÐÕÃû")
'姓名'
```

On a real file, before → after `clean_csv()`:

```
ÐÕÃû,½ð¶î,±¸×¢      ->  姓名,金额,备注
ÕÅÈý,1234.50,ÒÑ¸¶   ->  张三,1234.5,已付        (report: "moji_fixed": 4)
```

Cells that are *not* mojibake are left alone (a CJK-ratio guard prevents false
positives; `tests/test_mojibake.py` covers the guard cases).

## Use

```bash
# Excel (all sheets) -> messy_clean.xlsx
csvfix-clean messy.xlsx

# drop duplicate rows, only one sheet
csvfix-clean messy.xlsx --dedupe --sheet Sales

# CSV in any encoding -> xlsx
csvfix-clean export_gbk.csv -o clean.xlsx
```

(From a clone, the same commands are `python clean.py ...`.)

Output workbook keeps your data sheet(s) plus a `clean_report` sheet with
rows in/out, columns kept and duplicates dropped — so you can see exactly what
changed.

## How it decides things

* **Header detection** — every one of the first 25 rows is scored on how many
  non-empty cells it has, how many look textual, how unique they are, and how
  short they are. The best guess wins.
* **Number coercion** — a column is converted only when at least 80% of its
  non-empty cells parse as numbers, so free-text columns are never mangled.
* **Text-safe columns** — anything named like `phone`, `id`, `code`, `zip`,
  `电话`, `身份证`, `账号`... is never coerced.

## Sample

```bash
python make_sample.py      # writes messy.xlsx + messy_gbk.csv
python clean.py messy.xlsx --dedupe
```

```
OK  messy.xlsx -> messy_clean.xlsx
  [Sales] rows 8 -> 4, cols 5, dupes 1
```

## Need this at scale?

The free tool handles one file at a time and the common cases. If you have a
folder of exports, a rule that has to run every day, or a pipeline to plug this
into, open a
[custom-work issue](https://github.com/DaoYewochengla/csvfix/issues/new?template=custom-job.yml)
with the file shape and the result you want. You get a quote first, then a
working result to look at before any payment.

## License

MIT — see [LICENSE](LICENSE).
