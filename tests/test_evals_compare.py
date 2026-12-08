# -*- coding: utf-8 -*-
"""评测判定的数值容差：避免"没四舍五入"或"小数/百分数"被误判为答错。"""
from app.evals import same_result


def res(cols, rows):
    return {"columns": cols, "rows": rows}


def test_rounding_difference_passes():
    assert same_result(res(["平均金额"], [[106.9523]]), res(["平均金额"], [[106.95]]))


def test_percent_vs_ratio_passes():
    assert same_result(res(["占比"], [[0.2016]]), res(["占比"], [[20.16]]))
    assert same_result(res(["占比"], [[20.16]]), res(["占比"], [[0.2016]]))


def test_clearly_wrong_value_fails():
    assert not same_result(res(["平均金额"], [[120.5]]), res(["平均金额"], [[106.95]]))


def test_row_order_does_not_matter():
    a = res(["区域", "金额"], [["华东", 100.0], ["华南", 200.0]])
    b = res(["区域", "金额"], [["华南", 200.0], ["华东", 100.0]])
    assert same_result(a, b)


def test_column_count_must_match():
    assert not same_result(res(["a"], [[1]]), res(["a", "b"], [[1, 2]]))


def test_row_count_must_match():
    assert not same_result(res(["a"], [[1], [2]]), res(["a"], [[1]]))


def test_text_must_match():
    assert not same_result(res(["区域"], [["华东"]]), res(["区域"], [["华南"]]))


def test_none_and_numbers():
    assert same_result(res(["a"], [[None]]), res(["a"], [[None]]))
    assert not same_result(res(["a"], [[None]]), res(["a"], [[0]]))


def test_date_precision_mismatch_counts_as_same():
    assert same_result(res(["月份"], [["2025-06"]]), res(["月份"], [["2025-06-01"]]))
    assert same_result(res(["月份"], [["2025/6"]]), res(["月份"], [["2025-06-01"]]))
    assert not same_result(res(["月份"], [["2025-06"]]), res(["月份"], [["2025-07"]]))
    assert not same_result(res(["月份"], [["2025-06"]]), res(["月份"], [["2026-06"]]))


def test_extra_columns_still_pass():
    """模型多返回一列不算错（按列名取标准答案的子集比较）。"""
    assert same_result(res(["课程", "成绩", "年级"], [["A", 90.0, "大一"]]),
                       res(["课程", "成绩"], [["A", 90.0]]))


def test_missing_gold_column_fails():
    """模型少了标准答案需要的列 → 不通过。"""
    assert not same_result(res(["课程"], [["A"]]), res(["课程", "成绩"], [["A", 90.0]]))


def test_same_count_different_names_ok():
    """列数相同、只是列名不同，值一致视为通过（别名不影响结论）。"""
    assert same_result(res(["金额合计"], [[100.0]]), res(["金额"], [[100.0]]))
