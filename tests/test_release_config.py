"""The v1.6.1 release build's configuration (slurm/make_release_config.py): the repository's config.yaml with only
the job's own database, port, paths and output name; no clustering."""
import os
import subprocess
import sys
import tempfile

import yaml

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)


def test_the_release_config_is_the_repositorys_with_the_jobs_overrides():
    out = os.path.join(tempfile.mkdtemp(), "config_used.yaml")
    subprocess.run([sys.executable, os.path.join(REPO, "slurm", "make_release_config.py"),
                    os.path.join(REPO, "config.yaml"), out, "25123", "/repo", "/work"], check=True, capture_output=True)
    with open(out) as f:
        cfg = yaml.safe_load(f)
    assert cfg["database"]["dbname"] == "honk_v161" and cfg["database"]["port"] == "25123"
    assert cfg["clustering"]["enabled"] is False
    assert cfg["turtle_export"]["output_file"] == "HOnK-v1-6-1.nt"
    assert cfg["local_files"]["cache"] == "/work/cache"
    assert cfg["local_files"]["conceptnet"] == "/repo/supporting_files/kb/ConceptNet/assertions.csv"
