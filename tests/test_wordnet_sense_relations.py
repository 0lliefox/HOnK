"""Relations WordNet states between two senses are loaded (the second fault Ellis found: no WordNet antonym in HOnK).

v1.6.0 read only relations whose subject is a Synset, so every relation WordNet states between two senses was dropped:
all 7,985 antonym pairs (being-n#1-n antonym nonbeing-n#1-n), 579 'also' and 171 domain_member_* links, though its
mapping maps each (antonym -> neqTo, also and domain_member_* -> relatedTo). A sense-level relation now joins the nodes
of exactly those two lemmas, not every lemma of the two synsets. A relation naming a sense by an IRI in another letter
case (Nonconformist antonym anglican-n#1-n: 19 antonym pairs and a domain link) is read as that sense.

The loader parses tests/fixtures/wordnet_sample.nt (a sample of WordNet.nt) into an in-memory pyoxigraph Store and
stores into a recorder in place of the database or graph: no database, no build.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.wordnet_loader import WordNetLoader  # noqa: E402

FIXTURE = os.path.join(HERE, 'fixtures', 'wordnet_sample.nt')
EDGE_MAPPINGS = os.path.join(HERE, '..', 'supporting_files', 'mappings', 'wn_edge_mappings.json')


class _NoCache:
    def load(self, name):
        return None

    def save(self, name, data):
        pass


class _GraphManager:
    normalise_pos = False          # get_mapped_pos passes WordNet's POS tags through
    full_mappings = {}
    pos_tag_mappings = {}


class _Store:
    """What the loader stored: concepts as (term, pos, sense) and the relations between them."""

    def __init__(self):
        self.concepts, self.relations = set(), []

    def concept(self, term, pos, cursor=None, sense=None):
        self.concepts.add((term, pos, sense))
        return term, pos, sense

    def relation(self, start, end, rel_type, weight, cursor):
        self.relations.append((start['id'], end['id'], rel_type))

    def url(self, concept, e_url, cursor):
        pass


def _load(path):
    loader = WordNetLoader.__new__(WordNetLoader)       # skip __init__: no builder, no NLTK downloads
    loader.config = {'local_files': {'wordnet': path}}
    loader.graph_type, loader.verbose, loader.mode = 'oxigraph', False, None
    loader.pickle_manager, loader.graph_manager = _NoCache(), _GraphManager()
    with open(EDGE_MAPPINGS) as f:
        loader.mappings = {k.lower(): v for k, v in json.load(f).items()}
    store = _Store()
    loader.get_or_create_concept, loader.add_relation, loader.add_url = store.concept, store.relation, store.url
    loader.store_data(loader.parse_data())
    return store


def _edges(store, rel):
    return {(s[0], e[0]) for s, e, r in store.relations if r == rel}


def test_a_sense_level_antonym_joins_the_two_senses():
    # being-n#1-n <-> nonbeing-n#1-n only: not beingness or existence, which share being's synset.
    assert _edges(_load(FIXTURE), 'antonym') == {('being', 'nonbeing'), ('nonbeing', 'being')}


def test_a_synset_level_hypernym_still_joins_every_lemma_of_the_two_synsets():
    hypernyms = _edges(_load(FIXTURE), 'hypernym')
    assert {('being', 'state'), ('beingness', 'state'), ('existence', 'state'), ('nonbeing', 'state')} <= hypernyms


# Real triples of WordNet.nt: each relation names the other sense in lower case; v1.6.0 also needs a synset member.
CASE_TRIPLES = """\
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n#1-n> <http://lemon-model.net/lemon#reference> <http://wordnet-rdf.princeton.edu/wn31/109977771-n> .
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n#1-n> <http://wordnet-rdf.princeton.edu/ontology#antonym> <http://wordnet-rdf.princeton.edu/wn31/nonconformist-n#1-n> .
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n#1-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://lemon-model.net/lemon#LexicalSense> .
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n> <http://lemon-model.net/lemon#sense> <http://wordnet-rdf.princeton.edu/wn31/Anglican-n#1-n> .
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n> <http://lemon-model.net/lemon#canonicalForm> <http://wordnet-rdf.princeton.edu/wn31/Anglican-n#CanonicalForm> .
<http://wordnet-rdf.princeton.edu/wn31/Anglican-n#CanonicalForm> <http://lemon-model.net/lemon#writtenRep> "Anglican"@eng .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#1-n> <http://lemon-model.net/lemon#reference> <http://wordnet-rdf.princeton.edu/wn31/109977612-n> .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#1-n> <http://wordnet-rdf.princeton.edu/ontology#antonym> <http://wordnet-rdf.princeton.edu/wn31/anglican-n#1-n> .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#1-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://lemon-model.net/lemon#LexicalSense> .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n> <http://lemon-model.net/lemon#sense> <http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#1-n> .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n> <http://lemon-model.net/lemon#canonicalForm> <http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#CanonicalForm> .
<http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n#CanonicalForm> <http://lemon-model.net/lemon#writtenRep> "Nonconformist"@eng .
<http://wordnet-rdf.princeton.edu/wn31/109977771-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/109977771-n> <http://wordnet-rdf.princeton.edu/ontology#gloss> "a Protestant who is a follower of Anglicanism"@eng .
<http://wordnet-rdf.princeton.edu/wn31/109977771-n> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#noun> .
<http://wordnet-rdf.princeton.edu/wn31/109977771-n> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/Anglican-n> .
<http://wordnet-rdf.princeton.edu/wn31/109977771-n> <http://www.w3.org/2000/01/rdf-schema#label> "Anglican"@eng .
<http://wordnet-rdf.princeton.edu/wn31/109977612-n> <http://www.w3.org/2000/01/rdf-schema#label> "Nonconformist"@eng .
<http://wordnet-rdf.princeton.edu/wn31/109977612-n> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#noun> .
<http://wordnet-rdf.princeton.edu/wn31/109977612-n> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/Nonconformist-n> .
<http://wordnet-rdf.princeton.edu/wn31/109977612-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/109977612-n> <http://wordnet-rdf.princeton.edu/ontology#gloss> "a Protestant in England who is not a member of the Church of England"@eng .
"""


def test_a_sense_named_in_another_case_is_that_sense():
    f = tempfile.NamedTemporaryFile("w", suffix=".nt", delete=False, encoding="utf-8")
    f.write(CASE_TRIPLES)
    f.close()
    try:
        store = _load(f.name)
    finally:
        os.unlink(f.name)
    assert _edges(store, 'antonym') == {("Anglican", "Nonconformist"), ("Nonconformist", "Anglican")}


def test_a_cache_of_v160s_shape_is_not_read():
    # v1.6.0 cached its parse as 'synset_data', with no sense-level relations: read as this shape, it would quietly
    # give a build with no antonyms again.
    assert WordNetLoader.CACHE_NAME != 'synset_data'
