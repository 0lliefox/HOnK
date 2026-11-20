"""A label is written as its source writes it.

Up to v1.6.0 the shared label clean-up (abstract_loader.normalise_term) turned every '_' into a space and deleted every
'"' for every source, and GeoNames' place file, tab-separated with no quoting, was read with the csv module's default
dialect, which took a name's quotation marks for field quotes: 14 places lost them ('"Vatikan"', '"Kostas Tsianos"
Theatre'), 11,847 GeoNames labels lost their spelling in all, and Parmenides' dependency label nmod_poss (which LaSSI
matches with the underscore) was written 'nmod poss'.
"""
import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from knowledge_bases.geonames_loader import GeoNamesLoader  # noqa: E402


def test_a_label_keeps_its_quotation_marks_and_underscores():
    loader = GeoNamesLoader.__new__(GeoNamesLoader)        # any loader: normalise_term is the shared one
    assert loader.normalise_term('"Kostas Tsianos" Theatre') == '"Kostas Tsianos" Theatre'
    assert loader.normalise_term("Samha_T") == "Samha_T"
    assert loader.normalise_term("nmod_poss") == "nmod_poss"
    assert loader.normalise_term("  Gateshead \n") == "Gateshead"
    assert loader.normalise_term(" ") == " "               # Parmenides' Punctuation


def test_the_place_file_is_read_without_quoting():
    row = "\t".join(["13526837", '"Kostas Tsianos" Theatre', "Kostas Tsianos Theatre", "", "0", "0", "S", "THTR", "GR"]
                    + [""] * 10) + "\n"
    d = tempfile.mkdtemp()
    path = os.path.join(d, "places.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write(row)
    loader = GeoNamesLoader.__new__(GeoNamesLoader)
    loader.config = {'local_files': {'geonames': path, 'geonames_hierarchy': os.path.join(d, 'h.json')}}
    with open(os.path.join(d, 'h.json'), 'w') as f:
        f.write('{}')
    loader.mode, loader.geonames_data_exists = 'graph', False
    loader.alternate_names = {}                            # v1.6.0's map (v1.6.1 reads none)
    f, reader, _, _ = loader.parse_data()
    try:
        assert next(reader)[1] == '"Kostas Tsianos" Theatre'
    finally:
        f.close()
