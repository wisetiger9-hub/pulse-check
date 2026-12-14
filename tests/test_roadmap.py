import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pulse_check import (
    DEFAULT_EXPECTED_STATUSES,
    EndpointReport,
    export_csv,
    load_urls_file,
    parse_expected_statuses,
    probe_once,
)


class TestExpectedStatusCodes(unittest.TestCase):
    def test_default_accepts_success_and_redirect_range(self):
        self.assertIn(200, parse_expected_statuses(None))
        self.assertIn(399, parse_expected_statuses(None))
        self.assertNotIn(404, parse_expected_statuses(None))
        self.assertEqual(parse_expected_statuses(None), DEFAULT_EXPECTED_STATUSES)

    def test_parses_custom_status_codes(self):
        self.assertEqual(parse_expected_statuses("201, 200,201"), (200, 201))

    def test_rejects_invalid_status_codes(self):
        for value in ("", "abc", "99", "600", "200,,201"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_expected_statuses(value)

    @patch("pulse_check.urllib.request.build_opener")
    def test_custom_status_code_can_be_accepted(self, build_opener):
        response = MagicMock()
        response.status = 201
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        build_opener.return_value.open.return_value = response

        ok, _, error = probe_once("http://127.0.0.1/example", 1.0, (201,))
        self.assertTrue(ok)
        self.assertIsNone(error)

    @patch("pulse_check.urllib.request.build_opener")
    def test_unlisted_status_code_is_rejected(self, build_opener):
        response = MagicMock()
        response.status = 201
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        build_opener.return_value.open.return_value = response

        ok, _, error = probe_once("http://127.0.0.1/example", 1.0, (200,))
        self.assertFalse(ok)
        self.assertIn("201", error)


class TestUrlFileInput(unittest.TestCase):
    def test_reads_urls_ignoring_blank_and_comment_lines(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "urls.txt"
            path.write_text(
                "# endpoints\n\nhttps://example.com/health\n  http://127.0.0.1:8000/ready  \n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_urls_file(str(path)),
                [
                    "https://example.com/health",
                    "http://127.0.0.1:8000/ready",
                ],
            )

    def test_rejects_invalid_url_with_line_number(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "urls.txt"
            path.write_text("https://example.com\nftp://example.com\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "第 2 行"):
                load_urls_file(str(path))

    def test_rejects_empty_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "urls.txt"
            path.write_text("# no endpoints\n\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "没有可用的 URL"):
                load_urls_file(str(path))

    def test_reports_missing_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = str(Path(temp_dir) / "missing.txt")
            with self.assertRaisesRegex(ValueError, "无法读取"):
                load_urls_file(missing)


class TestCsvExport(unittest.TestCase):
    def test_exports_headers_and_rows_with_excel_friendly_encoding(self):
        report = EndpointReport(
            url="https://example.com/health",
            requests=3,
            success_rate=66.7,
            avg_ms=12.3,
            p95_ms=15.0,
            min_ms=10.0,
            max_ms=15.0,
            status="DEGRADED",
            failed_requests=1,
            errors=["HTTP 503", "请求超时"],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "report.csv"
            export_csv([report], str(path))
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\\xef\\xbb\\xbf"))
            with path.open(encoding="utf-8-sig", newline="") as csv_file:
                rows = list(csv.DictReader(csv_file))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], report.url)
        self.assertEqual(rows[0]["status"], "DEGRADED")
        self.assertEqual(rows[0]["failed_requests"], "1")
        self.assertEqual(rows[0]["errors"], "HTTP 503 | 请求超时")

    def test_exports_empty_report_list_with_headers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "empty.csv"
            export_csv([], str(path))
            with path.open(encoding="utf-8-sig", newline="") as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader)
                rows = list(reader)
        self.assertIn("url", header)
        self.assertEqual(rows, [])



class TestCliRoadmapOptions(unittest.TestCase):
    @patch("pulse_check.benchmark_url")
    @patch("pulse_check.print_table")
    def test_file_input_and_custom_status_are_passed_to_probe(
        self, mock_print, mock_benchmark
    ):
        mock_benchmark.return_value = EndpointReport(
            url="https://example.com", requests=1, success_rate=100.0,
            avg_ms=1.0, p95_ms=1.0, min_ms=1.0, max_ms=1.0,
            status="HEALTHY", failed_requests=0, errors=[],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            urls_path = Path(temp_dir) / "urls.txt"
            urls_path.write_text("https://example.com\\n", encoding="utf-8")
            with patch("sys.argv", [
                "pulse-check", "-f", str(urls_path), "--expected-status", "200,201"
            ]):
                from pulse_check import main
                self.assertEqual(main(), 0)
        mock_benchmark.assert_called_once_with(
            "https://example.com", 5, 5.0, (200, 201)
        )

    @patch("pulse_check.benchmark_url")
    @patch("pulse_check.print_table")
    def test_csv_option_writes_requested_file(self, mock_print, mock_benchmark):
        mock_benchmark.return_value = EndpointReport(
            url="https://example.com", requests=1, success_rate=100.0,
            avg_ms=1.0, p95_ms=1.0, min_ms=1.0, max_ms=1.0,
            status="HEALTHY", failed_requests=0, errors=[],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = str(Path(temp_dir) / "result.csv")
            with patch("sys.argv", [
                "pulse-check", "https://example.com", "--csv", csv_path
            ]):
                from pulse_check import main
                self.assertEqual(main(), 0)
            self.assertTrue(Path(csv_path).is_file())
            self.assertIn("https://example.com", Path(csv_path).read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()

