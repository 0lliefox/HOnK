"""Parmenides' prepositions name the right word they abbreviate or vary.

prepositions.json gives, for 30 entries, the word an entry abbreviates or is a variant of; four were wrong. "c̄"
abbreviated "about": its source, Wikipedia's List of English prepositions, lists c̄ under "with" as an abbreviation
used in prescriptions (Latin cum), and the file has it after with, w/ and w., which abbreviate "with"; the target was
mistyped when the list was converted, likely from c. and ca. (circa, "about") above it (Oliver's ruling, 16 Nov 2026).
And three entries pointed at themselves: "@" abbreviates "at", "t'" (the dialect form) "to", and "nearest" is a form
of "near", as "nearer" is.
"""
import json
import os

PREPOSITIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'supporting_files', 'parmenides',
                            'prepositions', 'prepositions.json')


def test_each_preposition_names_the_word_it_abbreviates_or_varies():
    with open(PREPOSITIONS, encoding='utf-8') as f:
        entries = {k: v for k, v in json.load(f).items() if not k.startswith('__')}
    assert entries['c̄']['abbreviationOf'] == 'with'
    assert entries['@']['abbreviationOf'] == 'at' and entries["t'"]['abbreviationOf'] == 'to'
    assert entries['nearest']['alternativeOf'] == 'near'
    for word, entry in entries.items():
        for field in ('abbreviationOf', 'alternativeOf'):
            assert entry.get(field) != word, (word, field)


def test_each_preposition_entry_is_one_word():
    """An entry's key is a word, and its node is labelled with it. "toward, towards" was one entry, so HOnK had a
    preposition labelled "toward, towards" (typed Preposition and IN), a word no text contains; toward and towards are
    two entries with that entry's flags (as release/v2.0.0, 032044c; Oliver, 20 Nov 2026)."""
    with open(PREPOSITIONS, encoding='utf-8') as f:
        entries = {k: v for k, v in json.load(f).items() if not k.startswith('__')}
    assert [word for word in entries if ', ' in word] == []
    flags = {'isPrototypical': True, 'alwaysOmit': False, 'canOmit': False}
    assert entries['toward'] == flags and entries['towards'] == flags
