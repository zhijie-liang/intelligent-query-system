import unittest
import importlib
import os
from unittest.mock import patch

from app.api import ask
from app.graph import graph
from app.nodes import execute_sql, validate_generated_sql
from app.schemas import AskRequest
from app.sql_guard import SQLValidationError, validate_sql


class SqlGuardTests(unittest.TestCase):
    def test_accepts_select_and_adds_future_time_bound(self):
        sql = validate_sql(
            "SELECT DATE(search_time) AS day, COUNT(*) AS total "
            "FROM search_log GROUP BY DATE(search_time)"
        )

        self.assertIn("CURRENT_TIMESTAMP", sql.upper())
        self.assertIn("FROM (SELECT * FROM search_log", sql)

    def test_normalizes_aliases_with_or_without_model_alias(self):
        plain = validate_sql(
            "SELECT title, downloads FROM doc "
            "WHERE publish_year = 2024 ORDER BY downloads DESC LIMIT 10"
        )
        aliased = validate_sql(
            "SELECT title, downloads AS 下载量 FROM doc "
            "WHERE publish_year = 2024 ORDER BY downloads DESC LIMIT 10"
        )

        self.assertEqual(plain, aliased)
        self.assertIn("title AS `文献标题`", plain)
        self.assertIn("downloads AS `下载量`", plain)

    def test_updates_order_by_when_projection_alias_is_normalized(self):
        sql = validate_sql(
            "SELECT behavior_type AS 行为类型, COUNT(*) AS 记录数量 "
            "FROM user_behavior GROUP BY behavior_type ORDER BY 记录数量 DESC"
        )

        self.assertIn("COUNT(*) AS `行为次数`", sql)
        self.assertIn("ORDER BY `行为次数` DESC", sql)
        self.assertNotIn("ORDER BY 记录数量", sql)

    def test_preserves_left_join_when_filtering_search_log(self):
        sql = validate_sql(
            "SELECT u.name, COUNT(s.id) AS total "
            "FROM app_user u LEFT JOIN search_log s ON s.user_id = u.id "
            "GROUP BY u.name"
        )

        self.assertIn("LEFT JOIN (SELECT * FROM search_log", sql)
        self.assertIn("CURRENT_TIMESTAMP", sql.upper())

    def test_adds_future_time_bound_to_user_behavior(self):
        sql = validate_sql(
            "SELECT behavior_type, COUNT(*) FROM user_behavior GROUP BY behavior_type"
        )

        self.assertIn("FROM (SELECT * FROM user_behavior", sql)
        self.assertIn("CURRENT_TIMESTAMP", sql.upper())

    def test_rejects_data_modification(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("DELETE FROM doc")

    def test_rejects_multiple_statements(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("SELECT title FROM doc; DELETE FROM doc")

    def test_rejects_locking_select(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("SELECT title FROM doc FOR UPDATE")

    def test_rejects_file_export(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("SELECT title INTO OUTFILE '/tmp/export.csv' FROM doc")

    def test_rejects_side_effect_function(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("SELECT SLEEP(10) FROM doc")

    def test_rejects_tables_outside_business_schema(self):
        with self.assertRaises(SQLValidationError):
            validate_sql("SELECT user FROM mysql.user")

    def test_keeps_cte_and_filters_its_source_table(self):
        sql = validate_sql(
            "WITH daily AS (SELECT DATE(search_time) AS day FROM search_log) "
            "SELECT day FROM daily"
        )

        self.assertIn("WITH daily AS", sql)
        self.assertIn("CURRENT_TIMESTAMP", sql.upper())

    def test_graph_validates_before_database_execution(self):
        node_names = set(graph.get_graph().nodes)
        self.assertIn("validate_sql", node_names)
        self.assertLess(
            list(graph.get_graph().nodes).index("validate_sql"),
            list(graph.get_graph().nodes).index("execute_sql"),
        )

    def test_validate_node_marks_sql_as_checked(self):
        result = validate_generated_sql({"sql": "SELECT title, downloads FROM doc"})

        self.assertTrue(result["sql_validated"])
        self.assertIn("downloads AS `下载量`", result["sql"])

    def test_execute_node_refuses_unvalidated_sql(self):
        with self.assertRaises(SQLValidationError):
            execute_sql({"sql": "DELETE FROM doc"})

    def test_llm_uses_zero_temperature_and_fixed_seed(self):
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"}):
            llm_module = importlib.import_module("app.llm")

        self.assertEqual(llm_module.llm.temperature, 0)
        self.assertEqual(llm_module.llm.seed, 42)

    def test_api_returns_safe_message_for_rejected_sql(self):
        with patch("app.api.graph.invoke", side_effect=SQLValidationError("internal detail")):
            result = ask(AskRequest(question="问题"))

        self.assertEqual(result["error_type"], "sql_invalid")
        self.assertNotIn("internal detail", result["message"])


if __name__ == "__main__":
    unittest.main()
