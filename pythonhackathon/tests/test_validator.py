"""Unit tests for core.validator."""

import unittest

from core.validator import sanitize_column_names, validate_csv

VALID_CSV = "name,age,city\nAlice,30,Mumbai\nBob,25,Delhi\n"
SEMICOLON_CSV = "name;age;city\nAlice;30;Mumbai\nBob;25;Delhi\n"
PIPE_CSV = "name|age|city\nAlice|30|Mumbai\nBob|25|Delhi\n"


class TestValidator(unittest.TestCase):
    def test_valid_csv_accepted(self):
        res = validate_csv(VALID_CSV.encode("utf-8"), "data.csv")
        self.assertTrue(res.valid, res.error)
        self.assertEqual(res.num_rows, 2)
        self.assertEqual(res.num_cols, 3)

    def test_non_csv_rejected(self):
        res = validate_csv(VALID_CSV.encode("utf-8"), "data.txt")
        self.assertFalse(res.valid)
        self.assertEqual(res.error_code, "INVALID_EXTENSION")

    def test_uppercase_extension_accepted(self):
        res = validate_csv(VALID_CSV.encode("utf-8"), "REPORT.CSV")
        self.assertTrue(res.valid)

    def test_empty_file_rejected(self):
        res = validate_csv(b"", "data.csv")
        self.assertFalse(res.valid)
        self.assertEqual(res.error_code, "EMPTY_FILE")

    def test_file_over_4mb_rejected(self):
        big = b"a,b,c\n" + b"longlonglongvalue,longlonglongvalue,longlonglongvalue\n" * 90_000
        res = validate_csv(big, "big.csv")
        self.assertFalse(res.valid)
        self.assertEqual(res.error_code, "FILE_TOO_LARGE")

    def test_semicolon_and_pipe_delimiters(self):
        self.assertEqual(validate_csv(SEMICOLON_CSV.encode("utf-8"), "a.csv").delimiter, ";")
        self.assertEqual(validate_csv(PIPE_CSV.encode("utf-8"), "a.csv").delimiter, "|")

    def test_header_only_rejected(self):
        res = validate_csv(b"name,age,city\n", "data.csv")
        self.assertFalse(res.valid)
        self.assertEqual(res.error_code, "NO_DATA_ROWS")

    def test_duplicate_columns_warning(self):
        res = validate_csv(b"name,name,age\nAlice,Smith,30\n", "data.csv")
        self.assertTrue(res.valid)
        self.assertTrue(any("duplicate" in w.lower() for w in res.warnings))

    def test_latin1_and_utf8_bom_accepted(self):
        latin = "name,city\nJosé,São Paulo\n".encode("latin-1")
        self.assertTrue(validate_csv(latin, "latin.csv").valid)
        bom = "\ufeffname,age\nAlice,30\n".encode("utf-8-sig")
        self.assertTrue(validate_csv(bom, "bom.csv").valid)

    def test_sanitize_column_names(self):
        res = sanitize_column_names(["  name ", "", "name", "city"])
        self.assertEqual(res[0], "name")
        self.assertTrue(res[1])
        self.assertEqual(len(set(res)), len(res))


if __name__ == "__main__":
    unittest.main()
