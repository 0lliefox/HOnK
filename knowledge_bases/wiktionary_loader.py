import itertools
import json
import logging
import re
from collections import Counter

from tqdm import tqdm

from .abstract_loader import AbstractLoader


# What a relation item's word is when wiktextract did not read a term: wiki markup or a namespace link left in it
# ("dog [⇒ thesaurus] (slang)", "transmission[Appendix:Glossary", "See Thesaurus:bird").
MARKUP = re.compile(r"[\[\]§⇒]|\b(?:Thesaurus|Appendix|Category|Wikisaurus|Citations|Reconstruction):")


def is_term(word):
    """Whether a relation item's word is a term: it has a letter or a digit (a list separator such as ";" has none)
    and no wiki markup (MARKUP). Up to v1.6.0 such words were nodes: ";" was an end of 1,292 statements (free eq ;)
    and typed with about 50 classes."""
    return bool(re.search(r"\w", word)) and not MARKUP.search(word)


# A label wiktextract kept before a colon: "Previous: million. Next: trillion.", "Synonyms: immoral",
# "Oxford: Oxford University Press", "exclamation mark: !".
LEADING_LABEL = re.compile(r"^[^:]{1,40}: ")


def is_fragment(word):
    """Whether a relation item's word is part of the text around a term rather than a term: cut off inside a bracket
    or a quotation ("Canada)", "river poplar (Populus balsamifera"), a label and a colon before it (LEADING_LABEL), or
    a unit's gloss ("= 1.609344 km"). Read only of an item with no entry of its own (a page title is a term whatever
    its characters). The build's Wiktionary file has 553 such items with no entry, of 1,855,576 items the markup filter
    (is_term) passes; the 429 in related and derived lists were dropped anyway, as targets with no entry
    (resolve_target_pos), and up to v1.6.0, and in v1.6.1 until 20 Nov 2026, the other 124 were targets: "imperial
    system synonyms = 1.609344 km", "low synonyms Synonyms: immoral", "punctuation mark hyponyms exclamation mark: !"
    (Oliver, 20 Nov 2026)."""
    return (any(word.count(a) != word.count(b) for a, b in ("()", "[]", "{}")) or word.count('"') % 2 == 1
            or word.startswith("=") or bool(LEADING_LABEL.match(word)))


# The class of a relation's target that has no entry: HOnK's class for a concept of no known part of speech.
UNKNOWN_CLASS = 'Concept'
# Lists of words related by form or origin (Wiktionary's "Derived terms" and "Related terms" sections), whose note
# names the list, not one of the word's senses.
WORD_LISTS = frozenset({'derived', 'related'})
# Wording of a related/derived list's note that says its terms are not related to the headword ("etymologically
# unrelated terms", "not etymologically related", 'terms containing "dai" of different etymology', "not to be confused
# with"), and of one that marks them as confusable with it ("Similarly named but unrelated fields", "Similar-looking but
# unrelated terms, not to be confused with the above").
UNRELATED_NOTE = re.compile(r"unrelated|not (?:etymologically )?related|different etymology|not to be confused",
                            re.IGNORECASE)
CONFUSABLE_NOTE = re.compile(r"confus|similar|look|sound|named", re.IGNORECASE)


def item_relation(class_type, note):
    """The relation an item listed under *class_type* is given, from its note (the item's "sense"). An item of a
    related or derived list whose note says it is unrelated is not related: a confusable term (etymology, entomology)
    is neqTo the headword; a term that merely contains the word with another origin ("etymologically unrelated terms
    containing 'con'": air-con) has no relation to it, and None is returned. Up to v1.6.0 every item whose note held
    "unrelated", in any list, was neqTo: 280 terms of another origin with no relation stated; "not to be confused with"
    and "not etymologically related" lists stayed related (French Guiana related to French Guinea); and a synonym whose
    sense label reads "unrelated and unspecialized" (eclectic, heterogeneous) was neqTo: other lists' notes name a
    sense, not a relation."""
    note = note or ''
    if class_type not in WORD_LISTS or not UNRELATED_NOTE.search(note):
        return class_type
    return 'neqTo' if CONFUSABLE_NOTE.search(note) else None


# Relations that say what form a word is ("plural of mouse", "alternative spelling of colour"). Wiktionary states
# them on a form-of definition line, which wiktextract stores as a sense, but they hold of the word wherever they are
# stated, so v1.6.1 reads them from senses too, onto the word (Oliver, 20 Nov 2026). The other relations a sense
# states (synonyms, antonyms, hypernyms, ...) hold of that meaning only and are not read: v1.6.1 has no Wiktionary
# sense nodes to state them of.
WORD_FORM_RELATIONS = frozenset({'form_of', 'alt_of'})
# An alternative-form sense tagged "abbreviation" (Wiktionary's abbreviation, acronym, initialism, clipping, ellipsis
# and contraction templates) names the words it abbreviates (USA: United States Army), which are no spelling of it:
# formOf would state a falsehood (and the curated layer reads formOf as synonymy: "in formOf inch"). Not read.
NOT_A_FORM = {'alt_of': ('abbreviation',)}


def form_targets(sense, items, is_entry=None):
    """The words a form-of or alternative-form sense names. One target is the target. Several whose ", "-join is in
    the sense's gloss are one target wiktextract split at its commas, sometimes with gloss text after it ("heating",
    "ventilation", "and air conditioning"): which is the target cannot be read, so none is. Several otherwise are
    several targets ("license or licence"), of which those that have an entry are kept (*is_entry*), not a split-off
    phrase ("for humorous")."""
    words = [item.get('word') for item in items if item.get('word')]
    if len(words) < 2:
        return items
    if ", ".join(words) in " ".join(sense.get('glosses') or []):
        return []
    return [item for item in items if is_entry is None or is_entry(item.get('word'))]


def relation_items(entry, class_type, is_entry=None):
    """The items an entry gives for a relation, all stated of the word: its entry-level list, as v1.6.0 read it, and,
    for a form relation (WORD_FORM_RELATIONS), the items of each sense that states it (form_targets), but for senses
    whose tags say they are no form of it (NOT_A_FORM). Up to v1.6.0 only the entry level was read: of the dump, 526,165
    form_of and 167,589 alt_of items inside senses (against 3 entry-level form_of lists), though the mapping maps them."""
    yield from entry.get(class_type) or []
    if class_type not in WORD_FORM_RELATIONS:
        return
    for sense in entry.get('senses') or []:
        tags = sense.get('tags') or ()
        if any(t in tags for t in NOT_A_FORM.get(class_type, ())):
            continue
        yield from form_targets(sense, sense.get(class_type) or [], is_entry)


def definition(sense):
    """A sense's own definition: its last gloss (wiktextract gives a subsense its parent's gloss first). Read only to
    parse a form-of sense; no definition is written to the graph."""
    glosses = sense.get('glosses') or []
    return glosses[-1] if glosses else None


def class_names(tree):
    """Every class name in a part of ontology_classes.json (keys at every depth, the file's layout keys aside)."""
    names = []
    for key, sub in tree.items():
        if key in ('classes', 'properties'):
            continue
        names.append(key)
        if isinstance(sub, dict):
            names += class_names(sub.get('classes', sub) if 'classes' in sub else sub)
    return names


def category_of(class_name):
    """The Wiktionary category that names a class of English words: 'English', then the class's words with the last
    made plural ('CountableNoun' -> 'English countable nouns', 'MaleGivenName' -> 'English male given names',
    'PluraliaTantum' -> 'English pluralia tantum')."""
    words = re.sub(r'([a-z](?=[A-Z])|[A-Z](?=[A-Z][a-z]))', r'\1 ', class_name).lower().split(' ')
    last = words[-1]
    if last != 'tantum':
        if last.endswith('y') and len(last) > 1 and last[-2] not in 'aeiou':
            last = last[:-1] + 'ies'
        else:
            last += 'es' if last.endswith(('s', 'x', 'ch', 'sh')) else 's'
    return 'English ' + ' '.join(words[:-1] + [last])


def inflection(tags, properties, gloss=None):
    """The inflection a form-of sense's tags give (wiktextract: mice ['form-of', 'plural'], eaten ['form-of',
    'participle', 'past']), among *properties*, the word's part of speech's own: a participle with its tense is a
    "present participle" or "past participle".

    wiktextract gives a regular verb's "simple past and past participle of walk" the tags of "past participle of eat"
    (participle, past), so the sense's *gloss* decides: such a sense is both "past" and "past participle". A verb's
    "third-person" is the third-person singular present (walks, is), the one form English marks for person: "are",
    "third-person plural simple present of be", is not one."""
    found = {tag for tag in tags if tag in properties}
    if 'third-person' in found and 'singular' not in tags:
        found.discard('third-person')
    if 'participle' in found:
        for tense in ('present', 'past'):
            if tense in found and f"{tense} participle" in properties:
                found -= {tense, 'participle'}
                found.add(f"{tense} participle")
                if tense == 'past' and gloss and gloss.lower().startswith('simple past and past participle'):
                    found.add('past')
                break
    return found


class WiktionaryLoader(AbstractLoader):
    def __init__(self, builder):
        super().__init__(builder)
        self.source = "Wiktionary"
        self.edge_mappings = self.get_mappings(["edge"])
        self.word_class_cache = {}           # part of speech -> the categories, tags and properties of its words
        tags_path = self.config['local_files'].get('wiktionary_tag_mappings_file')
        self.tag_mappings = {k: v for k, v in json.load(open(tags_path, encoding='utf-8')).items()
                             if not k.startswith('__')} if tags_path else {}
        self.verbose = self.config['general']['verbose']

    def parse_data(self):
        filepath = self.config['local_files']['wiktionary']
        logging.info(f"Loading Wiktionary data: '{filepath}'")

        entries = self.pickle_manager.load(filepath)
        if not entries:
            with open(filepath, 'r', encoding='utf-8') as f:
                entries = json.load(f)

            self.pickle_manager.save(filepath, entries)

        return entries

    def store_data(self, entries):
        # wiktextract's entries from Wiktionary's Thesaurus pages ("source": "thesaurus", 210 in v1.5.0's file) are lists
        # of words under a page title ("promiscuous woman"), notes among them ("NB: All terms are usually pejorative
        # unless stated otherwise."): not words. Their lists reach the words through the senses that point to them.
        # Up to v1.6.0 each title was a word with its list as synonyms.
        entries = [entry for entry in entries if entry.get('source') != 'thesaurus']
        word_to_pos = {
            key: {self.get_mapped_pos(item['pos']) for item in group}
            for key, group in itertools.groupby(sorted(entries, key=lambda x: x['word']), key=lambda x: x['word'])
        }
        # How many of a page's entries are of each part-of-speech family: an entry-level category belongs to the page
        # (wiktextract), so it is an entry's only when the entry is the page's one entry of its family.
        family_counts = Counter((item.get('word'), self.family_of(self.get_mapped_pos(item.get('pos'))))
                                for item in entries)

        def iterate_over_file(cursor=None):
            for data in tqdm(entries, desc="Processing Wiktionary Entries", disable=not self.verbose):
                term = data.get('word')
                lang = data.get('lang_code')

                if not term or not self.does_term_matches_language(lang):
                    continue

                # A word's classes and inflection, from its senses (word_classes). Up to v1.6.0 they came from any
                # category whose text contained a class or property name, entry-level ones included, which wiktextract
                # gives for the whole page: cat was a Name (taxon maintenance categories), mouse plural ("English nouns
                # with irregular plurals"), cupcake past ("en:Cakes and pastries"); and inflection was read from a field
                # no entry has: mice was not plural, walked no past participle.
                _, standardised_pos = self.normalise_data(term, data.get('pos'))
                classes = self.word_classes(standardised_pos)
                found_poses, found_props = set(), set()
                if family_counts[(term, classes['family'])] == 1:
                    # The page's category is this entry's: no other entry of the page is of its family (mouse, noun
                    # and verb: countable is the noun's; pond, noun and proper noun: "proper nouns" is neither's)
                    for category in data.get('categories', ()):
                        found_poses.update(classes['categories'].get(category, ()))
                for sense in data.get('senses', []):
                    for category in sense.get('categories', ()):
                        found_poses.update(classes['categories'].get(category, ()))
                    tags = sense.get('tags', ())
                    for tag in tags:
                        found_poses.update(classes['tags'].get(tag, ()))
                    if 'form-of' in tags:
                        found_props |= inflection(tags, classes['properties'], definition(sense))
                if not found_poses:
                    found_poses.add(standardised_pos)

                for pos in sorted(found_poses):
                    main_concept_id = self.get_or_create_concept(term, pos, cursor)
                    if not main_concept_id and self.mode == 'db':
                        continue

                    for class_type in list(self.edge_mappings.keys()):
                        for s_obj in relation_items(data, class_type, word_to_pos.__contains__):
                            c_item = s_obj.get('word')
                            if not c_item or not is_term(c_item):
                                continue
                            if is_fragment(c_item) and c_item not in word_to_pos:
                                continue

                            rel_type = item_relation(class_type, s_obj.get('sense'))
                            if rel_type is None:
                                continue

                            c_item_pos = self.resolve_target_pos(c_item, pos, class_type, word_to_pos)

                            for c_pos in c_item_pos:
                                c_id = self.get_or_create_concept(c_item, c_pos, cursor)
                                if (c_id and self.mode == 'db') or self.mode == 'graph':
                                    self.add_relation(
                                        {
                                            'id': main_concept_id,
                                            'term': term,
                                            'pos': pos
                                        },
                                        {
                                            'id': c_id,
                                            'term': c_item,
                                            'pos': c_pos
                                        },
                                        rel_type, 1.0, cursor)

                    for prop in sorted(found_props):
                        self.add_property({'id': main_concept_id, 'term': term}, prop, True, cursor)

        if self.mode == 'db':
            with self.conn.cursor() as cursor:
                iterate_over_file(cursor)

                self.conn.commit()
        else:
            iterate_over_file()

        logging.info("Finished loading Wiktionary data from file.")

    def resolve_target_pos(self, c_item, source_pos, class_type, word_to_pos):
        """Part(s) of speech to use for a relation *target* word.

        Previously every relation except ``related``/``derived`` forced the
        *source* word's POS onto the target, producing wrong-POS edges and
        phantom nodes (e.g. ``nonsense`` (noun) --synonym--> ``unreasoning``
        typed as a noun though it is only an adjective).

        - ``related``/``derived``: use the target's own POS(es); derivation is
          routinely cross-POS (``happy`` -> ``happiness``). Unknown target: drop.
        - other relations (synonym, antonym, hypernym, meronym, troponym, ...):
          POS-preserving when the target actually has the source POS (the common
          case, and avoids fanning out to every sense of a multi-POS target);
          otherwise use the target's real POS(es); if the target is unknown,
          Concept (UNKNOWN_CLASS): Wiktionary states the link, but nothing says what
          the target is.
        """
        target_poses = word_to_pos.get(c_item)
        if class_type in {'related', 'derived'}:
            return sorted(target_poses) if target_poses else []
        if target_poses and source_pos in target_poses:
            return [source_pos]
        if target_poses:
            return sorted(target_poses)
        # A target without an entry: nothing says what it is, so it takes Concept, HOnK's class for a concept of no
        # known part of speech (as ConceptNet's untyped concepts). Up to v1.6.0 it took the source word's class:
        # 75,733 targets typed wrongly (";" an Adjective, a Name and a Verb).
        return [UNKNOWN_CLASS]

    def family_of(self, pos):
        """The part of speech of ontology_classes.json whose classes *pos* is among (ProperNoun -> Noun), or None."""
        families = self.graph_manager.lemma_mappings
        if pos in families:
            return pos
        return next((name for name, spec in families.items() if pos in class_names(spec.get('classes', {}))), None)

    def word_classes(self, pos):
        """For words of part of speech *pos*: {'family', 'categories': {category: classes}, 'tags': {tag: classes},
        'properties': inflection names}. The classes are those under *pos*'s part of speech in ontology_classes.json
        (a ProperNoun's are a Noun's): a class is named by the Wiktionary category category_of gives, or by a sense
        tag of wk_tag_mappings.json. The properties are the part of speech's own."""
        if pos not in self.word_class_cache:
            families = self.graph_manager.lemma_mappings
            family = self.family_of(pos)
            spec = families.get(family, {}) if family else {}
            names = class_names(spec.get('classes', {}))
            categories = {}
            for name in names:
                categories.setdefault(category_of(name), []).append(name)
            self.word_class_cache[pos] = {'family': family, 'categories': categories,
                                          'tags': self.tag_mappings.get(family, {}),
                                          'properties': set(spec.get('properties', ()))}
        return self.word_class_cache[pos]
