"""图表类型推荐。

根据结果集结构推荐展示方式，逻辑放后端而非前端的原因：
这是对"数据结构"的判断，可单独测试、可解释，且渲染层不必重复实现。
"""

from __future__ import annotations

import datetime as dt
import decimal
from typing import Any, Literal

ChartType = Literal["table", "bar", "line"]

# 列名里出现这些词，基本可判定是时间列
_DATE_HINTS = ("日期", "时间", "date", "time", "day", "月份", "年份")


def _is_number(value: Any) -> bool:
    """是否为数值。bool 是 int 的子类，必须排除，否则 True/False 会被当数值。"""
    return isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool)


def _looks_like_date(column_name: str, samples: list[Any]) -> bool:
    """列名或样本值像日期。"""
    if any(hint in str(column_name).lower() for hint in _DATE_HINTS):
        return True

    values = [v for v in samples if v is not None][:3]
    if not values:
        return False
    # 全部样本都是 date/datetime 对象
    if all(isinstance(v, (dt.date, dt.datetime)) for v in values):
        return True
    # 或都是形如 2026-11-25 的字符串
    return all(isinstance(v, str) and len(v) >= 8 and v[:4].isdigit() for v in values)


def recommend_chart(columns: list[str], rows: list[list[Any]]) -> ChartType:
    """根据结果集结构推荐图表类型。"""
    # 0 行、单列，没有可画的内容
    if not columns or len(columns) < 2 or not rows:
        return "table"

    # 除首列外是否有数值列；没有数值就没什么可画的
    has_numeric = any(
        _is_number(row[col_index])
        for col_index in range(1, len(columns))
        for row in rows[:10]
        if col_index < len(row)
    )
    if not has_numeric:
        return "table"

    # 首列是时间 -> 时间序列，折线图
    if _looks_like_date(columns[0], [row[0] for row in rows[:5]]):
        return "line"

    distinct = len({str(row[0]) for row in rows if row})

    # 明细类：列数 >= 3 且首列几乎全唯一（如 标题/作者/下载量），
    # 首列是标识符而不是分类维度，画柱状图没有意义，退回表格
    if len(columns) >= 3 and distinct >= max(10, len(rows) * 0.8):
        return "table"

    # 类别聚合：分类取值有限 -> 柱状图
    return "bar" if 1 <= distinct <= 30 else "table"


__all__ = ["ChartType", "recommend_chart"]