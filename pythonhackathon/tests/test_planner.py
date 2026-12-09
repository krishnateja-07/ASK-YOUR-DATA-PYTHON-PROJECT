"""Unit tests for core.fallback_parser and core.planner."""

import unittest

from core.fallback_parser import parse_question
from core.planner import _sanitize_plan

COLUMNS = [
    "date", "region", "city", "product",
    "sales_rep", "units_sold", "unit_price", "revenue",
    "discount_pct", "customer_rating", "returned", "notes",
]

DTYPES = {
    "date": "datetime",
    "region": "text",
    "city": "text",
    "product": "text",
    "sales_rep": "text",
    "units_sold": "integer",
    "unit_price": "float",
    "revenue": "float",
    "discount_pct": "float",
    "customer_rating": "float",
    "returned": "boolean",
    "notes": "text",
}

SAMPLES = {"region": ["North", "South", "East", "West", "Central"], "city": ["Mumbai", "Delhi"]}


class TestPlanner(unittest.TestCase):
    def q(self, question, ctx=None):
        return parse_question(question, COLUMNS, context=ctx, dtypes=DTYPES, sample_values=SAMPLES)

    def test_meta_operations(self):
        self.assertEqual(self.q("How many rows and columns are there?")["operation"], "shape")
        self.assertEqual(self.q("Which columns have missing values?")["operation"], "missing")
        self.assertEqual(self.q("Describe the data types")["operation"], "describe")
        self.assertEqual(self.q("Show me duplicate rows")["operation"], "duplicates")
        self.assertEqual(self.q("Give me an executive summary")["operation"], "summary")

    def test_aggregations(self):
        p = self.q("What is the average revenue?")
        self.assertEqual(p["operation"], "mean")
        self.assertIn("revenue", p["columns"])

        p2 = self.q("What is the total units sold?")
        self.assertEqual(p2["operation"], "sum")
        self.assertIn("units_sold", p2["columns"])

    def test_group_by_and_entity_filter(self):
        p = self.q("What is the average revenue per region?")
        self.assertEqual(p["operation"], "group_agg")
        self.assertEqual(p["group_by"], "region")
        self.assertEqual(p["agg_func"], "mean")

        p2 = self.q("What is the total revenue in Mumbai?")
        self.assertEqual(p2["operation"], "sum")
        self.assertEqual(p2["filter_col"], "city")
        self.assertEqual(p2["filter_val"], "Mumbai")

    def test_top_bottom_and_sort(self):
        p = self.q("Show the top 5 products by revenue")
        self.assertEqual(p["operation"], "top_n")
        self.assertEqual(p["n"], 5)
        self.assertEqual(p["sort_col"], "revenue")

        p2 = self.q("Bottom 3 by units_sold")
        self.assertEqual(p2["operation"], "bottom_n")
        self.assertEqual(p2["n"], 3)

        p3 = self.q("Order by units_sold descending")
        self.assertEqual(p3["operation"], "sort")
        self.assertEqual(p3["sort_col"], "units_sold")
        self.assertFalse(p3["ascending"])

    def test_filters(self):
        p = self.q("Show rows where revenue > 10000")
        self.assertEqual(p["operation"], "filter")
        self.assertEqual(p["filter_col"], "revenue")
        self.assertEqual(p["filter_op"], ">")
        self.assertEqual(p["filter_val"], 10000)

        p2 = self.q("Show rows where city contains Mumbai")
        self.assertEqual(p2["operation"], "filter")
        self.assertEqual(p2["filter_op"], "contains")

        p3 = self.q("Filter region = North")
        self.assertEqual(p3["operation"], "filter")
        self.assertEqual(p3["filter_col"], "region")
        self.assertEqual(p3["filter_op"], "==")
        self.assertEqual(p3["filter_val"], "north")

    def test_charts_and_correlation(self):
        self.assertEqual(self.q("Plot revenue by region as a bar chart")["chart_type"], "bar")
        self.assertEqual(self.q("Line chart of revenue over date")["chart_type"], "line")
        self.assertEqual(self.q("Pie chart of revenue by region")["chart_type"], "pie")
        self.assertEqual(self.q("Show a histogram of revenue")["chart_type"], "histogram")
        self.assertEqual(self.q("Scatter plot of revenue vs units_sold")["chart_type"], "scatter")
        self.assertEqual(self.q("What is the correlation between revenue and units_sold?")["operation"], "correlation")

    def test_sanitize_plan_whitelists_columns(self):
        dirty = {
            "operation": "filter",
            "columns": ["revenue", "nonexistent"],
            "filter_col": "CITY",
            "sort_col": "hacked",
            "group_by": "Region",
            "x_col": None,
            "y_col": None,
        }
        clean = _sanitize_plan(dirty, COLUMNS)
        self.assertEqual(clean["columns"], ["revenue"])
        self.assertEqual(clean["filter_col"], "city")
        self.assertIsNone(clean["sort_col"])
        self.assertEqual(clean["group_by"], "region")


if __name__ == "__main__":
    unittest.main()
