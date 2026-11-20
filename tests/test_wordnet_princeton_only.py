"""HOnK's WordNet is Princeton WordNet 3.1: the RDF's own additions are not loaded.

WordNet.nt adds 419 synsets that are not Princeton WordNet 3.1, marked by an upper-case part of speech: 361 idioms (-P),
people and places (Augusto Pinochet 400520400-N) and later words (unfriend, Holodomor). Some carry their relations
reversed: Pinochet instance_hyponym president made "president instanceOf Augusto Pinochet". The idioms' 1,452 component
words were typed by NLTK on the word nodes every source shares (injury a Verb, lifts a Preposition). The RDF's own role
link `product` is not a Princeton pointer either. Real triples of WordNet.nt (the glosses shortened).
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.wordnet_loader import WordNetLoader  # noqa: E402

EDGE_MAPPINGS = os.path.join(HERE, '..', 'supporting_files', 'mappings', 'wn_edge_mappings.json')

ADDITION_TRIPLES = """\
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#noun> .
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://wordnet-rdf.princeton.edu/ontology#lexical_domain> <http://wordnet-rdf.princeton.edu/ontology#noun.person> .
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://wordnet-rdf.princeton.edu/ontology#gloss> "the chief executive of a republic"@eng .
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/president-n> .
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/110486745-n> <http://www.w3.org/2000/01/rdf-schema#label> "president"@eng .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#noun> .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://wordnet-rdf.princeton.edu/ontology#lexical_domain> <http://wordnet-rdf.princeton.edu/ontology#unlabeled> .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://wordnet-rdf.princeton.edu/ontology#gloss> "Chilean army general and dictator."@eng .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/Augusto+Pinochet-n> .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://www.w3.org/2000/01/rdf-schema#label> "Augusto Pinochet"@eng .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/400520400-N> <http://wordnet-rdf.princeton.edu/ontology#instance_hyponym> <http://wordnet-rdf.princeton.edu/wn31/110486745-n> .
"""


class _NoCache:
    def load(self, name):
        return None

    def save(self, name, data):
        pass


class _GraphManager:
    normalise_pos = False
    full_mappings = {}
    pos_tag_mappings = {}


def test_only_princeton_wordnet_is_loaded():
    concepts, relations = set(), []
    f = tempfile.NamedTemporaryFile("w", suffix=".nt", delete=False, encoding="utf-8")
    f.write(ADDITION_TRIPLES)
    f.close()
    try:
        loader = WordNetLoader.__new__(WordNetLoader)
        loader.config = {'local_files': {'wordnet': f.name}}
        loader.graph_type, loader.verbose, loader.mode = 'oxigraph', False, None
        loader.pickle_manager, loader.graph_manager = _NoCache(), _GraphManager()
        with open(EDGE_MAPPINGS) as m:
            loader.mappings = {k.lower(): v for k, v in json.load(m).items()}
        loader.get_or_create_concept = lambda term, pos, cursor=None, sense=None: concepts.add(term) or term
        loader.add_relation = lambda s, e, rel, w, cursor: relations.append((s['id'], rel, e['id']))
        loader.add_url = lambda *a: None
        loader.store_data(loader.parse_data())
    finally:
        os.unlink(f.name)
    assert concepts == {'president'}            # no Augusto Pinochet
    assert relations == []                      # and no "president instanceOf Augusto Pinochet"


def test_the_rdfs_own_role_link_is_not_mapped():
    with open(EDGE_MAPPINGS) as m:
        assert 'product' not in json.load(m)


def test_no_component_is_tagged_and_no_nltk_is_needed():
    import inspect
    import knowledge_bases.wordnet_loader as module
    assert 'nltk' not in inspect.getsource(module) and not hasattr(WordNetLoader, 'get_components')
