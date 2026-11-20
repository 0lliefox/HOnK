"""GeoNames: what v1.6.1 corrects in v1.6.0's loader, on rows of v1.5.0's own GeoNames files.

The loader runs in graph mode on small files written to a temporary folder, storing into recorders: no database.
"""
import json
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from knowledge_bases.geonames_loader import GeoNamesLoader  # noqa: E402

MAPPINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "supporting_files", "mappings",
                        "geonames_edge_mappings.json")


def _place(geonameid, name, feature_class, feature_code, country="GB"):
    """A row of the place file (allCountries), the columns the loader reads filled."""
    cols = [str(geonameid), name, name, "", "0", "0", feature_class, feature_code, country] + [""] * 10
    return "\t".join(cols) + "\n"


def _load(places, hierarchy, feature_map=None, alternates=None):
    """{geonameid: (name, type)} of the places stored, and the relations as (child id, relation, parent id)."""
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "places.csv"), "w", encoding="utf-8") as f:
        f.write("".join(places))
    if isinstance(hierarchy, dict):                           # v1.5.0's hierarchy.json: {parent: [children]}
        hierarchy_path = os.path.join(d, "hierarchy.json")
        with open(hierarchy_path, "w") as f:
            json.dump(hierarchy, f)
    else:                                                     # GeoNames' hierarchy.txt rows: (parent, child, type)
        hierarchy_path = os.path.join(d, "hierarchy.txt")
        with open(hierarchy_path, "w", encoding="utf-8") as f:
            f.write("".join("\t".join(row) + "\n" for row in hierarchy))
    concepts, relations = {}, []

    def add_concept(term, pos, sense=None):
        concepts[sense] = (term, pos)

    def add_relation(s, o, rel, weight, s_pos, o_pos, s_sense, o_sense, source=None):
        relations.append((s_sense, rel, o_sense))

    loader = GeoNamesLoader.__new__(GeoNamesLoader)          # skip __init__: no database, no shared files
    loader.config = {"local_files": {"geonames": os.path.join(d, "places.csv"), "geonames_hierarchy": hierarchy_path,
                                     "geonames_edge_mappings_file": MAPPINGS},
                     "general": {"verbose": False}}
    loader.mode, loader.verbose, loader.source = "graph", False, "GeoNames"
    loader.geonames_data_exists, loader.id_term_map, loader.map_cache_filepath = False, {}, os.path.join(d, "m.pkl")
    loader.alternate_names = alternates or {}                 # v1.6.0 read alternates_map.json; v1.6.1 does not
    loader.ignore_names = {"city center", "number", "the staircase"}   # v1.6.0's ignored_places.txt; v1.6.1 reads none
    loader.feature_codes, loader.links = feature_map or {}, {}
    loader.pickle_manager = SimpleNamespace(save=lambda *a: None, load=lambda *a: None)
    loader.builder = SimpleNamespace(should_cluster=False)
    loader.normalise_data = lambda term, pos: (term, pos)
    loader.graph_manager = SimpleNamespace(add_concept_to_graph=add_concept, add_relation_to_graph=add_relation,
                                           add_property_to_graph=lambda *a, **k: None)
    loader.store_data(loader.parse_data())
    return concepts, relations


def test_a_hierarchy_id_that_names_no_place_gives_no_edge():
    """La Trinidad Village's parent 1691817 was deleted from GeoNames; 1691817 is also the id of a name record of
    Aybechi in alternateNamesV2, which alternates_map.json (its first column) mapped to Aybechi: v1.6.0 stated
    "La Trinidad Village partOf Aybechi"."""
    places = [_place(1691812, "La Trinidad Village", "P", "PPL", "PH"), _place(524713, "Aybechi", "P", "PPL", "RU")]
    _, relations = _load(places, {"1691817": ["1691812"]}, alternates={"1691817": "524713"})
    assert relations == []


def test_a_hierarchy_edge_between_two_loaded_places_stays():
    places = [_place(2641170, "Newcastle upon Tyne", "P", "PPLA2"), _place(3333178, "Newcastle upon Tyne", "A", "ADM2")]
    _, relations = _load(places, {"3333178": ["2641170"]})
    assert relations == [("2641170", "partOf", "3333178")]


def test_every_place_is_loaded_whatever_its_name():
    """v1.6.0 skipped places named "City Center", "Number" or "The Staircase" (ignored_places.txt, "names that may be
    invalid"): 9 real GeoNames places, among them a populated place in Pakistan (7352401) and an Indian ADM3
    (12684941), and their hierarchy edges."""
    places = [_place(7352401, "City Center", "P", "PPL", "PK"), _place(1168579, "Pakistan", "A", "PCLI", "PK")]
    concepts, relations = _load(places, {"1168579": ["7352401"]})
    assert "7352401" in concepts and relations == [("7352401", "partOf", "1168579")]


def test_a_city_is_a_gpe_and_a_section_of_one_or_a_mountain_is_not():
    """OntoNotes' GPE is "countries, cities, states"; v1.6.0 typed class A alone GPE, so every city, town and village
    (class P, 4.83M places) was LOC, the type for non-GPE locations: Newcastle upon Tyne was LOC."""
    places = [_place(2641170, "Newcastle upon Tyne", "P", "PPLA2"), _place(2635167, "United Kingdom", "A", "PCLI"),
              _place(6690770, "Jesmond", "P", "PPLX"), _place(2634359, "Ben Nevis", "T", "MT"),
              _place(3333178, "Newcastle upon Tyne", "A", "ADM2")]
    concepts, _ = _load(places, {})
    assert {k: v[1] for k, v in concepts.items()} == {"2641170": "GPE", "2635167": "GPE", "6690770": "LOC",
                                                       "2634359": "LOC", "3333178": "GPE"}


def test_a_building_road_or_canal_is_a_fac_and_a_cave_is_not():
    """FAC, OntoNotes' third type beside GPE and LOC (a functional, primarily man-made structure): v1.6.0 had none and
    typed 2.7M buildings, farms, bridges, dams, stations, roads and railways LOC, the type for places that are neither
    GPE nor facility (mountains, rivers, regions). Oliver's code table of 16 Nov 2026."""
    places = [_place(6296620, "Newcastle Central Station", "S", "RSTN"), _place(2643743, "A1", "R", "RD"),
              _place(2654321, "Grand Union Canal", "H", "CNL"), _place(2650000, "Dan yr Ogof", "S", "CAVE"),
              _place(2655000, "Kielder Water", "H", "RSV"), _place(2656000, "River Tyne", "H", "STM")]
    concepts, _ = _load(places, {})
    assert {k: v[1] for k, v in concepts.items()} == {"6296620": "FAC", "2643743": "FAC", "2654321": "FAC",
                                                       "2650000": "LOC", "2655000": "FAC", "2656000": "LOC"}


def test_fac_is_declared_beside_gpe_and_loc():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "supporting_files", "mappings",
                           "ontology_classes.json")) as f:
        assert set(json.load(f)["Dimensions"]["classes"]) == {"LOC", "GPE", "FAC"}


def test_a_hierarchy_row_is_read_as_its_type_says():
    """GeoNames' hierarchy.txt gives each parent-child row a type: ADM for the administrative hierarchy, or a label
    entered by users (often none). v1.5.0's hierarchy.json, made from it by tools/create_geoname_files.py, dropped the
    type and every row became partOf: Belize and 50 other countries partOf the Commonwealth of Nations ('member of the
    commonwealth'), a hotel partOf the restaurant it is ('identical'), an airport partOf the city it serves ('serving').
    v1.6.0 has no memberOf, so membership is relatedTo."""
    places = [_place(3582678, "Belize", "A", "PCLI", "BZ"), _place(8505032, "Commonwealth of Nations", "L", "RGNE", ""),
              _place(3582302, "Belize District", "A", "ADM1", "BZ"), _place(3582300, "Belize City", "P", "PPLA", "BZ"),
              _place(1, "Hotel U Rausu", "S", "HTL", "CZ"), _place(2, "Restaurace U Rausu", "S", "REST", "CZ"),
              _place(2643743, "London", "P", "PPLC"), _place(2647216, "Heathrow Airport", "S", "AIRP")]
    rows = [("8505032", "3582678", "member of the commonwealth"), ("3582678", "3582302", "ADM"),
            ("3582302", "3582300", ""), ("2", "1", "identical"), ("2643743", "2647216", "serving"),
            ("3582300", "3582300", "")]                                          # a row naming one place twice: none
    _, relations = _load(places, rows)
    assert sorted(relations) == sorted([("3582678", "relatedTo", "8505032"), ("3582302", "partOf", "3582678"),
                                        ("3582300", "partOf", "3582302"), ("1", "eq", "2"),
                                        ("2647216", "relatedTo", "2643743")])


def test_every_type_in_v150s_hierarchy_file_is_mapped():
    with open(MAPPINGS, encoding="utf-8") as f:
        mapped = {k.lower() for k in json.load(f)}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "supporting_files", "kb", "GeoNames",
                        "hierarchy.txt")
    if not os.path.exists(path):
        return                                                               # the data file is not in every checkout
    with open(path, encoding="utf-8") as f:
        types = {line.rstrip("\n").split("\t")[2].lower() for line in f}
    assert types <= mapped
