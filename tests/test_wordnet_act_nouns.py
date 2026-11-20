"""WordNet's noun.act words are not AgentNoun.

noun.act is WordNet's file of nouns denoting acts or actions (turnout, disobedience, burp), but v1.6.0 mapped it to
AgentNoun, the class for nouns denoting a doer (teacher, runner), which WordNet files under noun.person. v1.6.1 has no
class for acts (v2.0.0 added ActNoun), so they are typed Noun only: true, if less specific.
"""
import json
import os

POS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'supporting_files', 'mappings',
                   'wn_pos_mappings.json')


def test_an_act_is_a_noun_not_an_agent():
    with open(POS) as f:
        mappings = json.load(f)
    assert mappings['noun.act'] == 'Noun'
    assert mappings['noun.person'] == 'PersonNoun'
