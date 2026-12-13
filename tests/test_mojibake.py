"""Mojibake repair regression tests. Run: python tests/test_mojibake.py"""
import csv as _csv
import io as _io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from clean import repair_mojibake as fix  # noqa: E402


def mojibake(text):
    """Simulate GBK bytes decoded as latin-1, the classic 乱码."""
    return text.encode("gbk").decode("latin-1")


CASES = ["姓名", "张三", "备注", "金额(万元)", "收货地址"]


def main():
    fails = []
    for raw in CASES:
        got = fix(mojibake(raw))
        if got != raw:
            fails.append(f"moji {raw!r}: got {got!r} want {raw!r}")
    # already-correct text must pass through untouched (no false positives)
    for keep in ["姓名", "客户,金额", "Müller", "José", "1234.5", "N/A", "", "OK"]:
        if fix(keep) != keep:
            fails.append(f"false positive on {keep!r}: {fix(keep)!r}")
    # multi-column row, parsed as CSV like the tool does
    row = next(_csv.reader(_io.StringIO(mojibake("张三,1234.50,已付"))))
    got_row = [fix(c) for c in row]
    if got_row != ["张三", "1234.50", "已付"]:
        fails.append(f"row repair: got {got_row!r}")
    if fails:
        print("FAIL")
        for f in fails:
            print(" -", f)
        return 1
    print(f"OK {len(CASES)} mojibake cases + passthrough guards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
