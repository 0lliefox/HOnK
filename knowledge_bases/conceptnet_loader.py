import json
import logging
from collections import Counter

from tqdm import tqdm

from .abstract_loader import AbstractLoader


def concept(uri):
    """(term, POS, sub-sense) of a ConceptNet concept URI: /c/en/magenta/n/wn/act -> ('magenta', 'n', 'wn/act').
    A URI without a POS has ConceptNet's 'c' (concept), and one without a disambiguation suffix no sub-sense."""
    parts = uri.split("/")
    term = parts[3] if len(parts) > 3 else ""
    pos = parts[4] if len(parts) > 4 else parts[1]
    return term, pos, "/".join(parts[5:]) or None


def read_names(path):
    """{concept URI: name} from tools/conceptnet_names.py's file, which lists the concepts named other than their URI
    term; {} for no file (every concept then takes ConceptNet's own label, its URI term)."""
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return dict(line.rstrip("\n").split("\t", 1) for line in f if line.strip())


class ConceptNetLoader(AbstractLoader):
    """ConceptNet's assertions: one row per assertion, made by ConceptNet's own last build step (combine_assertions,
    conceptnet5 fda1b39) from HOnK v1.5.0's ConceptNet file, so its rows' weights are summed and scaled and down-voted
    and blocklisted assertions are dropped by ConceptNet itself. A concept is its URI (term, POS and disambiguation
    suffix), named from the file of names (tools/conceptnet_names.py) or by its URI term.

    Up to v1.6.0 the loader read that file's rows themselves, one per contributor or vote: a down-vote (weight -1)
    became a positive statement and one assertion up to five statements (dog Antonym cat: four statements and one to
    "a cat", where ConceptNet has one edge of weight 3.686); and it named each end by the row's surface text, which
    ConceptNet's Wiktionary reader writes root first for DerivedFrom while the URIs run derived first, so "a dog",
    "your dog" and "dog" were three concepts and "derived from" ran backwards."""

    def __init__(self, builder):
        super().__init__(builder)
        self.source = "ConceptNet"
        self.verbose = self.config['general']['verbose']

    def parse_data(self):
        files = self.config['local_files']
        filepath = files['conceptnet']
        logging.info(f"Loading ConceptNet data from local file: '{filepath}'...")
        try:
            names = read_names(files.get('conceptnet_names'))
            return open(filepath, 'r', encoding='utf-8'), names
        except FileNotFoundError:
            logging.error(f"ConceptNet file not found at '{filepath}' (or its names file)")
            raise

    def node(self, uri, names, cursor):
        """The loader's record of a concept URI ({'id', 'term', 'pos', 'sense'}), or None if it has no name. A sense
        exists only where ConceptNet disambiguates the term (magenta/n/wn/act); bare and POS-only URIs are the term's
        hub (Fix A)."""
        term, pos, sub = concept(uri)
        name = names.get(uri) or term.replace("_", " ")
        if not name.strip():
            return None
        sense = f"{pos}/{sub}" if sub else None
        return {'id': self.get_or_create_concept(name, pos, cursor, sense=sense), 'term': name, 'pos': pos,
                'sense': sense}

    def store_data(self, data):
        if data is None:
            return
        file_handle, names = data
        prefix = f"/c/{self.config['general']['language']}/"
        self.skipped = Counter()

        def iterate_over_file(cursor=None):
            for line in tqdm(file_handle, desc="Processing ConceptNet assertions", disable=not self.verbose):
                _, rel, start, end, info = line.rstrip("\n").split("\t")
                if not start.startswith(prefix):
                    continue
                is_url = rel == "/r/ExternalURL"
                if not is_url and not end.startswith(prefix):
                    continue
                # ConceptNet's documentation: the dbpedia/ relations are not for use
                # (https://github.com/commonsense/conceptnet5/wiki/Relations).
                if "dbpedia/" in rel:
                    self.skipped["a dbpedia/ relation"] += 1
                    continue
                # Links with a fragment are to WordNet RDF's phrase components (wn31/a+little+bird+told+me-p#Component-1),
                # which identify a word's place in a phrase, not the word.
                if is_url and "#" in end:
                    self.skipped["a link to a WordNet phrase component"] += 1
                    continue
                s = self.node(start, names, cursor)
                o = None if is_url else self.node(end, names, cursor)
                if s is None or (not is_url and o is None):
                    self.skipped["an end without a name"] += 1
                    continue
                if is_url:
                    self.add_url(s, end, cursor)
                else:
                    self.add_relation(s, o, rel[len("/r/"):], float(json.loads(info)['weight']), cursor)

        try:
            if self.mode == 'db':
                with self.conn.cursor() as cursor:
                    iterate_over_file(cursor)
                    self.conn.commit()
            else:
                iterate_over_file()
        finally:
            file_handle.close()
        if self.skipped:
            logging.info(f"ConceptNet: not loaded {dict(sorted(self.skipped.items()))}")
