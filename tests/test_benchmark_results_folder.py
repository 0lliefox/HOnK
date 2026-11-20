"""A build saves its timings from any working directory.

Up to v1.6.0 the timings went to benchmarking/results relative to the working directory, made with os.mkdir, which
cannot make the missing parent: a build run outside the repository (the release job runs in a directory of its own)
failed at its very end, after the export was written (Comet 2890922 and 2890923, 20 Nov 2026), and the job's clean-up
removed the export with the rest of its directory.
"""
import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from benchmarking.benchmark import Benchmark  # noqa: E402


def test_timings_are_saved_from_a_directory_without_benchmarking():
    elsewhere = tempfile.mkdtemp()                      # no benchmarking/ here
    timing = Benchmark("test_results_folder")
    timing.add_row(0, "load", 1.5)
    cwd = os.getcwd()
    os.chdir(elsewhere)
    try:
        timing.to_csv(filename="benchmark_HOnK-test", data_length=False, append=True)
    finally:
        os.chdir(cwd)
    path = os.path.join(elsewhere, "benchmarking", "results", "benchmark_HOnK-test.csv")
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["id", "load"] and rows[1] == ["0", "1.5"]
