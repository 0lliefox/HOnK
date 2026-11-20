"""A build that cannot read part of a configured source, or write its graph, stops, rather than finishing without it.

The first LaSSI paper's extra entities failed to load in every build from 9 Jun 2026 because the error was logged and
the build went on. The same pattern let a build finish without WordNet when its file was missing, without a WordNet
relation whose query failed, and "successfully" when the graph file was not written.
"""
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from build_ontology import OntologyBuilder  # noqa: E402
from knowledge_bases.wordnet_loader import WordNetLoader  # noqa: E402

MISSING = os.path.join(tempfile.gettempdir(), "honk-no-such-source-file.nt")


class _NoCache:
    def load(self, name):
        return None

    def save(self, name, data):
        pass


def test_a_missing_wordnet_file_stops_the_build():
    loader = WordNetLoader.__new__(WordNetLoader)
    loader.config = {"local_files": {"wordnet": MISSING}}
    loader.pickle_manager, loader.graph_type = _NoCache(), "oxigraph"
    with pytest.raises(OSError):                              # FileNotFoundError is an OSError
        loader.parse_data()


def test_a_wordnet_relation_that_cannot_be_queried_stops_the_build():
    class _Failing:
        def query(self, q):
            if "lemon:reference" in q:                        # the sense index: no senses
                return []
            raise RuntimeError("query failed")

    loader = WordNetLoader.__new__(WordNetLoader)
    loader.graph_type, loader.verbose = "oxigraph", False
    loader.mappings = {"hypernym": {"rel": "isA"}}
    loader.pickle_manager = _NoCache()
    with pytest.raises(RuntimeError):
        loader.get_relationships(_Failing(), {})


def test_a_graph_that_cannot_be_written_stops_the_build():
    class _Unwritable:
        def dump(self, f, **kwargs):
            raise OSError("disk full")

    from types import SimpleNamespace
    builder = OntologyBuilder.__new__(OntologyBuilder)
    builder.graph_type, builder.convert = "oxigraph", False
    builder.builder, builder.run_id = builder, 0                       # the @timer wrapper's benchmark rows
    builder.benchmarking = builder.memory_benchmarking = SimpleNamespace(add_row=lambda *a, **k: None)
    builder.config = {"turtle_export": {"base_prefix": "honk", "base_uri": "https://ofox.co.uk/honk#"}}
    d = tempfile.mkdtemp()
    cwd = os.getcwd()
    os.chdir(d)
    try:
        with pytest.raises(OSError):
            builder.serialise_graph("x.nt", "nt", _Unwritable())
    finally:
        os.chdir(cwd)
