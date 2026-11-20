"""A build clears only a database a HOnK build created.

The default config once named the shared ontology_db with clear_db_on_start true and confirm_clear_db false, so a
build run with defaults dropped that database's tables without asking (until 14 Nov 2026). Whatever the config says,
a build now refuses to clear tables in a database that has no build marker; a new, empty database is fine, and the
build marks every database it sets up.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

from build_ontology import OntologyBuilder  # noqa: E402


class _Cursor:
    def __init__(self, existing):
        self.existing, self.last = set(existing), None

    def execute(self, sql, params=None):
        self.last = params[0] if params else None

    def fetchone(self):
        return (self.last in self.existing,)


def _builder():
    b = OntologyBuilder.__new__(OntologyBuilder)
    b.db_params = {"dbname": "ontology_db"}
    return b


TABLES = ["relations", "properties", "urls", "concepts"]


def test_tables_in_a_database_no_build_created_are_not_cleared():
    with pytest.raises(RuntimeError, match="Refusing to clear database 'ontology_db'"):
        _builder()._refuse_to_clear_a_database_not_built_here(_Cursor({"concepts", "relations"}), TABLES)


def test_a_database_a_build_created_may_be_cleared():
    _builder()._refuse_to_clear_a_database_not_built_here(_Cursor({"concepts", OntologyBuilder.BUILD_MARKER}), TABLES)


def test_a_new_empty_database_may_be_built_in():
    _builder()._refuse_to_clear_a_database_not_built_here(_Cursor(set()), TABLES)


def test_the_marker_survives_clearing():
    import yaml
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "config.yaml")) as f:
        cfg = yaml.safe_load(f)
    assert OntologyBuilder.BUILD_MARKER not in cfg["db_config"]["tables_to_delete"]
    assert cfg["database"]["dbname"] != "ontology_db"
