# -*- coding: utf-8 -*-
"""Generate messy test files for csvfix."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment

wb = Workbook()
ws = wb.active
ws.title = "Sales"
ws["A1"] = "2026 Q1 销售明细"          # title row
ws.merge_cells("A1:E1")
ws["A3"] = "区域"; ws["B3"] = "客户"; ws["C3"] = "金额"; ws["D3"] = "日期"; ws["E3"] = "金额"  # dup col name
ws.merge_cells("A3:A4")                 # merged header
ws["B4"] = "客户"; ws["C4"] = "金额"; ws["D4"] = "日期"; ws["E4"] = "金额"
rows = [
    ["华东", "  ACME 公司 ", "1,200.50", "2026-01-05", "12.5%"],
    [None, "Beta Ltd", "￥3,400", "2026-01-06", "8%"],
    [None, "Beta Ltd", "￥3,400", "2026-01-06", "8%"],   # duplicate
    ["", "", "", "", ""],                                 # blank
    ["华北", "Gamma", "  900 ", "2026/02/11", "0.5"],
    ["华北", None, None, None, None],
]
r = 5
for row in rows:
    for c, v in enumerate(row, start=1):
        ws.cell(row=r, column=c, value=v)
    r += 1
wb.save("messy.xlsx")

# GBK csv with junk header lines
csv_text = "报表导出 2026-03\n\n姓名,电话,金额,备注\n张三,13800000001,\"1,000\", 老客户 \n李四,13800000002,2500,\n李四,13800000002,2500,\n"
open("messy_gbk.csv", "w", encoding="gbk", newline="").write(csv_text)
print("written messy.xlsx / messy_gbk.csv")
