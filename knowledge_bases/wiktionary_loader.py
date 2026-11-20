import itertools
import json
import logging
import re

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


class WiktionaryLoader(AbstractLoader):
    def __init__(self, builder):
        super().__init__(builder)
        self.source = "Wiktionary"
        self.edge_mappings = self.get_mappings(["edge"])
        self.cached_lemma_data = {} # Cache for pre-compiled regex patterns and class names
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

        def iterate_over_file(cursor=None):
            for data in tqdm(entries, desc="Processing Wiktionary Entries", disable=not self.verbose):
                term = data.get('word')
                lang = data.get('lang_code')

                if not term or not self.does_term_matches_language(lang):
                    continue

                found_poses = set()
                found_props = set()
                pos = data.get('pos')
                
                # Use normalise_data to get standardised POS, but we only need the POS here
                _, standardised_pos = self.normalise_data(term, pos)

                current_lemma_data = self.cached_lemma_data.get(standardised_pos)

                if not current_lemma_data:
                    if standardised_pos in self.graph_manager.lemma_mappings:
                        lemmas = self.graph_manager.lemma_mappings[standardised_pos]
                        all_class_names = self.builder.get_all_keys(lemmas['classes'])
                        all_properties = lemmas['properties']

                        searchable_classes = []
                        for class_name in all_class_names:
                            search_term = re.sub(r'([a-z](?=[A-Z])|[A-Z](?=[A-Z][a-z]))', r'\1 ', class_name).lower()
                            pattern = r'\b' + re.escape(search_term)
                            searchable_classes.append((re.compile(pattern, re.IGNORECASE), class_name))

                        searchable_properties = []
                        for prop_name in all_properties:
                            pattern = r'\b' + re.escape(prop_name)
                            searchable_properties.append(re.compile(pattern, re.IGNORECASE))

                        current_lemma_data = {
                            'searchable_classes': searchable_classes,
                            'searchable_properties': searchable_properties,
                            'all_properties': all_properties  # Keep original for post-processing
                        }
                        self.cached_lemma_data[standardised_pos] = current_lemma_data
                    else:
                        # If standardised_pos is not in lemma_mappings, we still need to cache this fact
                        current_lemma_data = {
                            'searchable_classes': [],
                            'searchable_properties': [],
                            'all_properties': []
                        }
                        self.cached_lemma_data[standardised_pos] = current_lemma_data

                searchable_classes = current_lemma_data['searchable_classes']
                searchable_properties = current_lemma_data['searchable_properties']
                all_properties = current_lemma_data['all_properties']

                if searchable_classes:  # Only extract if there are classes to search for
                    categories = data.get('categories', [])
                    self.extract_classes(categories, found_poses, searchable_classes)

                    tags = data.get('tags', [])
                    self.extract_properties(categories + tags, found_props, searchable_properties, all_properties)
                else:
                    found_poses.add(standardised_pos)

                senses = data.get('senses', [])
                for sense in senses:

                    # Search through glosses to find extra POS tags
                    if searchable_classes:
                        self.extract_classes(sense.get('categories', []), found_poses, searchable_classes)

                if len(found_poses) == 0:
                    found_poses.add(standardised_pos)

                if not found_poses:
                    logging.warning(f"No POS tags found for '{term}'")
                    continue

                for pos in found_poses:
                    main_concept_id = self.get_or_create_concept(term, pos, cursor)
                    if not main_concept_id and self.mode == 'db':
                        continue

                    for class_type in list(self.edge_mappings.keys()):
                        for s_obj in data.get(class_type, []):
                            c_item = s_obj.get('word')
                            if not c_item or not is_term(c_item):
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

                    for prop in found_props:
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
            return list(target_poses) if target_poses else []
        if target_poses and source_pos in target_poses:
            return [source_pos]
        if target_poses:
            return list(target_poses)
        # A target without an entry: nothing says what it is, so it takes Concept, HOnK's class for a concept of no
        # known part of speech (as ConceptNet's untyped concepts). Up to v1.6.0 it took the source word's class:
        # 75,733 targets typed wrongly (";" an Adjective, a Name and a Verb).
        return [UNKNOWN_CLASS]

    def extract_classes(self, categories, found_poses, searchable_classes):
        for category in categories:
            for pattern, original_class_name in searchable_classes:
                if pattern.search(category):
                    found_poses.add(original_class_name)

    def extract_properties(self, categories, found_props, searchable_properties, all_properties):
        if searchable_properties:
            for category in categories:
                for idx, pattern in enumerate(searchable_properties):
                    if pattern.search(category):
                        found_props.add(all_properties[idx])

        if 'participle' in found_props:
            if 'present' in found_props:
                found_props.add('present participle')
                found_props.remove('present')
                found_props.remove('participle')
            elif 'past' in found_props:
                found_props.add('past participle')
                found_props.remove('past')
                found_props.remove('participle')
