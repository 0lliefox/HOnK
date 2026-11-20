"""Names of ConceptNet's English concepts, from the surfaces of ConceptNet's own edge list (tools/conceptnet_names.py).

The rows are ConceptNet 5.8 edge-list rows (collated/sorted/edges.csv of the fda1b39 build, 16 Nov 2026), cut to the
fields the tool reads.
"""
import json
import os
import sys
import tempfile
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from tools.conceptnet_names import commonest, evidence, main, name  # noqa: E402


def _row(rel, start, end, dataset, surface_start=None, surface_end=None, surface_text=None):
    info = {"dataset": dataset, "weight": 1.0}
    for k, v in (("surfaceStart", surface_start), ("surfaceEnd", surface_end), ("surfaceText", surface_text)):
        if v is not None:
            info[k] = v
    return [f"/a/[/r/{rel}/,{start}/,{end}/]", f"/r/{rel}", start, end, json.dumps(info, ensure_ascii=False)]


POLISH = _row("Synonym", "/c/en/polish/a", "/c/ast/polacu", "/d/wiktionary/en", "Polish", "polacu")
BRONCHIECTASIS_DBPEDIA = _row("Synonym", "/c/ar/توسع_القصبات", "/c/en/bronchiectasis", "/d/dbpedia/en",
                              "توسع القصبات", "Bronchiectasis")
BRONCHIECTASIS_WIKTIONARY = _row("RelatedTo", "/c/en/bronchiectasic/a", "/c/en/bronchiectasis", "/d/wiktionary/en",
                                 "bronchiectasic", "bronchiectasis")
# ConceptNet's Wiktionary reader writes a derivation's surfaces root first and its URIs derived first.
BRONCHIECTASIC = _row("DerivedFrom", "/c/en/bronchiectasic", "/c/en/bronchiectasis", "/d/wiktionary/en",
                      "bronchiectasis", "bronchiectasic")
HOOVER_DAM = _row("IsA", "/c/en/hoover_dam", "/c/en/dam/n", "/d/dbpedia/en", "Hoover Dam", "Dam")
DOG = _row("AtLocation", "/c/en/dog", "/c/en/back_yard", "/d/conceptnet/4/en", "a dog", "a back yard",
           "You are likely to find [[a dog]] in [[a back yard]]")


def _name(uri, *rows):
    dictionary, other = evidence(rows)
    return name(uri, dictionary, other)


def test_a_dictionary_spelling_names_the_concept():
    assert _name("/c/en/polish/a", POLISH) == "Polish"


def test_a_wikipedia_titles_capital_is_not_a_spelling():
    # DBpedia writes every title with a capital first letter; Wiktionary writes the word as it is spelt.
    assert _name("/c/en/bronchiectasis", BRONCHIECTASIS_DBPEDIA, BRONCHIECTASIS_DBPEDIA,
                 BRONCHIECTASIS_WIKTIONARY) == "bronchiectasis"
    assert _name("/c/en/bronchiectasis", BRONCHIECTASIS_DBPEDIA) == "bronchiectasis"     # ConceptNet's own label


def test_another_sources_spelling_counts_when_it_shows_case_after_its_first_letter():
    assert _name("/c/en/hoover_dam", HOOVER_DAM) == "Hoover Dam"
    assert _name("/c/en/dam/n", HOOVER_DAM) == "dam"


def test_a_concept_without_a_spelling_takes_its_more_general_concepts():
    assert _name("/c/en/hoover_dam/n/wp/x", HOOVER_DAM) == "Hoover Dam"
    assert _name("/c/en/polish/a/wn/pert", POLISH) == "Polish"
    assert _name("/c/en/polish", POLISH) == "polish"             # never from a more specific concept


def test_a_derivations_crossed_surfaces_are_no_evidence():
    dictionary, other = evidence([BRONCHIECTASIC])
    assert not dictionary and not other


def test_a_name_is_the_term_without_the_article_conceptnet_dropped():
    assert _name("/c/en/dog", DOG) == "dog"


def test_equal_counts_keep_the_uri_terms_spelling_else_the_first_in_code_point_order():
    assert commonest(Counter({"Paris": 2, "paris": 2}), "/c/en/paris") == "paris"
    assert commonest(Counter({"Os": 1, "OS": 1}), "/c/en/os/n/wn/substance") == "OS"
    assert commonest(Counter({"Paris": 3, "paris": 2}), "/c/en/paris") == "Paris"


def test_the_names_file_lists_the_assertions_concepts_named_other_than_their_term():
    with tempfile.TemporaryDirectory() as d:
        edges, assertions, out = (os.path.join(d, f) for f in ("edges.csv", "assertions.csv", "names.tsv"))
        with open(edges, "w", encoding="utf-8") as f:
            for row in (POLISH, HOOVER_DAM, BRONCHIECTASIS_DBPEDIA, DOG):
                f.write("\t".join(row) + "\n")
        with open(assertions, "w", encoding="utf-8") as f:
            for row in (_row("RelatedTo", "/c/en/polish/a", "/c/en/poland/n", "/d/wiktionary/en"),
                        _row("IsA", "/c/en/hoover_dam", "/c/en/dam/n", "/d/dbpedia/en"),
                        _row("RelatedTo", "/c/en/bronchiectasis", "/c/en/dog", "/d/wiktionary/en")):
                f.write("\t".join(row) + "\n")
        main(edges, assertions, out)
        assert open(out, encoding="utf-8").read() == "/c/en/hoover_dam\tHoover Dam\n/c/en/polish/a\tPolish\n"


def test_a_spelling_counts_apart_from_the_punctuation_the_uri_drops():
    """ConceptNet's URI keeps a term's words and drops the punctuation between and inside them: well-timed is
    /c/en/well_timed. Until 21 Nov 2026 a spelling had to match the URI term's punctuation too, so 50,602 concepts were
    named without the punctuation their dictionary spelling has ('well timed'), most sharing no hub with
    Wiktionary's entry. A word the URI dropped ('@' in "@ party", from /c/en/party) is no spelling of it."""
    well_timed = _row("Synonym", "/c/en/well_timed/a", "/c/en/timely", "/d/wiktionary/en", "well-timed", "timely")
    st_kitts = _row("PartOf", "/c/en/basseterre/n", "/c/en/st_kitts_and_nevis", "/d/wiktionary/en", "Basseterre",
                    "St. Kitts and Nevis")
    at_party = _row("RelatedTo", "/c/en/party", "/c/en/at", "/d/wiktionary/en", "@ party", "at")
    assert _name("/c/en/well_timed/a", well_timed) == "well-timed"
    assert _name("/c/en/st_kitts_and_nevis", st_kitts) == "St. Kitts and Nevis"
    assert _name("/c/en/party", at_party) == "party"
    assert _name("/c/en/dog", DOG) == "dog"                      # "a dog" still is no spelling of dog
    # A URI joins words that differ only in punctuation: a spelling of the term itself comes first.
    letter = _row("RelatedTo", "/c/en/a/n", "/c/en/letter", "/d/wiktionary/en", "A", "letter")
    grade = _row("RelatedTo", "/c/en/a/n", "/c/en/grade", "/d/wiktionary/en", "A+", "grade")
    assert _name("/c/en/a/n", letter, grade, grade) == "A"
    # punctuation at either end can make another word (A+, the grade; 18+; the suffix -ess): no spelling of the term
    assert _name("/c/en/a/n", grade) == "a"
    suffix = _row("RelatedTo", "/c/en/ess", "/c/en/lioness", "/d/wiktionary/en", "-ess", "lioness")
    assert _name("/c/en/ess", suffix) == "ess"
