"""CSV 导出：UTF-8 BOM + 公式注入防护，供打卡导出等接口复用。

分层位置：基础设施层纯函数。
依赖方向：只依赖标准库，被 api 层调用。
关键约束：
- 写 \ufeff BOM，Excel 打开中文不乱码；
- 以 = + - @ 开头的单元格前置单引号，避免被当公式执行（高级 CSV 注入防护）；
- 单元格里的换行/引号交给 csv.writer 正确转义，不手工拼接。
"""

from __future__ import annotations

import csv
import io

from flask import Response


def csv_safe(val) -> str:
    """把单元格转成安全文本：危险前缀加单引号，None 转空串。"""
    text = "" if val is None else str(val)
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def build_csv_response(headers: list[str], rows: list[list], filename: str) -> Response:
    """生成带 BOM 的 CSV 响应，Content-Type 为 text/csv; charset=utf-8。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([csv_safe(col) for col in row])
    return Response(
        buf.getvalue().encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
