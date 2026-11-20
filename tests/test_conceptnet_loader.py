"""The ConceptNet loader reads ConceptNet's assertions: one statement per assertion, between concepts keyed by URI.

Up to v1.6.0 it read the build's per-contributor rows: a down-vote (weight -1) became a positive statement, one
assertion up to five statements, and each end was named by its row's surface text ("a dog", "your dog" and "dog" three
concepts; DerivedFrom's surfaces run root first while its URIs run derived first, so "derived from" ran backwards). The
rows here are as ConceptNet's combine step writes them, cut to the fields the loader reads.
"""
import io
import json
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from knowledge_bases.conceptnet_loader import ConceptNetLoader, read_names  # noqa: E402


def _row(rel, start, end, weight=1.0, **surfaces):
    return [f"/a/[/r/{rel}/,{start}/,{end}/]", f"/r/{rel}", start, end,
            json.dumps({"weight": weight, **surfaces}, ensure_ascii=False)]


def _load(rows, names=None):
    """(loader, statements) for *rows*, graph mode, no database: statements as (start, rel, end, weight), each end
    (term, POS, sense)."""
    statements = []
    graph = SimpleNamespace(
        add_concept_to_graph=lambda term, pos, sense=None: None,
        add_relation_to_graph=lambda s, o, rel, weight, s_pos, o_pos, s_sense, o_sense, source=None:
        statements.append(((s, s_pos, s_sense), rel, (o, o_pos, o_sense), weight)))
    loader = ConceptNetLoader.__new__(ConceptNetLoader)
    loader.graph_manager, loader.mode, loader.verbose, loader.source = graph, "graph", False, "ConceptNet"
    loader.builder = SimpleNamespace(should_cluster=False)
    loader.config = {"general": {"language": "en"}}
    loader.normalise_data = lambda term, pos: (term, pos)
    loader.store_data((io.StringIO("".join("\t".join(r) + "\n" for r in rows)), names or {}))
    return loader, statements


def test_a_concept_is_named_by_its_uri_not_by_the_rows_surface_text():
    # The surface text of this assertion is "You are likely to find [[a dog]] in [[a back yard]]".
    row = _row("AtLocation", "/c/en/dog", "/c/en/back_yard", surfaceStart="a dog", surfaceEnd="a back yard")
    _, statements = _load([row])
    assert statements == [(("dog", "c", None), "AtLocation", ("back yard", "c", None), 1.0)]


def test_derived_from_follows_the_uris_not_the_surfaces():
    # ConceptNet's Wiktionary reader: URIs derived first (/c/en/textese -> /c/en/text), surfaces root first.
    row = _row("DerivedFrom", "/c/en/textese/n", "/c/en/text", surfaceStart="text", surfaceEnd="textese")
    _, statements = _load([row])
    assert statements == [(("textese", "n", None), "DerivedFrom", ("text", "c", None), 1.0)]


def test_one_assertion_is_one_statement_with_conceptnets_combined_weight():
    # dog Antonym cat: five rows of v1.5.0's file (four statements and one to "a cat"), one assertion.
    _, statements = _load([_row("Antonym", "/c/en/dog", "/c/en/cat", 3.686)])
    assert statements == [(("dog", "c", None), "Antonym", ("cat", "c", None), 3.686)]


def test_names_come_from_the_names_file_and_senses_from_the_uri():
    names = {"/c/en/paris/n/wp/genus": "Paris"}
    _, statements = _load([_row("IsA", "/c/en/paris/n/wp/genus", "/c/en/plant/n", 0.5)], names)
    assert statements == [(("Paris", "n", "n/wp/genus"), "IsA", ("plant", "n", None), 0.5)]


def test_dbpedia_relations_are_counted_not_loaded():
    loader, statements = _load([_row("dbpedia/capital", "/c/en/abkhazia", "/c/en/sukhumi", 0.5)])
    assert statements == [] and loader.skipped == {"a dbpedia/ relation": 1}


def test_an_end_without_a_name_is_counted_not_loaded():
    loader, statements = _load([_row("RelatedTo", "/c/en/damma", "/c/en/")])
    assert statements == [] and loader.skipped == {"an end without a name": 1}


def test_other_languages_are_not_loaded():
    _, statements = _load([_row("Antonym", "/c/ab/агыруа/n", "/c/ab/аҧсуа"),
                           _row("Synonym", "/c/en/polish/a", "/c/ast/polacu")])
    assert statements == []


def test_the_names_file_is_read_as_uri_and_name():
    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False, encoding="utf-8") as f:
        f.write("/c/en/new_york\tNew York\n/c/en/polish/a\tPolish\n")
    try:
        assert read_names(f.name) == {"/c/en/new_york": "New York", "/c/en/polish/a": "Polish"}
    finally:
        os.unlink(f.name)
    assert read_names(None) == {}


def test_the_build_reads_conceptnets_assertions_and_their_names():
    import yaml
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "config.yaml")) as f:
        files = yaml.safe_load(f)["local_files"]
    assert files["conceptnet"].endswith("assertions.csv") and files["conceptnet_names"].endswith("names.tsv")
