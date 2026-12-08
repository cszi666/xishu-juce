# -*- coding: utf-8 -*-
"""图表推荐：不调用模型，按结果集形状决定，省一次调用也更容易解释。"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

NUMERIC_TYPES = (int, float, Decimal)


def _is_number(v) -> bool:
    return isinstance(v, NUMERIC_TYPES) and not isinstance(v, bool)


def _is_date_like(values: list) -> bool:
    for v in values[:5]:
        if isinstance(v, (dt.date, dt.datetime)):
            return True
    for v in values[:5]:
        if isinstance(v, str) and len(v) >= 7 and v[4] in "-/" and v[:4].isdigit():
            return True
    return False


CHART_WORDS = (
    ("bar", ("柱状图", "柱形图", "条形图", "柱子")),
    ("line", ("折线图", "折线", "趋势线", "曲线图")),
    ("pie", ("饼图", "饼状图", "扇形图")),
    ("map", ("地图", "省级地图", "热力地图")),
)


def detect_preference(question: str) -> str | None:
    """从问题里识别用户点名的图表类型。"""
    for ctype, words in CHART_WORDS:
        if any(w in question for w in words):
            return ctype
    return None


def recommend(columns: list[str], rows: list[list], question: str = "",
              preferred: str | None = None) -> dict | None:
    """默认按结果形状推荐；用户点名了图表类型就优先满足。"""
    spec = _recommend_default(columns, rows, question)
    return _apply_preference(spec, preferred or detect_preference(question), rows)


def _apply_preference(spec: dict | None, preferred: str | None, rows: list[list]) -> dict | None:
    if not spec or not preferred:
        return spec
    if preferred == "map":
        # 用户点名要地图：多指标时只保留第一个（地图一个色阶只能表达一个值）
        if spec.get("x") and spec.get("y"):
            spec["y"] = spec["y"][:1]
            spec["type"] = "map"
        return spec
    if preferred == "pie":
        # 饼图要求单一数值序列、且类别不能太多
        if len(spec.get("y") or []) == 1 and len(rows) <= 12:
            spec["type"] = "pie"
    elif preferred in {"bar", "line"}:
        if spec.get("x"):
            spec["type"] = preferred
    return spec


def _recommend_default(columns: list[str], rows: list[list], question: str = "") -> dict | None:
    if not rows or not columns:
        return None
    # 分组列是中国省份、且有数值列 → 直接用地图
    if len(columns) >= 2 and looks_like_provinces([row[0] for row in rows]):
        numeric = [c for c in columns[1:] if any(isinstance(row[i + 1], (int, float)) and not isinstance(row[i + 1], bool)
                                                  for row in rows for i in [columns.index(c) - 1])]
        if len(numeric) == 1:
            return {"type": "map", "x": columns[0], "y": [numeric[0]],
                    "title": question or f"{numeric[0]}的地区分布"}

    numeric_cols = []
    for idx, _ in enumerate(columns):
        sample = [r[idx] for r in rows if idx < len(r) and r[idx] is not None][:10]
        if sample and all(_is_number(v) for v in sample):
            numeric_cols.append(idx)
    if not numeric_cols:
        return None

    cat_cols = [i for i in range(len(columns)) if i not in numeric_cols]
    y = [columns[i] for i in numeric_cols[-1:]]
    y_all = [columns[i] for i in numeric_cols]
    title = (question or "查询结果")[:26]

    # 单值指标卡
    if len(columns) == 1 and len(rows) <= 3:
        return {"type": "bar", "x": columns[0], "y": y, "title": title}

    if cat_cols:
        x_idx = cat_cols[0]
        x_values = [r[x_idx] for r in rows]
        n = len(rows)
        if _is_date_like(x_values) and n > 2:
            return {"type": "line", "x": columns[x_idx], "y": y, "title": title}
        if n <= 6 and len(numeric_cols) == 1 and _looks_like_share(rows, numeric_cols[0]):
            return {"type": "pie", "x": columns[x_idx], "y": y, "title": title}
        return {"type": "bar", "x": columns[x_idx], "y": y_all[:2], "title": title}

    # 全是数值：把第一列当类目轴画折线
    if len(columns) >= 2:
        return {"type": "line", "x": columns[0], "y": y_all[1:2], "title": title}
    return {"type": "bar", "x": columns[0], "y": y, "title": title}


def _looks_like_share(rows: list[list], idx: int) -> bool:
    values = [r[idx] for r in rows if isinstance(r[idx], NUMERIC_TYPES)]
    if not values:
        return False
    total = sum(float(v) for v in values)
    if total <= 0:
        return False
    return abs(total - 100) < 1.5 or abs(total - 1) < 0.01
PROVINCES = {
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江", "上海", "江苏",
    "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东", "广西",
    "海南", "重庆", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏",
    "新疆", "台湾", "香港", "澳门",
}


def looks_like_provinces(values: list) -> bool:
    """列值大多是中国省级行政区时，值得用地图展示。"""
    items = [str(v).strip() for v in values if v is not None and str(v).strip()]
    if not items:
        return False
    hits = sum(1 for v in items
               if v[:3] in PROVINCES or v[:2] in PROVINCES or city_to_province(v))
    return hits / len(items) >= 0.7
# 主要城市 → 省级行政区（让"城市"列也能落到地图上）
CITY_TO_PROVINCE = {
    "北京": "北京", "上海": "上海", "天津": "天津", "重庆": "重庆",
    "广州": "广东", "深圳": "广东", "东莞": "广东", "佛山": "广东", "珠海": "广东",
    "杭州": "浙江", "宁波": "浙江", "温州": "浙江", "绍兴": "浙江",
    "南京": "江苏", "苏州": "江苏", "无锡": "江苏", "常州": "江苏", "南通": "江苏",
    "成都": "四川", "绵阳": "四川", "德阳": "四川",
    "武汉": "湖北", "宜昌": "湖北", "襄阳": "湖北",
    "西安": "陕西", "咸阳": "陕西",
    "长沙": "湖南", "株洲": "湖南",
    "郑州": "河南", "洛阳": "河南",
    "济南": "山东", "青岛": "山东", "烟台": "山东", "潍坊": "山东",
    "合肥": "安徽", "芜湖": "安徽",
    "福州": "福建", "厦门": "福建", "泉州": "福建",
    "南昌": "江西", "赣州": "江西",
    "石家庄": "河北", "唐山": "河北", "保定": "河北",
    "太原": "山西", "大同": "山西",
    "沈阳": "辽宁", "大连": "辽宁", "鞍山": "辽宁",
    "长春": "吉林", "吉林": "吉林",
    "哈尔滨": "黑龙江", "大庆": "黑龙江",
    "昆明": "云南", "大理": "云南",
    "贵阳": "贵州", "遵义": "贵州",
    "南宁": "广西", "桂林": "广西", "柳州": "广西",
    "海口": "海南", "三亚": "海南",
    "兰州": "甘肃", "西宁": "青海", "银川": "宁夏", "乌鲁木齐": "新疆",
    "拉萨": "西藏", "呼和浩特": "内蒙古", "包头": "内蒙古",
}


def city_to_province(name: str) -> str | None:
    """城市名 → 省名；不是已知城市返回 None。"""
    key = str(name).strip()
    return CITY_TO_PROVINCE.get(key) or CITY_TO_PROVINCE.get(key.rstrip("市"))