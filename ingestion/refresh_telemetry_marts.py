
"""Safely refresh AtmoSync telemetry marts in PostgreSQL."""

import argparse
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import msvcrt


ROOT = Path(__file__).resolve().parents[1]

DBT_RUNNER = ROOT / "ingestion" / "run_dbt_postgresql.py"

LOCK_FILE = ROOT / "logs" / "telemetry_refresh.lock"

REFRESH_TIMEOUT = 300

MODELS = [
    "mart_container_latest",
    "mart_spoilage_risk",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

log = logging.getLogger("atmosync_refresh")


class RefreshLock:
    """Prevent duplicate local refresh instances."""

    def __init__(self, path):
        self.path = path
        self.handle = None

    def acquire(self):
        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.handle = open(self.path, "a+b")

        try:
            self.handle.seek(0)

            msvcrt.locking(
                self.handle.fileno(),
                msvcrt.LK_NBLCK,
                1,
            )

            return True

        except OSError:
            self.handle.close()
            self.handle = None
            return False

    def release(self):
        if self.handle is None:
            return

        try:
            self.handle.seek(0)

            msvcrt.locking(
                self.handle.fileno(),
                msvcrt.LK_UNLCK,
                1,
            )

        finally:
            self.handle.close()
            self.handle = None


def terminate_process_tree(process):
    """Attempt to terminate the runner and its descendants."""

    if process.poll() is not None:
        return False

    log.warning(
        "Terminating process tree for PID %s",
        process.pid,
    )

    try:
        result = subprocess.run(
            [
                "taskkill.exe",
                "/PID",
                str(process.pid),
                "/T",
                "/F",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )

        process.wait(timeout=15)

        if result.returncode != 0:
            log.error("Process tree cleanup could not be confirmed")
            return False

        log.info("Process tree termination completed")
        return True

    except (OSError, subprocess.TimeoutExpired):
        log.exception("Process tree cleanup failed")
        return False


def refresh_marts():
    """Execute one telemetry mart refresh."""

    started_at = time.monotonic()

    command = [
        sys.executable,
        str(DBT_RUNNER),
        "run",
        "--select",
        *MODELS,
    ]

    log.info("Starting telemetry mart refresh")

    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )

    except OSError as exc:
        log.error(
            "Unable to start dbt runner: %s",
            exc,
        )
        return False

    try:
        return_code = process.wait(
            timeout=REFRESH_TIMEOUT
        )

        elapsed = time.monotonic() - started_at

        if return_code == 0:
            log.info(
                "Refresh successful in %.2f seconds",
                elapsed,
            )
            return True

        log.error(
            "Refresh failed with exit code %s",
            return_code,
        )
        return False

    except subprocess.TimeoutExpired:
        log.error(
            "Refresh exceeded the %s-second timeout",
            REFRESH_TIMEOUT,
        )

        if not terminate_process_tree(process):
            raise RuntimeError(
                "Cleanup unconfirmed. Manual inspection required."
            )

        return False

    except KeyboardInterrupt:
        log.warning("Active refresh interrupted")

        if not terminate_process_tree(process):
            raise RuntimeError(
                "Cleanup unconfirmed. Manual inspection required."
            )

        raise


def main():
    parser = argparse.ArgumentParser(
        description="Safely refresh telemetry marts"
    )

    parser.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Seconds to wait between refresh attempts",
    )

    parser.add_argument(
        "--cycles",
        type=int,
        default=3,
        help="Number of cycles; 0 means unlimited",
    )

    args = parser.parse_args()

    if args.interval < 30:
        parser.error("Interval must be at least 30 seconds")

    if args.cycles < 0:
        parser.error("Cycles cannot be negative")

    lock = RefreshLock(LOCK_FILE)

    if not lock.acquire():
        log.error(
            "Unable to acquire refresh lock. "
            "Another instance may be running."
        )
        return 1

    attempted = 0
    successful = 0
    failed = 0
    interrupted = 0
    exit_code = 0

    log.info("AtmoSync telemetry refresh started")
    log.info("Process ID: %s", os.getpid())
    log.info("Refresh interval: %s seconds", args.interval)
    log.info("Models: %s", ", ".join(MODELS))

    try:
        while args.cycles == 0 or attempted < args.cycles:

            attempted += 1

            log.info("Starting cycle %s", attempted)

            try:
                if refresh_marts():
                    successful += 1
                else:
                    failed += 1
                    exit_code = 1

            except KeyboardInterrupt:
                interrupted += 1
                raise

            except RuntimeError as exc:
                failed += 1
                exit_code = 1
                log.critical("%s", exc)
                break

            if args.cycles != 0 and attempted >= args.cycles:
                break

            log.info(
                "Waiting %s seconds before next refresh",
                args.interval,
            )

            time.sleep(args.interval)

    except KeyboardInterrupt:
        log.info("Refresh stopped by user")
        exit_code = 130

    finally:
        lock.release()

        log.info("Attempted cycles: %s", attempted)
        log.info("Successful refreshes: %s", successful)
        log.info("Failed refreshes: %s", failed)
        log.info("Interrupted refreshes: %s", interrupted)
        log.info("Refresh lock released")
        log.info("AtmoSync telemetry refresh stopped")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
