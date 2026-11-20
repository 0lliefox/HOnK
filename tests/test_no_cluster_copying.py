"""v1.6.1 writes the statements its sources assert, and only those (the first fault Ellis found).

Up to v1.6.0 the database export wrote the graph from cluster_relations: a cluster is a connected component of shared
identifiers, so it chains different senses and places, and every relation of a cluster was copied to every pair of
its members, asserting pairs no source states (843,350 edges in v1.5.0, e.g. "Palmetto Point instanceOf church"
through a shared Wikipedia list page). Fix C then dropped every same-label partOf/isA/instanceOf edge from the
finished graph: that removed the copies' self-loops, but also statements sources do assert between two distinct senses
or places of one name (6,367 in v1.5.0: rosemary the herb partOf rosemary the plant, Jamtara partOf Jamtara district).
v1.6.1 does not cluster and writes the relations table as it is, with no same-label filter.
"""
import os
import sys

import yaml

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
sys.path.insert(0, REPO)

import build_ontology  # noqa: E402
from build_ontology import OntologyBuilder  # noqa: E402

# Two concepts named "Palmetto Point" (a place, 1, and a word, 3) share an identifier with nothing else, so v1.6.0's
# clustering put them in one cluster; one source states "Palmetto Point (1) instanceOf church (2)".
TABLES = {
    "concepts": [(1, "Palmetto Point", "noun", "place", "geonames"), (2, "church", "noun", None, "wordnet"),
                 (3, "Palmetto Point", "noun", None, "conceptnet")],
    "relations": [(1, 2, "instanceOf", 1.0, "geonames")],
    "clusters": [(10, 1), (10, 3), (20, 2)],
    "cluster_relations": [(10, 20, "instanceOf", 1.0)],
    "properties": [],
}


def _table(sql):
    for name in ("cluster_relations", "clusters", "concepts", "relations", "properties"):   # longest names first
        if f"FROM {name}" in sql:
            return name
    raise AssertionError(sql)


class _Cursor:
    def __init__(self):
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        rows = TABLES[_table(sql)]
        self.rows = [(len(rows),)] if "COUNT(*)" in sql else list(rows)

    def fetchone(self):
        return self.rows[0]

    def fetchmany(self, size):
        out, self.rows = self.rows[:size], self.rows[size:]
        return out

    def __iter__(self):
        return iter(self.rows)


class _Conn:
    def cursor(self, name=None):
        return _Cursor()


class _Recorder:
    def __init__(self):
        self.relations, self.calls, self.g = [], [], None
        self.merged_statements = {}

    def add_concept_to_graph(self, *args, **kwargs):
        pass

    def add_relation_to_graph(self, start_id, end_id, rel_type, weight, source=None):
        self.relations.append((start_id, end_id, rel_type))

    def add_property_to_graph(self, *args, **kwargs):
        pass

    def add_pos_tag_classes(self, g):
        pass

    def add_row(self, *args, **kwargs):
        pass

    def to_csv(self, *args, **kwargs):
        pass

    def remove_structural_self_loops(self):
        self.calls.append("Fix C")


def _config():
    with open(os.path.join(REPO, "config.yaml")) as f:
        return yaml.safe_load(f)


def _builder():
    b = OntologyBuilder.__new__(OntologyBuilder)
    b.builder, b.run_id, b.verbose, b.g = b, 0, False, None
    b.benchmarking = b.memory_benchmarking = _Recorder()
    b.conn, b.graph_manager = _Conn(), _Recorder()
    b.should_cluster = _config()["clustering"]["enabled"]
    return b


def test_the_build_does_not_cluster():
    assert _config()["clustering"]["enabled"] is False


def test_the_export_writes_only_the_statements_a_source_asserts():
    b = _builder()
    b.build_graph_from_db("out.nt")
    assert b.graph_manager.relations == [(1, 2, "instanceOf")]   # not also (3, 2): the word is no instance of a church


def test_no_same_label_filter_runs_after_the_export():
    """run_process in database mode: build, export, serialise, and nothing between the export and the file."""
    made = []

    class _Builder:
        mode, should_cluster = "db", False

        def __init__(self, config, run_id, benchmarking):
            self.graph_manager = _Recorder()
            self.memory_benchmarking = _Recorder()
            made.append(self)

        def build(self):
            pass

        def build_graph_from_db(self, output_file):
            pass

        def serialise_graph(self, *args):
            pass

        def close(self):
            pass

    real = build_ontology.OntologyBuilder
    build_ontology.OntologyBuilder = _Builder
    try:
        build_ontology.run_process(_config(), 0, _Recorder())
    finally:
        build_ontology.OntologyBuilder = real
    assert made and made[0].graph_manager.calls == []
