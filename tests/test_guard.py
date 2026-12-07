# -*- coding: utf-8 -*-
"""护栏测试：这是整个项目最不能出问题的一层。"""
import pytest

from app.guard import validate

TABLES = ["sales", "courses"]


@pytest.mark.parametrize("sql", [
    'SELECT 区域, SUM(金额) FROM sales GROUP BY 1',
    'WITH t AS (SELECT * FROM sales) SELECT COUNT(*) FROM t',
    'select count(distinct 渠道) from sales',
    'SELECT date_trunc(\'month\', CAST(下单日期 AS TIMESTAMP)) AS m, COUNT(*) FROM sales GROUP BY 1',
])
def test_allowed_queries(sql):
    result = validate(sql, TABLES)
    assert result["ok"], result["reason"]


@pytest.mark.parametrize("sql", [
    "DROP TABLE sales",
    "DELETE FROM sales",
    "INSERT INTO sales VALUES (1)",
    "UPDATE sales SET 金额 = 0",
    "CREATE TABLE x AS SELECT * FROM sales",
    "ATTACH 'other.db'",
    "PRAGMA database_list",
    "COPY sales TO 'out.csv'",
    "SELECT * FROM sales; DROP TABLE sales",
])
def test_dangerous_statements_blocked(sql):
    assert not validate(sql, TABLES)["ok"]


def test_unknown_table_blocked():
    result = validate("SELECT * FROM secret_table", TABLES)
    assert not result["ok"]
    assert "不在当前数据源" in result["reason"]


def test_file_functions_blocked():
    for sql in [
        "SELECT * FROM read_csv_auto('C:/Windows/win.ini')",
        "SELECT * FROM read_parquet('/etc/passwd')",
        "SELECT * FROM glob('*')",
    ]:
        assert not validate(sql, TABLES)["ok"], sql


def test_cross_database_blocked():
    assert not validate("SELECT * FROM other.main.sales", TABLES)["ok"]


def test_unknown_function_blocked():
    result = validate("SELECT uuid() FROM sales", TABLES)
    assert not result["ok"]
    assert "白名单" in result["reason"]


def test_limit_is_injected():
    result = validate("SELECT * FROM sales", TABLES)
    assert result["ok"]
    assert "LIMIT 500" in result["sql"].upper()


def test_markdown_fence_stripped():
    result = validate('```sql\nSELECT COUNT(*) FROM sales\n```', TABLES)
    assert result["ok"]
    assert result["sql"].upper().startswith("SELECT")
