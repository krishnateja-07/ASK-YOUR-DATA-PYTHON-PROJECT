"""Unit tests for core.dataset, core.executor, core.profiler, core.charts, and core.summarizer."""

import inspect
import math
import unittest

import core.executor as executor_mod
from core.dataset import Dataset
from core.executor import execute_plan
from core.profiler import profile_dataset
from core.summarizer import generate_summary

SAMPLE_CSV = """region,product,revenue,units,date
North,Laptop,1000.0,10,2024-01-01
South,Phone,2000.0,20,2024-01-02
East,Laptop,1500.0,15,2024-01-03
North,Monitor,3000.0,30,2024-01-04
South,Phone,2500.0,25,2024-01-05
East,Monitor,,5,2024-01-06
West,Laptop,800.0,8,2024-01-07
"""


class TestExecutor(unittest.TestCase):
    def setUp(self):
        self.ds = Dataset.from_csv_text(SAMPLE_CSV, filename="test.csv")

    def test_shape_and_profile(self):
        res = execute_plan({"operation": "shape"}, self.ds)
        self.assertIn("7 rows", res.answer)
        prof = profile_dataset(self.ds)
        self.assertEqual(prof["num_rows"], 7)
        self.assertEqual(prof["num_cols"], 5)
        self.assertIn("revenue", prof["numeric_cols"])

    def test_missing_detection(self):
        res = execute_plan({"operation": "missing"}, self.ds)
        self.assertIsNotNone(res.rows)
        self.assertEqual(res.rows[0][0], "revenue")

    def test_aggregations(self):
        res_sum = execute_plan({"operation": "sum", "columns": ["revenue"]}, self.ds)
        self.assertTrue(math.isclose(res_sum.scalar, 10800.0, rel_tol=1e-4))

        res_mean = execute_plan({"operation": "mean", "columns": ["revenue"]}, self.ds)
        self.assertTrue(math.isclose(res_mean.scalar, 1800.0, rel_tol=1e-4))

        res_max = execute_plan({"operation": "max", "columns": ["units"]}, self.ds)
        self.assertEqual(res_max.scalar, 30.0)

    def test_filter_and_top_n(self):
        res = execute_plan(
            {"operation": "filter", "filter_col": "revenue", "filter_op": ">", "filter_val": 1500},
            self.ds,
        )
        self.assertEqual(res.total_rows, 3)

        top = execute_plan({"operation": "top_n", "n": 2, "sort_col": "revenue", "ascending": False}, self.ds)
        self.assertEqual(len(top.rows), 2)
        self.assertEqual(top.rows[0][2], 3000.0)

        # Ensure chart labels & data align even when some rows have None
        top_all = execute_plan({"operation": "top_n", "n": 10, "sort_col": "revenue", "ascending": False}, self.ds)
        self.assertEqual(
            len(top_all.chart_spec["labels"]),
            len(top_all.chart_spec["datasets"][0]["data"]),
        )

    def test_group_agg_and_chart(self):
        grp = execute_plan(
            {"operation": "group_agg", "group_by": "region", "agg_func": "sum", "columns": ["revenue"]},
            self.ds,
        )
        self.assertIsNotNone(grp.chart_spec)
        north_row = [r for r in grp.rows if r[0] == "North"][0]
        self.assertEqual(north_row[2], "4,000")

        chart_res = execute_plan(
            {"operation": "chart", "chart_type": "bar", "x_col": "region", "y_col": "revenue"},
            self.ds,
        )
        self.assertIsNotNone(chart_res.chart_spec)
        self.assertTrue(chart_res.chart_b64)

    def test_correlation_and_summary(self):
        corr = execute_plan({"operation": "correlation", "x_col": "units", "y_col": "revenue"}, self.ds)
        self.assertTrue(corr.scalar > 0.99)

        summary = generate_summary(self.ds)
        self.assertGreaterEqual(len(summary["sections"]), 6)

    def test_explorer_search_sort_paginate(self):
        exp = self.ds.explore(search="Laptop", sort_col="units", sort_dir="desc", page=1, page_size=10)
        self.assertEqual(exp["total_rows"], 3)
        self.assertEqual(exp["rows"][0][3], "15")

    def test_no_exec_or_eval_in_executor(self):
        source = inspect.getsource(executor_mod)
        self.assertNotIn("exec(", source)
        self.assertNotIn("eval(", source)


if __name__ == "__main__":
    unittest.main()
