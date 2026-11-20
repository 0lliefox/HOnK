"""Write the configuration of the v1.6.1 release build (slurm/build_release.slurm): the repository's config.yaml with
only the job-specific overrides.
  python slurm/make_release_config.py SRC.yaml OUT.yaml PORT REPO WORK
The repository's files are read by absolute path (REPO) and the cache is WORK/cache, so the build runs in its own
directory WORK from a cold cache. Refuses any database name but honk_v161 (the build drops and recreates its tables)."""
import os
import sys

import yaml

src, out, port, repo, work = sys.argv[1:6]
with open(src) as f:
    cfg = yaml.safe_load(f)

for key, value in cfg["local_files"].items():
    if isinstance(value, str) and not os.path.isabs(value):
        cfg["local_files"][key] = os.path.join(repo, value)
cfg["local_files"]["cache"] = os.path.join(work, "cache")

cfg["database"].update(dbname="honk_v161", user="fox", host="localhost", port=str(port))
cfg["general"]["show_stats"] = False             # counting the in-memory store takes ~1 h and changes nothing
cfg["turtle_export"]["output_file"] = "HOnK-v1-6-1.nt"
cfg["turtle_export"]["convert"] = False
# Bulk insertion at 25k rows, as the v2.0.0 release (same conflict keys as row-by-row; buffers flush per source).
cfg["db_config"]["bulk_insert"] = True
cfg["db_config"]["batch_size"] = 25000
# v1.6.1: no cluster copying, database mode, HOnK's mappings applied.
assert cfg["clustering"]["enabled"] is False
assert cfg["db_config"]["clear_db_on_start"] is True and cfg["db_config"]["unique_source"] is False
assert cfg["general"]["mode"] == "db" and cfg["general"]["normalisation"] == "full"
assert cfg["database"]["dbname"] == "honk_v161"

with open(out, "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print(f"wrote {out}: db {cfg['database']['dbname']} port {port} -> ontologies/{cfg['turtle_export']['output_file']}")
