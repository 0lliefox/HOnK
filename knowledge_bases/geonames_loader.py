import csv
import json
import logging

from tqdm import tqdm

from knowledge_bases.abstract_loader import AbstractLoader


# GPE (geo-political entity: a population, a government and a location, after ACE; OntoNotes, which the parsers
# downstream use, has "countries, cities, states", and LOC for the non-GPE locations) or LOC for a GeoNames place, by
# its feature class and code, from GeoNames' definitions (geonames.org/export/codes.html), fixed 16 Nov 2026 from the
# definitions alone, before any downstream result was seen. GPE: class A (administrative units) and class P
# (populated places: "a city, town, village, or other agglomeration of buildings where people live and work"), former
# ones included, as a former country is still a GPE; LOC: every other class, and these codes of A and P:
LOC_CODES = {
    "A.LTER": "leased area: a tract of land leased to another country, usually for military installations",
    "A.ZNB": "buffer zone: a zone recognized as a buffer between two nations",
    "A.PRSH": "parish: an ecclesiastical district",
    "P.PPLX": "section of populated place: part of a GPE, not one",
    "P.PPLL": "populated locality: an area similar to a locality (of indefinite boundaries)",
}
GPE_CLASSES = ("A", "P")
# FAC (facility: a functional, primarily man-made structure: buildings, airports, roads, railways, bridges, tunnels,
# dams, canals, ports; ACE 2005, OntoNotes 5). Oliver, 16 Nov 2026, from a code table checked before any build: every
# code of class S (spot, building, farm) and R (road, railroad) but these, natural or no structure, which stay LOC,
NOT_FAC_CODES = {
    "S.CAVE": "cave(s): a natural underground passageway or chamber",
    "S.BUR": "burial cave(s): a cave used for human burials",
    "R.TNLN": "natural tunnel: a cave that is open at both ends",
    "S.RKRY": "rookery: a breeding place of a colony of birds or seals",
    "S.OBPT": "observation point: a wildlife or scenic observation point",
    "S.ZNF": "free trade zone: an area, usually a section of a port, where goods may be received without duties",
    "S.WRCK": "wreck: the site of the remains of a wrecked vessel",
}
FAC_CLASSES = ("S", "R")
# and these man-made works of other classes (water, area), reservoirs and parks among them (Oliver's ruling).
FAC_CODES = frozenset({
    "H.CNL", "H.CNLA", "H.CNLB", "H.CNLD", "H.CNLI", "H.CNLN", "H.CNLQ", "H.CNLSB", "H.CNLX",     # canals, aqueducts
    "H.DCK", "H.DCKB",                                                                          # docks
    "H.DTCH", "H.DTCHD", "H.DTCHI", "H.DTCHM",                                                  # ditches
    "H.TNLC", "H.RSVT", "H.WLL", "H.WLLQ", "H.WLLS",                                            # canal tunnel, tanks, wells
    "H.RSV", "H.RSVI",                                                                          # reservoirs
    "L.PRT", "L.MILB", "L.NVB", "L.AMUS", "L.PRK",                                              # ports, bases, parks
})


def place_type(feature_class, feature_code):
    """'GPE', 'FAC' or 'LOC' for a GeoNames place. Up to v1.6.0 class A alone was GPE, so 4.83M cities, towns and
    villages were LOC, the type defined as non-GPE (Newcastle upon Tyne LOC); and HOnK had no FAC, so 2.7M buildings,
    roads, bridges, dams and canals were LOC too."""
    code = f"{feature_class}.{feature_code}"
    if feature_class in GPE_CLASSES and code not in LOC_CODES:
        return "GPE"
    if (feature_class in FAC_CLASSES and code not in NOT_FAC_CODES) or code in FAC_CODES:
        return "FAC"
    return "LOC"


def read_hierarchy(path):
    """GeoNames' hierarchy as {parentId: [(childId, type), ...]}, in file order. From its hierarchy.txt (parentId,
    childId, type: 'ADM' the administrative hierarchy, other types entered by users, often none), or from the
    {parentId: [childId, ...]} JSON that tools/create_geoname_files.py made from it up to v1.6.0, which dropped the
    type: every row is then untyped. A row naming one place twice is left out, as that tool did."""
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            return {str(p): [(str(c), "") for c in cs if str(c) != str(p)] for p, cs in json.load(f).items()}
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            cols = line.rstrip("\n").split("\t")
            if len(cols) >= 2 and cols[0] != cols[1]:
                out.setdefault(cols[0], []).append((cols[1], cols[2] if len(cols) > 2 else ""))
    return out


def hierarchy_relations(path):
    """{row type, lower case: HOnK relation} from the GeoNames mapping file; an untyped row and any type the file does
    not list keep the hierarchy's parent-child meaning, partOf."""
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return {label.lower(): m["rel"] for label, m in json.load(f).items()}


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
        
        with open(self.config['local_files']['geonames_feature_codes'], 'r') as f:
            self.feature_codes = json.load(f)
        with open(self.config['local_files']['geonames_links'], 'r') as f:
            self.links = json.load(f)

    def parse_data(self):
        filepath = self.config['local_files']['geonames']
        hierarchy = read_hierarchy(self.config['local_files']['geonames_hierarchy'])
        self.hierarchy_relations = hierarchy_relations(self.config['local_files'].get('geonames_edge_mappings_file'))

        needed_ids = set()
        if self.mode == 'graph' or not self.geonames_data_exists:
            self.id_term_map = {}

            for parent, children in hierarchy.items():
                needed_ids.add(str(parent))
                needed_ids.update(str(child) for child, _ in children)

            # GeoNames' place file is tab-separated with no quoting: read with the csv module's default dialect, a
            # name's own quotation marks were taken for field quotes and dropped ('"Vatikan"' became 'Vatikan').
            f = open(filepath, 'r', encoding='utf-8', newline='')
            reader = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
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

                        pos = place_type(feature_class, feature_code)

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
                        for child, row_type in children:
                            # The row's type, GeoNames' relation label: not every row is a part of its parent (51
                            # countries 'member of the commonwealth', a hotel 'identical' to a restaurant, an airport
                            # 'serving' a city); up to v1.6.0 the type was dropped and every row was partOf.
                            relation = self.hierarchy_relations.get(row_type.lower(), "partOf")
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
                                    relation,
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
