"""What a loader writes, and in what order, does not depend on the string-hash seed.

A set of strings iterates in an order set by the process's PYTHONHASHSEED, so a loader that writes from a set gives
its rows different database ids in every build, and the export, read in id order, follows. Each loader here runs on a
test fixture in two processes under different seeds; the sequence of what it stores must be the same.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, os.pardir)

WORDNET = """
import json, sys
sys.path[:0] = [{repo!r}, {here!r}]
from knowledge_bases.wordnet_loader import WordNetLoader
class C:
    def load(self, n): return None
    def save(self, n, d): pass
class G:
    normalise_pos, full_mappings, pos_tag_mappings = False, {{}}, {{}}
L = WordNetLoader.__new__(WordNetLoader)
L.config = {{'local_files': {{'wordnet': {fixture!r}}}}}
L.graph_type, L.verbose, L.mode, L.pickle_manager, L.graph_manager = 'oxigraph', False, None, C(), G()
L.mappings = {{k.lower(): v for k, v in json.load(open({mappings!r})).items()}}
L.get_or_create_concept = lambda term, pos, cursor=None, sense=None: print('C', term, pos, sense) or (term, sense)
L.add_relation = lambda s, e, rel, w, cursor: print('R', s['id'], rel, e['id'])
L.add_url = lambda *a: None
L.store_data(L.parse_data())
"""


def _run(code, seed):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout


def test_the_wordnet_loader_writes_alike_under_any_seed():
    code = WORDNET.format(repo=REPO, here=HERE, fixture=os.path.join(HERE, "fixtures", "wordnet_sample.nt"),
                          mappings=os.path.join(REPO, "supporting_files", "mappings", "wn_edge_mappings.json"))
    runs = [_run(code, seed) for seed in (0, 1, 12345)]
    assert runs[0] and runs[0] == runs[1] == runs[2]


WIKTIONARY = """
import json, sys
sys.path[:0] = [{repo!r}, {here!r}]
from test_wiktionary_v161 import _load, _entry
# Targets without the source's part of speech fan out to all of theirs: a set, so their order is the seed's.
entries = [_entry('free', 'adj', synonyms=[{{'word': 'release'}}, {{'word': 'gratis'}}]),
           _entry('release', 'verb'), _entry('release', 'noun'), _entry('release', 'name'),
           _entry('gratis', 'adv'), _entry('gratis', 'noun'), _entry('gratis', 'verb'), _entry('gratis', 'intj'),
           _entry('walked', 'verb', senses=[{{'tags': ['form-of', 'participle', 'past'], 'form_of': [{{'word': 'walk'}}],
                                             'glosses': ['simple past and past participle of walk']}}])]
import knowledge_bases.wiktionary_loader as w
seen = []
real = w.WiktionaryLoader.get_or_create_concept
w.WiktionaryLoader.get_or_create_concept = lambda self, term, pos, cursor=None, sense=None: (seen.append((term, pos)),
                                                                                              real(self, term, pos, cursor, sense))[1]
_load(entries)
print(seen)
"""


def test_the_wiktionary_loader_writes_alike_under_any_seed():
    code = WIKTIONARY.format(repo=REPO, here=HERE)
    runs = [_run(code, seed) for seed in (0, 1, 12345)]
    assert runs[0] and runs[0] == runs[1] == runs[2]
