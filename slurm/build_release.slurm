#!/bin/bash
# =============================================================================
# The v1.6.1 release: a full build from sources into a job-private Postgres (database honk_v161), then the export and a
# dump of the database, in RELEASE_OUT/build_<job>/ with their SHA-256 sums. Nothing else uses that Postgres: it is
# created in this job and removed at the end. The build runs in a directory of its own (RELEASE_OUT/run_<job>, cold
# cache), so it can run beside other jobs from the same checkout. SEED is the string-hash seed (PYTHONHASHSEED),
# recorded. The checkout is the submit directory; EXPECTED, if given, is the commit it must be at.
#
# Submit from the repository root (SLURM writes its logs to ./logs):
#   mkdir -p logs && SEED=0 RELEASE_OUT=/nobackup/.../results EXPECTED=<commit> sbatch --mem=256G slurm/build_release.slurm
# =============================================================================
#SBATCH --account=comet_honkstar
#SBATCH --partition=default_free
#SBATCH --job-name=honk_v161
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=48:00:00
#SBATCH --output=logs/build_%j.out
#SBATCH --error=logs/build_%j.out
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=o.fox3@newcastle.ac.uk
set -euo pipefail
WT=$SLURM_SUBMIT_DIR
ROOT=${RELEASE_OUT:?set RELEASE_OUT to the results directory}
OUT=$ROOT/build_$SLURM_JOB_ID
WORK=$ROOT/run_$SLURM_JOB_ID
export PYTHONHASHSEED=${SEED:?set SEED, the string-hash seed}

module load Miniforge
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate honk_py314   # Python 3.14 (tools/environment.py); pg_env (3.10) built v2.0.0 before 18 Nov 2026
export PYTHONNOUSERSITE=1 LD_LIBRARY_PATH=$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}

cd "$WT"
[ -z "${EXPECTED:-}" ] || [ "$(git rev-parse --short=7 HEAD)" = "$EXPECTED" ] || { echo "FAIL: not at $EXPECTED"; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "FAIL: tracked changes"; exit 1; }
[ ! -e "$WORK" ] || { echo "FAIL: $WORK exists"; exit 1; }
mkdir -p "$OUT" "$WORK"
echo "start $(date -Is) on $(hostname), HOnK $(git rev-parse HEAD), PYTHONHASHSEED=$PYTHONHASHSEED" | tee "$OUT/provenance.txt"

PORT=$((25000 + SLURM_JOB_ID % 1000))
# The cluster lives on the node's own disk, /scratch (slurm/start_postgres.sh: not on /nobackup, a network file system).
PGROOT=$(mktemp -d "/scratch/honk_pg_${SLURM_JOB_ID}_XXXX")
PG=$PGROOT/data
# The cluster is thrown away, so it is stopped at once: a fast stop first checkpoints up to 32 GB of buffers, which
# can outlast the 30 s Slurm allows between SIGTERM and SIGKILL on a cancel, leaving the directory behind.
trap 'pg_ctl -D "$PG" stop -m immediate > /dev/null || true; rm -rf "$PGROOT" "$WORK"' EXIT
echo "postgres port $PORT data $PG on $(hostname)" | tee -a "$OUT/provenance.txt"
# A private, throwaway database (removed at the end of this job), so durability is not needed: PostgreSQL's
# non-durable settings for populating a database, and a buffer cache big enough to keep the tables in memory
# (the first run spent 3.4 h on GeoNames' row-by-row lookups at the default 128 MB). No setting changes a result.
bash "$WT/slurm/start_postgres.sh" "$PG" $PORT "shared_buffers = 32GB" "maintenance_work_mem = 2GB" "fsync = off" \
    "synchronous_commit = off" "full_page_writes = off" "wal_level = minimal" "max_wal_senders = 0" \
    "max_wal_size = 32GB" "checkpoint_timeout = 1h"
psql -h localhost -p $PORT -d postgres -U fox -c "CREATE DATABASE honk_v161;"
python3 slurm/make_release_config.py config.yaml "$OUT/config_used.yaml" $PORT "$WT" "$WORK"

cd "$WORK"
python3 -u "$WT/build_ontology.py" --config "$OUT/config_used.yaml" 2>&1 | tee "$OUT/build.log"

echo "build done $(date -Is)" | tee -a "$OUT/provenance.txt"
# The curated layer's inputs from this build (curated_layer/README.md, step 1 and the WordNet cache), before the
# job's clean-up removes the database and the cache: its synonym and form edges, read-only, and the parsed synsets.
PGOPTIONS='-c default_transaction_read_only=on' psql -h localhost -p $PORT -U fox -d honk_v161 -c "\copy (select \
r.relation_type, r.source, a.term, a.part_of_speech, a.sense, b.term, b.part_of_speech, b.sense, r.weight from \
relations r join concepts a on a.id=r.start_concept_id join concepts b on b.id=r.end_concept_id where r.relation_type \
in ('eq','Synonym','synonyms','FormOf','form_of','alt_of')) to '$OUT/db_syn_edges.tsv' with (format csv, delimiter \
E'\t', header true)"
cp "$WORK/cache/synset_data_with_sense_relations.pkl" "$OUT/"
pg_dump -h localhost -p $PORT -U fox -Fc honk_v161 > "$OUT/honk_v161.pgdump"
mv ontologies/HOnK-v1-6-1.nt "$OUT/"
find . -maxdepth 3 -name '*benchmark*HOnK-v1-6-1*' -newer "$OUT/config_used.yaml" -exec cp {} "$OUT/" \;
(cd "$OUT" && sha256sum HOnK-v1-6-1.nt honk_v161.pgdump db_syn_edges.tsv synset_data_with_sense_relations.pkl > SHA256SUMS)
gzip -k -1 "$OUT/HOnK-v1-6-1.nt"
(cd "$OUT" && sha256sum HOnK-v1-6-1.nt.gz >> SHA256SUMS && cat SHA256SUMS)
echo "ALL DONE $(date -Is)" | tee -a "$OUT/provenance.txt"
