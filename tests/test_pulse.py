import io
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

from pulse_check import (
    benchmark_url,
    calculate_p95,
    probe_once,
    print_table,
    validate_options,
    validate_url,
    main,
)


class TestCalculateP95(unittest.TestCase):
    def test_p95_single_value(self):
        self.assertEqual(calculate_p95([120.5]), 120.5)

    def test_p95_uses_nearest_rank(self):
        data = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
        self.assertEqual(calculate_p95(data), 100.0)

    def test_p95_is_order_independent(self):
        self.assertEqual(calculate_p95([30.0, 10.0, 20.0]), 30.0)

    def test_p95_rejects_empty_data(self):
        with self.assertRaises(ValueError):
            calculate_p95([])


class TestValidation(unittest.TestCase):
    def test_rejects_zero_negative_or_non_integer_count(self):
        for count in (0, -1, 1.5, True):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    validate_options(count, 1.0)

    def test_rejects_non_positive_or_infinite_timeout(self):
        for timeout in (0, -1, float("inf"), float("nan"), "1", True, None):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ValueError):
                    validate_options(1, timeout)

    def test_rejects_invalid_urls(self):
        for url in ("", "example.com", "ftp://example.com", "http://",
                    "https://user:secret@example.com", "https://example.com/a b"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_url(url)


    def test_rejects_invalid_port(self):
        for url in ("http://example.com:99999", "http://example.com:abc"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_url(url)

    def test_accepts_ipv6_literal(self):
        validate_url("http://[::1]:8080/health")

    def test_benchmark_rejects_zero_count(self):
        with self.assertRaises(ValueError):
            benchmark_url("https://example.com", 0, 1.0)

    def test_rejects_excessive_count(self):
        with self.assertRaises(ValueError):
            validate_options(1001, 1.0)


class TestProbeOnce(unittest.TestCase):
    @patch("pulse_check.urllib.request.build_opener")
    def test_successful_response(self, mock_urlopen):
        # urlopen 返回的对象会被 with 语句进入；让 __enter__ 返回同一个响应，
        # 这样测试中的 status 与真实 HTTPResponse 的使用方式一致。
        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        mock_urlopen.return_value.open.return_value = response

        ok, elapsed, error = probe_once("https://example.com", 1.0)

        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertIsNone(error)

    @patch("pulse_check.urllib.request.build_opener")
    def test_http_error_is_reported(self, mock_urlopen):
        mock_urlopen.return_value.open.side_effect = urllib.error.HTTPError(
            "https://example.com", 503, "Service Unavailable", {}, None
        )

        ok, elapsed, error = probe_once("https://example.com", 1.0)

        self.assertFalse(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertIn("503", error)


    @patch("pulse_check.urllib.request.build_opener")
    def test_redirect_response_is_reachable_without_following(self, mock_urlopen):
        mock_urlopen.return_value.open.side_effect = urllib.error.HTTPError(
            "https://example.com", 302, "Found",
            {"Location": "https://other.example/"}, None
        )

        ok, elapsed, error = probe_once("https://example.com", 1.0)

        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertIsNone(error)

    @patch("pulse_check.urllib.request.build_opener")
    def test_http_error_response_is_closed(self, mock_urlopen):
        http_error = urllib.error.HTTPError(
            "https://example.com", 503, "Service Unavailable", {}, None
        )
        with patch.object(http_error, "close", wraps=http_error.close) as close:
            mock_urlopen.return_value.open.side_effect = http_error
            ok, _, error = probe_once("https://example.com", 1.0)
        self.assertFalse(ok)
        self.assertIn("503", error)
        close.assert_called_once()

    @patch("pulse_check.urllib.request.build_opener")
    def test_timeout_is_reported(self, mock_urlopen):
        mock_urlopen.return_value.open.side_effect = TimeoutError()

        ok, elapsed, error = probe_once("https://example.com", 0.01)

        self.assertFalse(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(error, "请求超时")


class TestBenchmark(unittest.TestCase):
    @patch("pulse_check.probe_once")
    def test_report_separates_success_and_failure(self, mock_probe):
        mock_probe.side_effect = [
            (True, 10.0, None),
            (False, 20.0, "请求超时"),
            (True, 30.0, None),
        ]

        report = benchmark_url("https://example.com", 3, 1.0)

        self.assertEqual(report.requests, 3)
        self.assertEqual(report.success_rate, 66.7)
        self.assertEqual(report.failed_requests, 1)
        self.assertEqual(report.status, "DEGRADED")
        self.assertEqual(report.avg_ms, 20.0)
        self.assertEqual(report.errors, ["请求超时"])

    @patch("pulse_check.probe_once")
    def test_report_is_down_when_all_requests_fail(self, mock_probe):
        mock_probe.return_value = (False, 10.0, "请求超时")

        report = benchmark_url("https://example.com", 2, 1.0)

        self.assertEqual(report.status, "DOWN")
        self.assertEqual(report.success_rate, 0.0)
        self.assertIsNone(report.avg_ms)
        self.assertEqual(report.failed_requests, 2)
        self.assertEqual(report.errors, ["请求超时"])


class TestPrintTable(unittest.TestCase):
    @patch("pulse_check.probe_once")
    def test_table_includes_min_and_max_latency(self, mock_probe):
        mock_probe.side_effect = [
            (True, 12.0, None),
            (True, 28.0, None),
        ]
        report = benchmark_url("https://example.com", 2, 1.0)
        output = io.StringIO()
        with redirect_stdout(output):
            print_table([report])

        self.assertIn("MIN(ms)", output.getvalue())
        self.assertIn("MAX(ms)", output.getvalue())
        self.assertIn("12.0", output.getvalue())
        self.assertIn("28.0", output.getvalue())



class TestCliVersion(unittest.TestCase):
    def test_version_flag_prints_version_and_exits(self):
        output = io.StringIO()
        with patch("sys.argv", ["pulse-check", "--version"]):
            with redirect_stdout(output):
                with self.assertRaises(SystemExit) as exc:
                    main()
        self.assertEqual(exc.exception.code, 0)
        self.assertIn("PulseCheck 0.1.0", output.getvalue())


class TestCliExitStatus(unittest.TestCase):
    @patch("pulse_check.benchmark_url")
    @patch("pulse_check.print_table")
    def test_returns_zero_when_all_targets_are_healthy(self, mock_print, mock_benchmark):
        healthy = MagicMock()
        healthy.status = "HEALTHY"
        mock_benchmark.return_value = healthy
        with patch("sys.argv", ["pulse_check.py", "https://example.com"]):
            self.assertEqual(main(), 0)

    @patch("pulse_check.benchmark_url")
    @patch("pulse_check.print_table")
    def test_returns_one_when_any_target_is_not_healthy(self, mock_print, mock_benchmark):
        healthy = MagicMock()
        healthy.status = "HEALTHY"
        degraded = MagicMock()
        degraded.status = "DEGRADED"
        mock_benchmark.side_effect = [healthy, degraded]
        with patch("sys.argv", [
            "pulse_check.py", "https://example.com", "https://example.org"
        ]):
            self.assertEqual(main(), 1)


class _LocalHandler(BaseHTTPRequestHandler):
    ok_hits = 0

    def do_GET(self):
        if self.path == "/ok":
            type(self).ok_hits += 1
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


class TestLocalHttpIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _LocalHandler.ok_hits = 0
        cls.server = HTTPServer(("127.0.0.1", 0), _LocalHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = "http://127.0.0.1:{}".format(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_real_local_http_request(self):
        ok, elapsed, error = probe_once(self.base_url + "/ok", 2.0)
        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertIsNone(error)

    def test_redirect_is_reported_without_following_location(self):
        before = _LocalHandler.ok_hits
        ok, elapsed, error = probe_once(self.base_url + "/redirect", 2.0)
        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertIsNone(error)
        self.assertEqual(_LocalHandler.ok_hits, before)

    def test_benchmark_against_local_http_server(self):
        report = benchmark_url(self.base_url + "/ok", 3, 2.0)
        self.assertEqual(report.requests, 3)
        self.assertEqual(report.success_rate, 100.0)
        self.assertEqual(report.status, "HEALTHY")

if __name__ == "__main__":
    unittest.main()
