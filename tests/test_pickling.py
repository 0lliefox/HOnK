"""A build's cached results go to its own config's cache folder, from any working directory.

Up to v1.6.0 the folder was read from config.yaml in the working directory: a build run elsewhere (the release job
runs in a directory of its own) stopped at its first cache write, and builds with configs of their own shared the
repository's .cache, each reading what an earlier one had written.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from tools.pickling import PickleManager  # noqa: E402


def test_a_cache_goes_to_the_builds_own_folder_from_any_working_directory():
    folder = os.path.join(tempfile.mkdtemp(), "cache")
    elsewhere = tempfile.mkdtemp()                       # no config.yaml here
    cwd = os.getcwd()
    os.chdir(elsewhere)
    try:
        manager = PickleManager(True, cache_dir=folder)
        manager.save("supporting_files/kb/WordNet.nt", {"x": 1})
        assert manager.load("supporting_files/kb/WordNet.nt") == {"x": 1}
    finally:
        os.chdir(cwd)
    assert os.listdir(folder) == ["WordNet.pkl"] and not os.path.exists(os.path.join(elsewhere, ".cache"))
