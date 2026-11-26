"""The context a judge is shown ranks a triple by its relation's base name, and equal scores by the triple itself.

HOnK writes a relation with its weight (eq1, isA2) and the ConceptNet baseline with ConceptNet's casing (Synonym, IsA).
The ranking's boost and penalty lists named the bare camel-case relations, so they matched no triple in either graph,
and every triple with the same keyword matches tied. A tie kept the order the triples arrived in, which for a set
follows the string-hash seed.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from evaluator.context_builder import format_context


def _shown(bridges):
    return [line for line in format_context(set(), ["dog"], bridges).splitlines() if line.startswith("(")]


def test_a_weighted_honk_relation_takes_its_boost():
    shown = _shown([("dog", "relatedTo2", "pet"), ("dog", "eq1", "hound")])
    assert shown[0] == "(dog -> eq1 -> hound)", shown


def test_a_conceptnet_relation_takes_its_boost_whatever_its_casing():
    shown = _shown([("dog", "RelatedTo", "pet"), ("dog", "IsA", "animal")])
    assert shown[0] == "(dog -> IsA -> animal)", shown


def test_a_derivation_is_penalised_whatever_its_weight():
    shown = _shown([("dog", "formOf1", "dogs"), ("dog", "atLocation1", "kennel")])
    assert shown[-1] == "(dog -> formOf1 -> dogs)", shown


def test_equal_scores_come_out_in_one_order_whatever_order_they_arrive_in():
    a, b = ("dog", "atLocation1", "kennel"), ("dog", "atLocation1", "house")
    assert _shown([a, b]) == _shown([b, a]) == ["(dog -> atLocation1 -> house)", "(dog -> atLocation1 -> kennel)"]


if __name__ == "__main__":
    failed = 0
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("PASS", name)
            except BaseException as error:
                failed += 1
                print("FAIL", name, repr(error))
    sys.exit(1 if failed else 0)
