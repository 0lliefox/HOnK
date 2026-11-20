"""Every Parmenides word list's class is declared in the ontology.

A Parmenides word list's file name is its words' class (nouns/facility_nouns.txt -> FacilityNoun). Ten lists added on
9 Jun 2026 typed their words with classes ontology_classes.json never declared (MovementVerb, NonVerbTypes,
PredictionVerb, ...), and renaming unit_of_measure.txt to units_of_measure.txt moved its units from UnitOfMeasure to
an undeclared UnitsOfMeasure: 306 nodes outside the class hierarchy. The units file has its name back, and each new
class is declared under the parent of its nearest declared sibling (MovementVerb < MotionVerb, PredictionVerb <
CommunicationVerb, ServiceChangeVerb < ChangeVerb, EventClassifierHeadNoun < EventNoun, NonVerbTypes < Dependency).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.parmenides_loader import ParmenidesLoader  # noqa: E402

ROOT = os.path.join(HERE, os.pardir)
# The folders whose file names give their words' class, and whether a plural "s" is dropped (as the loader reads them)
FOLDERS = (("nouns", True), ("pronouns", True), ("verbs", True), ("concepts", False), ("dependency", False),
           ("prepositions", True), ("measures", False), ("wh", True), ("predeterminers", True))


def _declared():
    def keys(d):
        out = set()
        for k, v in d.items():
            out.add(k)
            if isinstance(v, dict):
                out |= keys(v)
        return out
    with open(os.path.join(ROOT, 'supporting_files', 'mappings', 'ontology_classes.json')) as f:
        return keys(json.load(f))


def test_every_word_lists_class_is_declared():
    loader = ParmenidesLoader.__new__(ParmenidesLoader)
    declared = _declared()
    undeclared = []
    for folder, trim in FOLDERS:
        path = os.path.join(ROOT, 'supporting_files', 'parmenides', folder)
        for name in sorted(os.listdir(path)):
            if os.path.isfile(os.path.join(path, name)):
                cls = loader.get_class_name(f"{path}/{name}", trim)
                if cls not in declared:
                    undeclared.append((folder, name, cls))
    assert undeclared == []


def test_the_units_are_units_of_measure():
    assert os.path.exists(os.path.join(ROOT, 'supporting_files', 'parmenides', 'measures', 'unit_of_measure.txt'))
    assert 'UnitOfMeasure' in _declared()


def test_no_verb_is_listed_as_an_adjective():
    """modal_adjectives.txt held the verbs expect, plan, schedule and anticipate, so each was typed Adjective (and JJ)
    beside its participles expected, planned, scheduled, anticipated; every source has them as verbs."""
    path = os.path.join(ROOT, 'supporting_files', 'parmenides', 'adjectives', 'modal_adjectives.txt')
    with open(path) as f:
        words = {line.strip() for line in f if line.strip()}
    assert not words & {'expect', 'plan', 'schedule', 'anticipate'}
    assert {'expected', 'planned', 'scheduled', 'anticipated'} <= words
