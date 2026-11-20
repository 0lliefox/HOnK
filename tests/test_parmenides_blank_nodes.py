"""Parmenides' logical layer is written the same way every time.

The logical rewriting rules' nested values (a premise's SourceSingletonHasBeenMatchedBy) hung off a fresh BlankNode(),
whose name is random, so every build wrote them under different names. Each is now named from its parent and key.
"""
import os
import sys

from pyoxigraph import Store

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.parmenides_loader import ParmenidesLoader  # noqa: E402

CONFIG = {'local_files': {'parmenides': os.path.join(HERE, os.pardir, 'supporting_files', 'parmenides')},
          'graph': {'type': 'oxigraph'}, 'turtle_export': {'base_uri': 'https://ofox.co.uk/honk#'}}


def _written():
    g = Store()
    ParmenidesLoader.add_logical_functions(CONFIG, g)
    return sorted(str(q) for q in g)


def test_the_logical_layer_is_written_alike_twice():
    first = _written()
    assert any('_:' in t for t in first)            # the rules do have nested values
    assert first == _written()
