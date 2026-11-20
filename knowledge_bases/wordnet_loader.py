import logging
import os
import ssl
from collections import defaultdict
import urllib.parse

import nltk
from nltk import word_tokenize
from tqdm import tqdm

from .abstract_loader import AbstractLoader


WNP = 'http://wordnet-rdf.princeton.edu/ontology#'


class WordNetLoader(AbstractLoader):
    CACHE_NAME = 'synset_data_with_sense_relations'

    def __init__(self, builder):
        super().__init__(builder)
        self.source = "WordNet"
        self.mappings = self.get_mappings(["edge", "pos"])
        self.verbose = self.config['general']['verbose']
        self.graph_type = self.builder.graph_type

        try:
            _create_unverified_https_context = ssl._create_unverified_context
        except AttributeError:
            pass
        else:
            ssl._create_default_https_context = _create_unverified_https_context

        nltk_packages = [
            'averaged_perceptron_tagger',
            'averaged_perceptron_tagger_eng',
            'punkt_tab'
        ]
        for nltk_package in nltk_packages:
            try:
                if nltk_package == 'punkt_tab':
                    nltk.data.find('tokenizers/punkt_tab')
                else:
                    nltk.data.find(f'taggers/{nltk_package}')
            except LookupError:
                if os.environ.get('SLURM_JOB_ID'):
                    logging.error(
                        f"NLTK resource '{nltk_package}' missing on compute node. "
                        f"Please run 'python -c \"import nltk; nltk.download('{nltk_package}')\"' "
                        "on the login node before submitting."
                    )
                else:
                    logging.info(f"Downloading NLTK's '{nltk_package}'...")
                    nltk.download(nltk_package)

    def parse_data(self):
        filepath = self.config['local_files']['wordnet']
        try:
            # 'synset_data' until v1.6.0, whose caches hold no sense-level relations: never read one as this shape.
            synset_data = self.pickle_manager.load(self.CACHE_NAME)
            if not synset_data:
                logging.info(f"Loading WordNet data from file: '{filepath}'...")
                logging.info("Parsing WordNet file (this may take a few minutes)...")

                file_extension = os.path.splitext(filepath)[1].lower()

                if self.graph_type == 'oxigraph':
                    import pyoxigraph
                    g = pyoxigraph.Store()

                    if file_extension in ['.ttl', '.turtle']:
                        rdf_format = pyoxigraph.RdfFormat.TURTLE
                    elif file_extension == '.nt':
                        rdf_format = pyoxigraph.RdfFormat.N_TRIPLES
                    else:
                        logging.warning(
                            f"Unknown WordNet file extension '{file_extension}'. Attempting to parse as Turtle.")
                        rdf_format = pyoxigraph.RdfFormat.TURTLE

                    with open(filepath, 'rb') as f:
                        g.load(f, format=rdf_format)
                else:
                    from rdflib import Graph
                    g = self.pickle_manager.load(filepath)
                    if not g:
                        g = Graph()

                        rdf_format = 'turtle'
                        if file_extension == '.nt':
                            rdf_format = 'nt'
                        elif file_extension in ['.rdf', '.xml']:
                            rdf_format = 'xml'

                        g.parse(filepath, format=rdf_format)
                        self.pickle_manager.save(filepath, g)

                logging.info("Finished parsing WordNet file.")

                synset_data = self.get_synsets(g)
                self.get_components(g, synset_data)
                self.get_relationships(g, synset_data)

                logging.info("Finished loading WordNet data from file.")

            return synset_data
        except FileNotFoundError:
            logging.error(f"WordNet file not found at '{filepath}'")

    def store_data(self, synset_data):
        synset_item_to_db_id = {}

        def iterate_over_file(cursor=None):
            logging.info("Processing and inserting WordNet concepts...")
            for synset_uri, data in tqdm(synset_data.items(), desc="Inserting WordNet Concepts",
                                         disable=not self.verbose):
                if '#Component' in synset_uri:
                    component_split = synset_uri.split('#Component-')
                    component_index = int(component_split[1]) - 1
                    component_parts = component_split[0][:-2].split('/')[-1].split('+')
                    component_to_relate = component_parts[int(component_split[1]) - 1]
                    full_component_label = ' '.join(component_parts)
                    full_component_db_id = self.get_or_create_concept(full_component_label, 'Phrase', cursor)

                    tagged_phrase = nltk.pos_tag(word_tokenize(full_component_label))
                    if tagged_phrase[component_index][0].lower() == component_to_relate.lower():
                        nltk_pos = tagged_phrase[component_index][1]
                    else:
                        for word, tag in tagged_phrase:
                            if word.lower() == component_to_relate.lower():
                                nltk_pos = tag
                                break

                    if 'classes' in self.graph_manager.pos_tag_mappings[nltk_pos]:
                        pos_classes = self.graph_manager.pos_tag_mappings[nltk_pos]['classes']
                    else:
                        pos_classes = [nltk_pos]

                    for pos_class in pos_classes:
                        component_to_relate_db_id = self.get_or_create_concept(component_to_relate, pos_class, cursor)

                        self.add_relation({
                            'id': full_component_db_id,
                            'term': full_component_label,
                            'pos': 'Phrase'
                        },
                            {
                                'id': component_to_relate_db_id,
                                'term': component_to_relate,
                                'pos': pos_class
                            },
                            'compositeFormWith', 1.0, cursor)

                        if isinstance(pos_classes, dict) and 'properties' in pos_classes.get(pos_class, {}):
                            for prop in pos_classes[pos_class]['properties']:
                                self.add_property(
                                    {
                                        'id': component_to_relate_db_id,
                                        'term': component_to_relate
                                    },
                                    prop, True, cursor)
                else:
                    if data['pos'] == 'phrase':
                        pos = 'Phrase'
                        if data['phrase_type']:
                            pos = self.get_mapped_pos(data['phrase_type'])
                    elif data['lexical_domain'] != 'unlabeled':
                        pos = self.get_mapped_pos(data['lexical_domain'])
                    else:
                        pos = self.get_mapped_pos(data['pos'])

                    if (pos == '' or pos.lower() == data['pos']) and data['lexical_domain'] not in ['', 'unlabeled']:
                        lexical_pos, lexical_domain = data['lexical_domain'].split('.')
                        pos = self.get_mapped_pos(lexical_pos)
                        lexical_domain_db_id = self.get_or_create_concept(lexical_domain, pos, cursor)
                    else:
                        lexical_domain = None

                    # Fix A: WordNet senses are keyed by lexical_domain so distinct synsets
                    # sharing a lemma (e.g. the four "Alabama" noun senses) become distinct
                    # nodes at source. sense=None for unlabelled/phrase synsets (hub).
                    synset_sense = data['lexical_domain'] if data['lexical_domain'] not in ('', 'unlabeled') else None

                    # Sorted alphabetically by the lemma term (x[1]) to guarantee identical 'eq' edge directions
                    lemma_db_ids = sorted(
                        [[self.get_or_create_concept(term, pos, cursor, sense=synset_sense), term]
                         for term, uri in data['lemmas'].items()],
                        key=lambda x: x[1]
                    )

                    for db_id, term in lemma_db_ids:
                        synset_item_to_db_id[(synset_uri, term)] = [db_id, term, pos, synset_sense]

                        self.add_url(
                            {'id': db_id, 'term': term, 'pos': pos, 'sense': synset_sense},
                            data['lemmas'][term],
                            cursor
                        )

                        if lexical_domain:
                            self.add_relation(
                                {
                                    'id': db_id,
                                    'term': term,
                                    'pos': pos,
                                    'sense': synset_sense
                                },
                                {
                                    'id': lexical_domain_db_id,
                                    'term': lexical_domain,
                                    'pos': pos
                                },
                                'relatedTo', 1.0, cursor)

                    if len(lemma_db_ids) > 1:
                        for i in range(len(lemma_db_ids)):
                            for j in range(i + 1, len(lemma_db_ids)):
                                self.add_relation({
                                    'id': lemma_db_ids[i][0],
                                    'term': lemma_db_ids[i][1],
                                    'pos': pos,
                                    'sense': synset_sense
                                },
                                    {
                                        'id': lemma_db_ids[j][0],
                                        'term': lemma_db_ids[j][1],
                                        'pos': pos,
                                        'sense': synset_sense
                                    }, 'eq', 1.0, cursor)

            synset_uri_to_db_ids = defaultdict(list)
            for (synset_uri, lemma), db_id in synset_item_to_db_id.items():
                synset_uri_to_db_ids[synset_uri].append(db_id)

            logging.info("Adding mapped semantic relationships...")
            # Sorted alphabetically by URI to guarantee deterministic processing order
            for synset_uri, data in tqdm(sorted(synset_data.items()), desc="Adding WordNet Relations",
                                         disable=not self.verbose):
                for lemma, uri in data['lemmas'].items():
                    l_key = synset_uri, lemma
                    if l_key not in synset_item_to_db_id: continue
                    for rel_fragment, related_uri in data['relations']:
                        related_db_ids = synset_uri_to_db_ids.get(related_uri, [])
                        if len(related_db_ids) == 0: continue

                        # Only process relations that have a known mapping; the actual
                        # renaming, swap, and negated flag are applied later by
                        # add_relation_to_graph (graph_funcs_*.py) when normalise_pos=True.
                        # Do not pre-apply the mapping here — that would cause the transform
                        # to be applied twice in graph mode, and produce inconsistent relation
                        # names versus other loaders in DB mode.
                        if not self.mappings.get(rel_fragment.lower()):
                            continue

                        for related_id in related_db_ids:
                            start_id, end_id = synset_item_to_db_id[l_key], related_id
                            self.add_relation(
                                {
                                    'id': start_id[0],
                                    'term': start_id[1],
                                    'pos': start_id[2],
                                    'sense': start_id[3]
                                },
                                {
                                    'id': end_id[0],
                                    'term': end_id[1],
                                    'pos': end_id[2],
                                    'sense': end_id[3]
                                },
                                rel_fragment, 1.0, cursor)

            logging.info("Adding mapped sense-level relationships...")
            # WordNet states some relations (every antonym, some 'also' and domain_member_* links) between two senses,
            # not two synsets: each joins exactly the nodes of those two lemmas, not every lemma of the two synsets.
            for synset_uri, data in tqdm(sorted(synset_data.items()), desc="Adding WordNet Sense Relations",
                                         disable=not self.verbose):
                for rel_fragment, term, related_uri, related_term in sorted(data.get('sense_relations', ())):
                    if not self.mappings.get(rel_fragment.lower()):
                        continue
                    start_id = synset_item_to_db_id.get((synset_uri, term))
                    end_id = synset_item_to_db_id.get((related_uri, related_term))
                    if start_id is None or end_id is None:
                        continue
                    self.add_relation(
                        {'id': start_id[0], 'term': start_id[1], 'pos': start_id[2], 'sense': start_id[3]},
                        {'id': end_id[0], 'term': end_id[1], 'pos': end_id[2], 'sense': end_id[3]},
                        rel_fragment, 1.0, cursor)

        if getattr(self, 'mode', None) == 'db':
            with self.conn.cursor() as cursor:
                iterate_over_file(cursor)
                self.conn.commit()
        else:
            iterate_over_file()

    def get_sense_index(self, g, synset_data):
        """Each WordNet sense IRI -> (synset IRI, lemma) of the node its lemma has in that synset: the lemon:LexicalSense
        that references the synset, written as its entry's canonical form, when the synset has that lemma (exactly, or
        apart from case if only one lemma matches)."""
        sense_query = """
                    PREFIX lemon: <http://lemon-model.net/lemon#>

                    SELECT ?sense ?synset ?written
                    WHERE {
                        ?sense lemon:reference ?synset .
                        ?entry lemon:sense ?sense .
                        ?entry lemon:canonicalForm ?form .
                        ?form lemon:writtenRep ?written . FILTER(langMatches(lang(?written), "eng")) .
                    }
                """
        logging.info("Querying for WordNet senses...")
        if self.graph_type == 'oxigraph':
            senses = [(r['sense'].value, r['synset'].value, r['written'].value) for r in g.query(sense_query)]
        else:
            senses = [(str(r.sense), str(r.synset), str(r.written)) for r in g.query(sense_query)]
        sense_index, unplaced = {}, 0
        for sense_uri, synset_uri, written in sorted(senses):
            data = synset_data.get(synset_uri)
            if data is None:
                continue
            if written in data['lemmas']:
                sense_index[sense_uri] = (synset_uri, written)
                continue
            same = [lemma for lemma in data['lemmas'] if lemma.lower() == written.lower()]
            if len(same) == 1:
                sense_index[sense_uri] = (synset_uri, same[0])
            else:
                unplaced += 1
        logging.info(f"Found {len(senses)} sense rows; {len(sense_index)} placed on a lemma, {unplaced} not.")
        return sense_index

    def get_relationships(self, g, synset_data):
        """Relations between synsets go to `relations` as (relation, related synset). Relations WordNet states between
        two senses (until v1.6.1 never read: every antonym) go to their synset's `sense_relations` as (relation,
        lemma, related synset, related lemma). A relation may name a sense by an IRI whose case differs from the
        sense's own (Nonconformist antonym anglican-n#1-n; the sense is Anglican-n#1-n): it is read as the one sense it
        names apart from case, if there is only one."""
        logging.info("Querying for WordNet relationships using targeted queries...")
        relations_to_query = list(self.mappings.keys())
        total_relations_found = sense_rows = 0
        for data in synset_data.values():
            data.setdefault('sense_relations', set())
        sense_index = self.get_sense_index(g, synset_data)
        by_lower = defaultdict(list)
        for uri in sense_index:
            by_lower[uri.lower()].append(uri)

        def sense_of(uri):
            if uri in sense_index:
                return sense_index[uri]
            matches = by_lower.get(uri.lower(), ())
            return sense_index[matches[0]] if len(matches) == 1 else None

        for rel_fragment in tqdm(relations_to_query, desc="Querying Relation Types",
                                 disable=not getattr(self, 'verbose', False)):
            relation_query = f"""
                        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
                        PREFIX wnp: <http://wordnet-rdf.princeton.edu/ontology#>
                        PREFIX lemon: <http://lemon-model.net/lemon#>
                        SELECT ?subject ?kind ?object
                        WHERE {{
                            VALUES ?kind {{ wnp:Synset lemon:LexicalSense }}
                            ?subject wnp:{rel_fragment} ?object .
                            ?subject rdf:type ?kind .
                        }}
                    """
            try:
                relation_results = list(g.query(relation_query)) if self.graph_type == 'oxigraph' else g.query(
                    relation_query)
                for row in relation_results:
                    if self.graph_type == 'oxigraph':
                        subject_uri, kind, object_uri = row['subject'].value, row['kind'].value, row['object'].value
                    else:
                        subject_uri, kind, object_uri = str(row.subject), str(row.kind), str(row.object)

                    if kind == WNP + 'Synset':
                        total_relations_found += 1
                        if subject_uri in synset_data:
                            synset_data[subject_uri]['relations'].add((rel_fragment, object_uri))
                    else:
                        sense_rows += 1
                        start, end = sense_of(subject_uri), sense_of(object_uri)
                        if start is not None and end is not None:
                            synset_data[start[0]]['sense_relations'].add((rel_fragment, start[1], end[0], end[1]))
            except Exception as e:
                logging.warning(f"Could not query for relation '{rel_fragment}': {e}")

        logging.info(f"Found {total_relations_found} synset-level and {sense_rows} sense-level relationship rows.")
        logging.info(f"Aggregated data for {len(synset_data)} unique synsets.")

        self.pickle_manager.save(self.CACHE_NAME, synset_data)

    def get_components(self, g, synset_data):
        component_query = """
                    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
                    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                    PREFIX lemon: <http://lemon-model.net/lemon#>

                    SELECT ?component ?lemma
                    WHERE {
                        ?component rdf:type lemon:Component .
                        ?component rdfs:label ?lemma .
                    }
                """
        logging.info("Querying for WordNet Components...")
        component_results = list(g.query(component_query)) if self.graph_type == 'oxigraph' else g.query(
            component_query)
        logging.info(f"Found {len(component_results)} Component rows.")

        for row in tqdm(component_results, desc="Aggregating Component Data",
                        disable=not getattr(self, 'verbose', False)):
            if self.graph_type == 'oxigraph':
                component_uri = row['component'].value
                lemma_val = row['lemma'].value
            else:
                component_uri = str(row.component)
                lemma_val = str(row.lemma)

            if component_uri not in synset_data:
                synset_data[component_uri] = {
                    'lemmas': dict(),
                    'definition': "",
                    'pos': "",
                    'lexical_domain': "",
                    'phrase_type': "",
                    'relations': set()
                }
            synset_data[component_uri]['lemmas'][lemma_val] = component_uri

    def get_synsets(self, g):
        core_data_query = """
                    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
                    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                    PREFIX wnp: <http://wordnet-rdf.princeton.edu/ontology#>

                    SELECT ?synset ?lemma ?definition ?pos ?lexical_domain ?synset_member ?phrase_type
                    WHERE {
                        ?synset rdf:type wnp:Synset .
                        ?synset rdfs:label ?lemma . FILTER(langMatches(lang(?lemma), "eng")) .
                        ?synset wnp:gloss ?definition . FILTER(langMatches(lang(?definition), "eng")) .
                        ?synset wnp:part_of_speech ?pos_uri .
                        ?synset wnp:synset_member ?synset_member .

                        BIND(STRAFTER(STR(?pos_uri), STR(wnp:)) AS ?pos) .

                        OPTIONAL {
                            ?synset wnp:lexical_domain ?lex_domain_uri .
                            BIND(STRAFTER(STR(?lex_domain_uri), STR(wnp:)) AS ?lexical_domain) .
                        }

                        OPTIONAL {
                            ?synset wnp:phrase_type ?phrase_type_uri .
                            BIND(STRAFTER(STR(?phrase_type_uri), STR(wnp:)) AS ?phrase_type) .
                        }
                    }
                """
        logging.info("Querying for core WordNet concepts...")
        core_results = list(g.query(core_data_query)) if self.graph_type == 'oxigraph' else g.query(core_data_query)
        logging.info(f"Found {len(core_results)} core concept rows.")

        synset_data = {}
        seen_lemmas = {}

        for row in tqdm(core_results, desc="Aggregating Core Data", disable=not getattr(self, 'verbose', False)):
            if self.graph_type == 'oxigraph':
                synset_uri = row['synset'].value
                lemma_val = row['lemma'].value
                synset_member_val = row['synset_member'].value
                definition_val = row['definition'].value
                pos_val = row['pos'].value

                lex_domain_node = row['lexical_domain']
                phrase_type_node = row['phrase_type']
                lexical_domain_val = lex_domain_node.value if lex_domain_node is not None else ''
                phrase_type_val = phrase_type_node.value if phrase_type_node is not None else None
            else:
                synset_uri = str(row.synset)
                lemma_val = str(row.lemma)
                synset_member_val = str(row.synset_member)
                definition_val = str(row.definition)
                pos_val = str(row.pos)
                lexical_domain_val = str(row.get('lexical_domain', ''))
                phrase_type_val = str(row.phrase_type) if row.phrase_type is not None else None

            if synset_uri not in synset_data:
                synset_data[synset_uri] = {
                    'lemmas': dict(),
                    'definition': definition_val,
                    'pos': pos_val,
                    'lexical_domain': lexical_domain_val,
                    'phrase_type': phrase_type_val,
                    'relations': set()
                }
                seen_lemmas[synset_uri] = set()

            # Record that we have seen this label for this synset
            seen_lemmas[synset_uri].add(lemma_val)
            member_str = urllib.parse.unquote(synset_member_val.split('/')[-1][:-2]).replace('_', ' ')

            # If it's an exact match, assign it the specific member URI immediately
            if lemma_val.lower() == member_str.lower():
                synset_data[synset_uri]['lemmas'][lemma_val] = synset_member_val

        # Post-processing sweep: Ensure EVERY label we saw gets mapped correctly
        for synset_uri, lemmas in seen_lemmas.items():
            for lemma in lemmas:
                # If the lemma didn't get an exact member URI match during the loop,
                # fall back to the generic synset URI
                if lemma not in synset_data[synset_uri]['lemmas']:
                    synset_data[synset_uri]['lemmas'][lemma] = synset_uri

        return synset_data