
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from ingestion import refresh_telemetry_marts as refresh


class TestTelemetryMartRefresh(unittest.TestCase):

    @patch.object(refresh.subprocess, "Popen")
    def test_successful_refresh(self, mock_popen):
        mock_popen.return_value.wait.return_value = 0

        self.assertTrue(refresh.refresh_marts())
        mock_popen.assert_called_once()

    @patch.object(refresh.subprocess, "Popen")
    def test_failed_refresh(self, mock_popen):
        mock_popen.return_value.wait.return_value = 1

        self.assertFalse(refresh.refresh_marts())

    @patch.object(refresh, "terminate_process_tree")
    @patch.object(refresh.subprocess, "Popen")
    def test_refresh_timeout(self, mock_popen, mock_cleanup):
        mock_popen.return_value.wait.side_effect = (
            subprocess.TimeoutExpired(
                cmd="dbt",
                timeout=300,
            )
        )

        mock_cleanup.return_value = True

        self.assertFalse(refresh.refresh_marts())
        mock_cleanup.assert_called_once_with(
            mock_popen.return_value
        )

    @patch.object(refresh, "terminate_process_tree")
    @patch.object(refresh.subprocess, "Popen")
    def test_timeout_cleanup_failure(
        self, mock_popen, mock_cleanup
    ):
        mock_popen.return_value.wait.side_effect = (
            subprocess.TimeoutExpired(
                cmd="dbt",
                timeout=300,
            )
        )

        mock_cleanup.return_value = False

        with self.assertRaises(RuntimeError):
            refresh.refresh_marts()

    @patch.object(refresh.subprocess, "Popen")
    def test_process_start_failure(self, mock_popen):
        mock_popen.side_effect = OSError(
            "Process start failed"
        )

        self.assertFalse(refresh.refresh_marts())

    @patch.object(refresh.subprocess, "Popen")
    def test_correct_model_selection(self, mock_popen):
        mock_popen.return_value.wait.return_value = 0

        refresh.refresh_marts()

        command = mock_popen.call_args.args[0]

        self.assertIn("mart_container_latest", command)
        self.assertIn("mart_spoilage_risk", command)

        self.assertNotIn(
            "mart_commodity_price_dashboard",
            command,
        )

    @patch.object(refresh, "RefreshLock")
    @patch.object(refresh.time, "sleep")
    @patch.object(refresh, "refresh_marts")
    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--interval", "60",
        "--cycles", "3",
    ])
    def test_three_successful_cycles(
        self, mock_refresh, mock_sleep, mock_lock
    ):
        mock_lock.return_value.acquire.return_value = True
        mock_refresh.return_value = True

        self.assertEqual(refresh.main(), 0)
        self.assertEqual(mock_refresh.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

        mock_lock.return_value.release.assert_called_once()

    @patch.object(refresh, "RefreshLock")
    @patch.object(refresh.time, "sleep")
    @patch.object(refresh, "refresh_marts")
    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--cycles", "3",
    ])
    def test_failure_then_recovery(
        self, mock_refresh, mock_sleep, mock_lock
    ):
        mock_lock.return_value.acquire.return_value = True
        mock_refresh.side_effect = [False, True, True]

        self.assertEqual(refresh.main(), 1)
        self.assertEqual(mock_refresh.call_count, 3)

        mock_lock.return_value.release.assert_called_once()

    @patch.object(refresh, "RefreshLock")
    @patch.object(refresh, "refresh_marts")
    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--cycles", "3",
    ])
    def test_keyboard_interrupt(
        self, mock_refresh, mock_lock
    ):
        mock_lock.return_value.acquire.return_value = True
        mock_refresh.side_effect = KeyboardInterrupt

        self.assertEqual(refresh.main(), 130)

        mock_lock.return_value.release.assert_called_once()

    @patch.object(refresh, "RefreshLock")
    @patch.object(refresh, "refresh_marts")
    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
    ])
    def test_duplicate_instance_blocked(
        self, mock_refresh, mock_lock
    ):
        mock_lock.return_value.acquire.return_value = False

        self.assertEqual(refresh.main(), 1)
        mock_refresh.assert_not_called()

    def test_lock_acquire_and_release(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "refresh.lock"

            lock = refresh.RefreshLock(path)

            try:
                self.assertTrue(lock.acquire())
            finally:
                lock.release()

            second_lock = refresh.RefreshLock(path)

            try:
                self.assertTrue(second_lock.acquire())
            finally:
                second_lock.release()

    @patch.object(refresh.subprocess, "run")
    def test_process_tree_termination(self, mock_run):
        process = MagicMock()
        process.pid = 12345
        process.poll.return_value = None

        mock_run.return_value.returncode = 0

        self.assertTrue(
            refresh.terminate_process_tree(process)
        )

        command = mock_run.call_args.args[0]

        self.assertIn("taskkill.exe", command)
        self.assertIn("12345", command)
        self.assertIn("/T", command)
        self.assertIn("/F", command)

    @patch.object(refresh, "RefreshLock")
    @patch.object(refresh, "refresh_marts")
    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--cycles", "3",
    ])
    def test_cleanup_failure_stops_loop(
        self, mock_refresh, mock_lock
    ):
        mock_lock.return_value.acquire.return_value = True

        mock_refresh.side_effect = RuntimeError(
            "Cleanup unconfirmed"
        )

        self.assertEqual(refresh.main(), 1)
        mock_refresh.assert_called_once()

        mock_lock.return_value.release.assert_called_once()

    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--interval", "10",
    ])
    def test_invalid_interval(self):
        with self.assertRaises(SystemExit) as context:
            refresh.main()

        self.assertEqual(context.exception.code, 2)

    @patch("sys.argv", [
        "refresh_telemetry_marts.py",
        "--cycles", "-1",
    ])
    def test_invalid_cycle_count(self):
        with self.assertRaises(SystemExit) as context:
            refresh.main()

        self.assertEqual(context.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
