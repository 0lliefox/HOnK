import csv
import json
import logging

from tqdm import tqdm

from knowledge_bases.abstract_loader import AbstractLoader


class GeoNamesLoader(AbstractLoader):
    def __init__(self, builder):
        super().__init__(builder)
        self.source = "GeoNames"
        self.verbose = self.config['general']['verbose']

        # Check if GeoNames data exists in the database
        if self.mode == 'db':
            with self.conn.cursor() as cursor:
                cursor.execute("SELECT 1 FROM concepts WHERE source = 'GeoNames' LIMIT 1;")
                self.geonames_data_exists = cursor.fetchone() is not None
        else:
            self.geonames_data_exists = False

        self.map_cache_filepath = f"{self.config['local_files']['cache']}/geonames_map.pkl"
        self.id_term_map = {}
        if self.mode == 'db' and self.geonames_data_exists:
             self.id_term_map = self.pickle_manager.load(self.map_cache_filepath)
        
        with open(self.config['local_files']['geonames_ignore'], 'r') as f:
            # Strip newlines and lower-case for a robust, case-insensitive
            # membership test: readlines() previously kept the trailing "\n",
            # so "city center\n" never matched the newline-free GeoNames name.
            self.ignore_names = {line.strip().lower() for line in f if line.strip()}
        with open(self.config['local_files']['geonames_feature_codes'], 'r') as f:
            self.feature_codes = json.load(f)
        with open(self.config['local_files']['geonames_links'], 'r') as f:
            self.links = json.load(f)

    def parse_data(self):
        filepath = self.config['local_files']['geonames']
        hierarchy_filepath = self.config['local_files']['geonames_hierarchy']
        with open(hierarchy_filepath, 'r') as f:
            hierarchy = json.load(f)

        needed_ids = set()
        if self.mode == 'graph' or not self.geonames_data_exists:
            self.id_term_map = {}

            for parent, children in hierarchy.items():
                needed_ids.add(str(parent))
                needed_ids.update(str(child) for child in children)

            f = open(filepath, 'r')
            reader = csv.reader(f, delimiter='\t')
            return (f, reader, hierarchy, needed_ids)

        return (None, None, hierarchy, needed_ids)

    def store_data(self, data):
        if data is None:
            return

        file_handle, reader, hierarchy, needed_ids = data

        try:
            def iterate_over_file(cursor=None):
                # reader is an iterator (if not None)
                if reader:
                    for line in tqdm(reader, desc="Processing GeoNames", disable=not self.verbose):
                        n_id, name, _, translations, _, _, feature_class, feature_code = line[
                            :8]  # https://download.geonames.org/export/dump/readme.txt

                        if name.strip().lower() in self.ignore_names:
                            continue

                        # 'A' is country, state, region: http://www.geonames.org/export/codes.html
                        if feature_class == 'A':
                            pos = 'GPE'
                        else:
                            pos = 'LOC'

                        # Key each GeoNames place by its geonameid, i.e. its source-level
                        # identity. Preserving source-level identity granularity is HOnK's core
                        # fidelity principle, so distinct same-name places (a city vs a building
                        # named "San Francisco") must stay distinct nodes rather than collapse to
                        # a surface name. The per-place Wikipedia URL then re-merges, through
                        # clustering, only the entries that are genuinely the same place.
                        if n_id in needed_ids:
                            self.id_term_map[n_id] = [name, pos]
                        current_id = self.get_or_create_concept(name, pos, cursor, sense=n_id)

                        if n_id in self.links:
                            self.add_url({'id': current_id, 'term': name, 'pos': pos, 'sense': n_id},
                                         self.links[n_id], cursor)

                        # Feature code might be empty, feature class is too general for instanceOf relationship (?)
                        if feature_code != '':
                            feature_instance = self.feature_codes.get(f"{feature_class}.{feature_code}")
                            if feature_instance:
                                feature_db_id = self.get_or_create_concept(feature_instance, "Noun", cursor)
                                self.add_relation(
                                    {
                                        'id': current_id,
                                        'term': name,
                                        'pos': pos,
                                        'sense': n_id
                                    },
                                    {
                                        'id': feature_db_id,
                                        'term': feature_instance,
                                        'pos': "Noun"
                                    },
                                    "instanceOf", 1, cursor)

                        if len(translations) > 0:
                            translations = translations.split(',')
                            for translation in translations:
                                if name != translation and translation != '':
                                    self.add_property({'id': current_id, 'term': name, 'sense': n_id},
                                                      'alternativeOf', translation, cursor)

                    self.pickle_manager.save(self.map_cache_filepath, self.id_term_map)

                for parent, children in tqdm(hierarchy.items(), desc="Processing GeoNames hierarchy",
                                             total=len(hierarchy)):
                    parent = self.check_id(str(parent))
                    if parent and parent in self.id_term_map:
                        parent_term, parent_pos = self.id_term_map[parent]
                        parent_db_id = self.get_or_create_concept(parent_term, parent_pos, cursor, sense=parent)
                        for child in children:
                            child = self.check_id(str(child))
                            if child and child in self.id_term_map:
                                child_term, child_pos = self.id_term_map[child]
                                child_db_id = self.get_or_create_concept(child_term, child_pos, cursor, sense=child)
                                self.add_relation(
                                    {
                                        'id': child_db_id,
                                        'term': child_term,
                                        'pos': child_pos,
                                        'sense': child
                                    },
                                    {
                                        'id': parent_db_id,
                                        'term': parent_term,
                                        'pos': parent_pos,
                                        'sense': parent
                                    },
                                    "partOf",
                                    1, cursor)

            if self.mode == 'db':
                with self.conn.cursor() as cursor:
                    iterate_over_file(cursor)
                    self.conn.commit()
            else:
                iterate_over_file()
        finally:
            if file_handle:
                file_handle.close()

    def check_id(self, c_id):
        """The id itself if it names a loaded place, else None. Up to v1.6.0 a missing id was looked up in
        alternates_map.json, taken for GeoNames' redirects; but that map is alternateNamesV2's first column, the id of a
        name record, which shares the places' number range (12.1M of its 16.8M ids are place ids too), so the lookup
        reached unrelated places: La Trinidad Village partOf Aybechi, Fazenda Progresso partOf Milan, Spring Valley
        Guard Station partOf Gwalior. GeoNames publishes no successor for a deleted place."""
        return c_id if c_id in self.id_term_map else None
