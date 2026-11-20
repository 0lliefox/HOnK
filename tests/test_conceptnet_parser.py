"""Fix A (Stage 0): a ConceptNet concept URI gives its term, POS and disambiguation suffix.

Distinct senses of a lemma carry a POS + a WordNet/Wikipedia disambiguation suffix (e.g. magenta the colour = /a/wn vs
the Battle of Magenta = /n/wn/act). The suffix is captured for sense-aware identity, as ConceptNet spells it: it is an
identifier, not a name (until 16 Nov 2026 its underscores became spaces with the rest of the URI).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from knowledge_bases.conceptnet_loader import concept  # noqa: E402


def test_full_sense_suffix_captured():
    assert concept("/c/en/magenta/n/wn/act") == ("magenta", "n", "wn/act")


def test_adjective_sense_suffix():
    assert concept("/c/en/magenta/a/wn") == ("magenta", "a", "wn")


def test_dbpedia_sense_suffix_as_conceptnet_spells_it():
    assert concept("/c/en/magenta/n/wp/paris_rer") == ("magenta", "n", "wp/paris_rer")


def test_bare_lemma_has_conceptnets_concept_pos_and_no_subsense():
    assert concept("/c/en/magenta") == ("magenta", "c", None)


def test_pos_only_has_no_subsense():
    assert concept("/c/en/dog/n") == ("dog", "n", None)


def test_the_term_keeps_its_underscores_for_the_loader_to_name():
    assert concept("/c/en/new_york/n")[0] == "new_york"
