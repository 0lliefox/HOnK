"""Wiktionary: what v1.6.1 corrects in v1.6.0's loader, on entries shaped as wiktextract writes them.

The loader runs in graph mode with HOnK's own mapping and class files, storing into recorders: no database.
"""
import json
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from build_ontology import OntologyBuilder  # noqa: E402
from knowledge_bases.wiktionary_loader import WiktionaryLoader  # noqa: E402

MAPPINGS = os.path.join(HERE, os.pardir, 'supporting_files', 'mappings')


def _json(name):
    with open(os.path.join(MAPPINGS, name), encoding='utf-8') as f:
        return json.load(f)


def _load(entries):
    """(concepts as {(term, class)}, relations as [(term, relation, target term, target class)], properties as
    {(term, property)}) of *entries*."""
    concepts, relations, properties = set(), [], set()
    pos_map = {k.lower(): v for name in ('wk_pos_mappings.json', 'wn_pos_mappings.json', 'cn_pos_mappings.json')
               for k, v in _json(name).items()}
    classes = _json('ontology_classes.json')
    graph = SimpleNamespace(
        lemma_mappings=classes['MetaGrammaticalFunction']['classes']['GrammaticalFunction']['classes'],
        normalise_pos=True, normalisation_mode='full', full_mappings=pos_map,
        add_concept_to_graph=lambda term, pos, sense=None: concepts.add((term, pos)),
        add_relation_to_graph=lambda s, o, rel, w, s_pos, o_pos, s_sense, o_sense, source=None: relations.append((s, rel, o, o_pos)),
        add_property_to_graph=lambda c_type, c_value, term=None, sense=None: properties.add((term, c_type)))
    loader = WiktionaryLoader.__new__(WiktionaryLoader)       # skip __init__: no builder, no database
    loader.config = {'general': {'language': 'en', 'verbose': False},
                     'local_files': {'wiktionary_tag_mappings_file': os.path.join(MAPPINGS, 'wk_tag_mappings.json')}}
    loader.mode, loader.verbose, loader.source = 'graph', False, 'Wiktionary'
    builder = OntologyBuilder.__new__(OntologyBuilder)
    builder.should_cluster = False
    loader.builder = builder
    loader.graph_manager = graph
    loader.edge_mappings = {k.lower(): v for k, v in _json('wk_edge_mappings.json').items()}
    loader.cached_lemma_data, loader.word_class_cache = {}, {}
    tags = os.path.join(MAPPINGS, 'wk_tag_mappings.json')
    loader.tag_mappings = ({k: v for k, v in json.load(open(tags, encoding='utf-8')).items() if not k.startswith('__')}
                           if os.path.exists(tags) else {})
    loader.normalise_data = lambda term, pos: (term, pos_map.get(pos.lower(), pos) if pos else pos)
    loader.store_data(entries)
    return concepts, relations, properties


def _entry(word, pos, **fields):
    return {'word': word, 'lang_code': 'en', 'pos': pos, 'senses': fields.pop('senses', []), **fields}


def test_a_thesaurus_page_is_not_a_word():
    """wiktextract gives Wiktionary's Thesaurus pages as entries ("source": "thesaurus", 210 in v1.5.0's file): a page
    title such as "promiscuous woman" and its lists, editors' notes among them. v1.6.0 made each title a word with its
    list as synonyms (114 eq statements for "promiscuous woman"). Their lists reach the words through the senses that
    point to them."""
    page = _entry('promiscuous woman', 'noun', source='thesaurus',
                  synonyms=[{'word': 'slapper'}, {'word': 'NB: All terms are usually pejorative unless stated otherwise.'}])
    concepts, relations, _ = _load([page, _entry('slapper', 'noun')])
    assert relations == [] and not [c for c in concepts if c[0] == 'promiscuous woman']


def test_markup_and_separators_are_no_relation_targets():
    """wiktextract leaves some list separators and markup in relation items, and v1.6.0 made each a node: ";" was an
    end of 1,292 statements (free eq ;), cat eq "dog [⇒ thesaurus] (slang)", gearbox partOf
    "transmission[Appendix:Glossary"."""
    cat = _entry('cat', 'noun', synonyms=[{'word': ';'}, {'word': 'dog [⇒ thesaurus] (slang)'}, {'word': 'moggy'}])
    _, relations, _ = _load([cat, _entry('moggy', 'noun')])
    assert {r[2] for r in relations} == {'moggy'}


def test_gloss_fragments_are_no_relation_targets():
    """wiktextract also leaves parts of the text around a term in relation items, with letters and no markup, and
    each was a target: text cut off at a bracket (ushikuvirus hypernyms "nucleocytoplasmic large DNA virus (NCLDV}"),
    a label before a colon (low synonyms "Synonyms: immoral"; punctuation mark hyponyms "exclamation mark: !"), a
    unit's gloss (imperial system synonyms "= 1.609344 km"). A target with no entry stays a target otherwise (typed
    Concept), and a word with an entry of its own is a term whatever its characters."""
    entries = [_entry('ushikuvirus', 'noun', hypernyms=[{'word': 'nucleocytoplasmic large DNA virus (NCLDV}'},
                                                        {'word': 'virus'}]),
               _entry('low', 'adj', synonyms=[{'word': 'Synonyms: immoral'}, {'word': 'base'}]),
               _entry('punctuation mark', 'noun', hyponyms=[{'word': 'exclamation mark: !'}]),
               _entry('imperial system', 'noun', synonyms=[{'word': '= 1.609344 km'}]),
               _entry('film', 'noun', synonyms=[{'word': 'Mission: Impossible'}]),
               _entry('Mission: Impossible', 'name')]
    _, relations, _ = _load(entries)
    assert {r[2] for r in relations} == {'virus', 'base', 'Mission: Impossible'}


def test_an_unrelated_note_is_read_only_on_related_and_derived_lists():
    """Ruling of 14 Nov 2026: of a related/derived list's items noted as unrelated, confusable terms are neqTo the
    headword (etymology, entomology) and terms that merely contain the word with another origin get no edge (air-con).
    v1.6.0 made every item noted "unrelated", in any list, neqTo (so a synonym labelled "unrelated and unspecialized"
    too) and missed the other wordings ("not to be confused with" stayed related)."""
    entries = [
        _entry('entomology', 'noun', related=[{'word': 'etymology', 'sense': 'Similarly named but unrelated fields'}]),
        _entry('con', 'noun', derived=[{'word': 'air-con', 'sense': "etymologically unrelated terms containing 'con'"}]),
        _entry('eclectic', 'adj', synonyms=[{'word': 'heterogeneous', 'sense': 'unrelated and unspecialized'}]),
        _entry('French Guiana', 'name', related=[{'word': 'French Guinea', 'sense': 'not to be confused with'}]),
        _entry('etymology', 'noun'), _entry('air-con', 'noun'), _entry('heterogeneous', 'adj'),
        _entry('French Guinea', 'name')]
    _, relations, _ = _load(entries)
    assert sorted((s, r, o) for s, r, o, _ in relations) == [('French Guiana', 'neqTo', 'French Guinea'),
                                                            ('eclectic', 'synonyms', 'heterogeneous'),
                                                            ('entomology', 'neqTo', 'etymology')]


def test_intransitive_verbs_are_named_as_wiktionary_names_them():
    """ontology_classes.json declared InstransitiveVerb, which no Wiktionary category ("English intransitive verbs",
    16,385 senses) or tag could name, so 3,601 intransitive-only verbs were plain Verb and 6,981 ambitransitive ones only
    TransitiveVerb."""
    text = open(os.path.join(MAPPINGS, 'ontology_classes.json'), encoding='utf-8').read()
    assert '"IntransitiveVerb"' in text and 'Instransitive' not in text
    concepts, _, _ = _load([_entry('sleep', 'verb', senses=[{'categories': ['English intransitive verbs']}])])
    assert ('sleep', 'IntransitiveVerb') in concepts


def test_a_words_classes_and_inflection_are_its_own():
    """Up to v1.6.0 a word's classes and properties came from any category whose text held a class or property name,
    entry-level ones included, which wiktextract gives for the whole page: cat was a Name (taxon maintenance
    categories), mouse plural ("English nouns with irregular plurals"), cupcake past ("en:Cakes and pastries"); and
    inflection was read from a field no entry has. Now: classes from an entry's senses (an exact "English <class>s"
    category or a tag), and from the page's categories only when the entry is the page's one entry of its
    part-of-speech family; inflection from each form-of sense's tags. Real entries of the dump, trimmed."""
    entries = [
        _entry('mice', 'noun', categories=['English noun forms'],
               senses=[{'tags': ['form-of', 'plural'], 'form_of': [{'word': 'mouse'}],
                        'glosses': ['plural of mouse']}]),
        _entry('walked', 'verb', senses=[{'tags': ['form-of', 'participle', 'past'], 'form_of': [{'word': 'walk'}],
                                          'glosses': ['simple past and past participle of walk']}]),
        _entry('eaten', 'verb', senses=[{'tags': ['form-of', 'participle', 'past'], 'form_of': [{'word': 'eat'}],
                                         'glosses': ['past participle of eat']}]),
        _entry('mouse', 'noun', categories=['English countable nouns', 'English nouns with irregular plurals',
                                            'Entries using missing taxonomic name (species)'], senses=[{}]),
        _entry('mouse', 'verb', categories=['English countable nouns', 'English nouns with irregular plurals'],
               senses=[{'tags': ['intransitive'], 'categories': ['English intransitive verbs']},
                       {'tags': ['transitive'], 'categories': ['English transitive verbs']}]),
        _entry('cupcake', 'noun', categories=['en:Cakes and pastries', 'English countable nouns'], senses=[{}]),
        _entry('cat', 'noun', categories=['Entries using missing taxonomic name (genus)', 'English countable nouns'],
               senses=[{}]),
        _entry('Pond', 'name', categories=['English countable nouns', 'English proper nouns'], senses=[{}]),
        _entry('Pond', 'name', categories=['English countable nouns', 'English proper nouns'], senses=[{}]),
    ]
    concepts, _, properties = _load(entries)
    classes = {}
    for term, pos in concepts:
        classes.setdefault(term, set()).add(pos)
    assert ('mice', 'plural') in properties and ('walked', 'past participle') in properties
    assert ('walked', 'past') in properties and ('eaten', 'past') not in properties   # the gloss decides
    assert ('mouse', 'plural') not in properties and ('cupcake', 'past') not in properties
    assert 'Name' not in classes['cat'] and classes['cat'] == {'CountableNoun'}
    assert classes['mouse'] >= {'CountableNoun', 'IntransitiveVerb', 'TransitiveVerb'}
    assert classes['Pond'] == {'ProperNoun'}       # the page's categories are no entry's: two entries of its family


def test_a_form_relation_stated_in_a_sense_holds_of_the_word():
    """Wiktionary states what form a word is on a form-of definition line, which wiktextract stores as a sense; v1.6.0
    read only entry-level lists, so 526,165 form_of and 167,589 alt_of items were never read, though the mapping maps
    them (formOf). They hold of the word wherever they are stated. Not read: an alternative-form sense tagged
    abbreviation (USA is no spelling of United States Army), a target wiktextract split at its commas, and the other
    relations a sense states, which hold of that meaning only (no sense nodes in v1.6.1)."""
    entries = [
        _entry('mice', 'noun', senses=[{'tags': ['form-of', 'plural'], 'form_of': [{'word': 'mouse'}],
                                        'glosses': ['plural of mouse']}]),
        _entry('colour', 'noun', senses=[{'tags': ['alt-of'], 'alt_of': [{'word': 'color'}],
                                          'glosses': ['Alternative spelling of color']}]),
        _entry('USA', 'name', senses=[{'tags': ['abbreviation', 'alt-of'], 'alt_of': [{'word': 'United States Army'}],
                                       'glosses': ['Initialism of United States Army.']}]),
        _entry('HVAC', 'noun', senses=[{'tags': ['alt-of'],
                                        'alt_of': [{'word': 'heating'}, {'word': 'ventilation'},
                                                   {'word': 'and air conditioning'}],
                                        'glosses': ['heating, ventilation, and air conditioning']}]),
        _entry('cat', 'noun', senses=[{'synonyms': [{'word': 'bitch'}], 'glosses': ['A spiteful woman.']}]),
        _entry('mouse', 'noun'), _entry('color', 'noun'), _entry('heating', 'noun'), _entry('ventilation', 'noun'),
        _entry('bitch', 'noun'), _entry('United States Army', 'name')]
    _, relations, _ = _load(entries)
    assert sorted((s, r, o) for s, r, o, _ in relations) == [('colour', 'alt_of', 'color'),
                                                            ('mice', 'form_of', 'mouse')]
