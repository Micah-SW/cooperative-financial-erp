#!/usr/bin/env python3
"""
Standalone E2E Test Suite Runner.

Ethiopian Women's Cooperative ERP (~150 members, ETB currency)
Opaque-Box Requirement-Driven 4-Tier Test Suite.

Usage:
    python backend/tests/e2e/run_e2e_tests.py [options]

Options:
    --tier {1,2,3,4,all}     Run tests for specific Tier (default: all)
    --milestone {m1,m2,m3,m4,m5,all}  Run tests for specific Milestone (default: all)
    --target-url URL         Target live HTTP server (e.g. http://localhost:8000)
    -v, --verbose            Enable verbose output
    -k EXPRESSION            Filter test names by keyword expression
"""

import argparse
import os
import sys
import time
from pathlib import Path

import pytest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run E2E Test Suite for Ethiopian Women's Cooperative ERP",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "all"],
        default="all",
        help="Test tier to execute: 1 (Features), 2 (Boundaries), 3 (Combos), 4 (Real-World), all (default: all)",
    )
    parser.add_argument(
        "--milestone",
        choices=["m1", "m2", "m3", "m4", "m5", "all"],
        default="all",
        help="Milestone to execute: m1, m2, m3, m4, m5, all (default: all)",
    )
    parser.add_argument(
        "--target-url",
        type=str,
        default=None,
        help="Target base URL of running backend server (e.g. http://localhost:8000)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose test output",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all test tiers (alias for --tier all)",
    )
    parser.add_argument(
        "-k",
        type=str,
        default=None,
        help="Pytest keyword expression to filter tests",
    )

    args = parser.parse_args()
    if args.all:
        args.tier = "all"

    # Configure environment
    if args.target_url:
        os.environ["TEST_API_URL"] = args.target_url
        mode_desc = f"Live HTTP Server ({args.target_url})"
    else:
        os.environ.pop("TEST_API_URL", None)
        mode_desc = "In-Process ASGI Transport (FastAPI App)"

    # Base test directory
    e2e_dir = Path(__file__).resolve().parent

    print("=" * 78)
    print("  Ethiopian Women's Cooperative ERP — E2E Test Suite Runner")
    print("  Opaque-Box Requirement-Driven 4-Tier Verification")
    print("=" * 78)
    print(f"  Execution Mode : {mode_desc}")
    print(f"  Target Tier    : Tier {args.tier.upper()}")
    print(f"  Milestone Filter: {args.milestone.upper()}")
    print(f"  Test Directory : {e2e_dir}")
    print("=" * 78)

    # Build pytest argument list
    pytest_args = [str(e2e_dir)]

    if args.verbose:
        pytest_args.append("-v")
    else:
        pytest_args.append("-q")

    # Marker filtering
    markers = []
    if args.tier != "all":
        markers.append(f"tier{args.tier}")
    if args.milestone != "all":
        markers.append(args.milestone)

    if markers:
        marker_expr = " and ".join(markers)
        pytest_args.extend(["-m", marker_expr])

    if args.k:
        pytest_args.extend(["-k", args.k])

    # Suppress internal pytest cache in read-only setups if needed
    pytest_args.append("-o")
    pytest_args.append("asyncio_mode=auto")

    start_time = time.time()
    exit_code = pytest.main(pytest_args)
    duration = time.time() - start_time

    print("\n" + "=" * 78)
    if exit_code == 0:
        verdict = "ALL PASS — SUITE READY & VERIFIED"
    else:
        verdict = f"TEST EXECUTION FINISHED WITH CODE: {exit_code}"
    print(f"  Result: {verdict} ({duration:.2f}s)")
    print("=" * 78)

    return int(exit_code)


if __name__ == "__main__":
    sys.exit(main())
