# <img src="honk_logo.svg" style="height:80px; width: auto;" alt="Logo: Credits to Oliver Robert Fox (2024)" /> HOnK (Hub Ontology for Knowledge)

HOnK combines several knowledge bases into one ontology, to help [LaSSI](https://github.com/0lliefox/LaSSI) resolve
word types.

## Status

This is **HOnK v1.6.1** (tag `v1.6.1`). It corrects errors in v1.6.0's loaders, mappings and export (Wiktionary,
WordNet, GeoNames, ConceptNet and Parmenides) and adds no knowledge source. Clustering is off (`clustering.enabled:
false`): in v1.6.0 it copied every relation of a cluster to every pair of its members.

- **Release graph:** `HOnK-v1-6-1.nt`, 11,114,121,564 bytes, SHA-256
  `c96bde4ee10f48572f515505944d20e2a5686228b434ae1c36816e6b02125d55`. `slurm/build_release.slurm` builds it from
  sources, using the configuration that `slurm/make_release_config.py` writes.
- **Curated layer:** `HOnK-v1-6-1-curated-layer.nt`, built from the release as in
  [`curated_layer/README.md`](curated_layer/README.md). That README describes the method with v1.6.0's figures.
- **Readers:** LaSSI v4.5 reads this release.
- **Tests:** the fixes' tests are in `tests/`, e.g. `test_geonames_v161.py`, `test_wiktionary_v161.py`,
  `test_no_cluster_copying.py` and `test_one_statement_per_fact.py`.

## Setting up

PostgreSQL needs a database and user (Linux: `sudo apt install postgresql`; macOS: `brew install postgresql`):

```postgresql
create database ontology_db;
create user fox with encrypted password 'drowssap';
grant all privileges on database ontology_db to fox;
\c ontology_db fox
grant all on schema public to fox;
```

Fetch the knowledge bases (Parmenides, ConceptNet, Wiktionary, WordNet, GeoNames) with `./download_knowledge.sh`.
The files used in the experiments are also on [OSF](https://osf.io/8mqs4/?view_only=282c38027c8043d5abd76a98001c31fa).
Then install and build. The release was built under Python 3.14.10 (Unicode 16.0), in the conda environment
`honk_py314` that `slurm/build_release.slurm` activates. What counts as a letter and how text changes case come from
the interpreter's Unicode database, so build under Python 3.14 to reproduce the release graph. `pyproject.toml` allows
3.10 or later, and v1.6.1 does not check the version. The experiment job scripts in `slurm/` (`honk_array.slurm` and
the performance and scalability jobs) activate `pg_env`, Python 3.10.19 (Unicode 13.0).

```bash
pip install .
build-ontology                                   # or: build-ontology --config custom_config.yaml --run-id 0
```

## Pipeline

[`build_ontology.py`](build_ontology.py) runs the build, configured by [`config.yaml`](config.yaml). In `db` mode it
uses PostgreSQL, the default and the release's mode; in `graph` mode it uses an in-memory RDF store (`oxigraph` or
`rdf`). The stages are:

1. **Ingestion:** loaders in [`knowledge_bases/`](knowledge_bases/) write concepts, relations, properties and URLs.
   A concept is keyed by term, part of speech and sense.
2. **Clustering:** groups concepts that share external URLs. It is off in v1.6.1.
3. **Graph construction:** rows become RDF triples, with HOnK's part-of-speech classes.
4. **Serialisation:** N-Triples (`.nt`), or Turtle through `rapper` (`tools/install_raptor.sh` builds it into
   `./raptor`).
5. **Benchmarking:** each stage's wall time and peak memory, in `benchmarking/results/`.

The main `config.yaml` keys are `general.sources`, `general.mode`, `general.normalisation` (`full`, `raw` or
`canonicalise`), `graph.type`, `clustering.enabled` and `turtle_export`.

## Evaluation and experiments

- **Evaluation:** [`evaluator/`](evaluator/) (`honk_evaluator.py`) compares HOnK with a ConceptNet-only baseline on
  100 test sentences. It works at three tiers: graph metrics, embedding similarity, and LLMs as judges.
- **Fidelity audit:** [`evaluator/FIDELITY_LABELLING.md`](evaluator/FIDELITY_LABELLING.md) describes it.
- **Version:** these describe the v1.5.0 evaluation.
- **Running the evaluator:** run it from `evaluator/` with the repository root on `PYTHONPATH`, since `evaluator/` is
  not an installed package:

```bash
cd evaluator && PYTHONPATH=.. ../.venv/bin/python honk_evaluator.py
```

The experiment drivers are in [`experiments/`](experiments/), and run from the repository root. Multi-run builds
use [`run_experiments.py`](experiments/run_experiments.py) with the `configurations*.json` override sets (the
ablation arms, the ontology variants and the intrinsic comparisons) and
[`run_iterations.sh`](experiments/run_iterations.sh). [`regenerate_intrinsic.sh`](experiments/regenerate_intrinsic.sh)
regenerates the intrinsic comparisons, [`run_scalability_tests.sh`](experiments/run_scalability_tests.sh) runs the
clustering scalability tests, `config_cn_only.yaml` is a ConceptNet-only build config and `eval_config.yaml` the
evaluator's. HPC job scripts are in [`slurm/`](slurm/), and analysis tools in [`tools/`](tools/).

## Testing

```bash
pytest tests/ -v
```

`test_graph_db_equivalence.py` builds in both modes and compares the outputs triple by triple.

## Future work

DBpedia has a streaming loader ([`knowledge_bases/dbpedia_loader.py`](knowledge_bases/dbpedia_loader.py)), but
it is left out of default builds because it roughly doubles the input.
