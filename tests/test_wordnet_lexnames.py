"""A WordNet lexicographer file is no word.

WordNet's lexicographer files (lexnames(5WN)) name the file a synset is in. Up to v1.6.0 a file mapped to a bare part of
speech was made a word, "all" (adj.all, adv.all) or "linkdef", and each word in it relatedTo that word: 11,175
statements such as wholly relatedTo all. File 24, which this RDF calls noun.linkdef, is lexnames' noun.relation:
causality is a RelationNoun, not a plain Noun. Real triples of WordNet.nt (English labels only, two members each).
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.wordnet_loader import WordNetLoader  # noqa: E402

MAPPINGS = os.path.join(HERE, '..', 'supporting_files', 'mappings')

LEXFILE_TRIPLES = """\
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://wordnet-rdf.princeton.edu/ontology#gloss> "the relation between causes and effects"@eng .
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://www.w3.org/2000/01/rdf-schema#label> "causality"@eng .
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/causality-n> .
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#noun> .
<http://wordnet-rdf.princeton.edu/wn31/113802818-n> <http://wordnet-rdf.princeton.edu/ontology#lexical_domain> <http://wordnet-rdf.princeton.edu/ontology#noun.linkdef> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://wordnet-rdf.princeton.edu/ontology#Synset> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://wordnet-rdf.princeton.edu/ontology#lexical_domain> <http://wordnet-rdf.princeton.edu/ontology#adv.all> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://www.w3.org/2000/01/rdf-schema#label> "wholly"@eng .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://www.w3.org/2000/01/rdf-schema#label> "all"@eng .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/wholly-r> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://wordnet-rdf.princeton.edu/ontology#synset_member> <http://wordnet-rdf.princeton.edu/wn31/all-r> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://wordnet-rdf.princeton.edu/ontology#part_of_speech> <http://wordnet-rdf.princeton.edu/ontology#adverb> .
<http://wordnet-rdf.princeton.edu/wn31/400008423-r> <http://wordnet-rdf.princeton.edu/ontology#gloss> "to a complete degree or to the full or entire extent"@eng .
"""


class _NoCache:
    def load(self, name):
        return None

    def save(self, name, data):
        pass


class _GraphManager:
    """POS mapping as the builder does it: one table merged from the sources' POS files, looked up by the raw tag."""
    normalise_pos = True
    pos_tag_mappings = {}

    def __init__(self):
        self.full_mappings = {}
        for name in ('wk_pos_mappings.json', 'wn_pos_mappings.json'):
            with open(os.path.join(MAPPINGS, name)) as f:
                self.full_mappings.update(json.load(f))


def _load():
    concepts, relations = set(), []
    f = tempfile.NamedTemporaryFile("w", suffix=".nt", delete=False, encoding="utf-8")
    f.write(LEXFILE_TRIPLES)
    f.close()
    try:
        loader = WordNetLoader.__new__(WordNetLoader)
        loader.config = {'local_files': {'wordnet': f.name}}
        loader.graph_type, loader.verbose, loader.mode = 'oxigraph', False, None
        loader.pickle_manager, loader.graph_manager = _NoCache(), _GraphManager()
        with open(os.path.join(MAPPINGS, 'wn_edge_mappings.json')) as m:
            loader.mappings = {k.lower(): v for k, v in json.load(m).items()}

        def concept(term, pos, cursor=None, sense=None):
            concepts.add((term, pos, sense))
            return term, pos, sense
        loader.get_or_create_concept = concept
        loader.add_relation = lambda s, e, rel, w, cursor: relations.append((s['id'], rel, e['id']))
        loader.add_url = lambda *a: None
        loader.store_data(loader.parse_data())
    finally:
        os.unlink(f.name)
    return concepts, relations


def test_a_lexicographer_file_is_no_word():
    concepts, relations = _load()
    assert not [r for r in relations if r[1] == 'relatedTo']                      # wholly relatedTo all: gone
    assert ('all', 'Adverb', 'adv.all') in concepts                               # "all" the adverb, a lemma
    assert not [c for c in concepts if c[0] in ('all', 'linkdef') and c[2] is None]   # no file-name words


def test_the_words_of_lexnames_noun_relation_are_relation_nouns():
    concepts, _ = _load()
    assert ('causality', 'RelationNoun', 'noun.linkdef') in concepts
