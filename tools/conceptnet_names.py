"""Names for ConceptNet's English concepts, written once from ConceptNet's own build (HOnK v2.0.0).

ConceptNet writes a concept's URI in lower case (/c/en/paris), so the URI term is not a name: Paris, New York and Hoover
Dam would share no hub with Wiktionary and GeoNames. The names its readers recorded (each edge's surfaceStart and
surfaceEnd) are in the build's edge list, collated/sorted/edges.csv; its last step, which combines the edges into
assertions/assertions.csv, keeps an assertion's surface text only where a source wrote a sentence (259k English terms
keep one, of the 1.06M the edge list names). So the names are taken from the edge list, for the concepts of the
assertions, by these rules:

1. the commonest spelling that a dictionary ConceptNet reads gives the concept (Wiktionary in its English, French and
   German editions, and WordNet), equal to the URI term apart from case; dictionaries record a word in its own case;
2. else the commonest spelling another source gives it that shows case after its first letter ("Hoover Dam"): DBpedia
   writes every Wikipedia title with a capital first letter (99.8% of its 1.19M English surfaces), the crowd-sourced
   sentences capitalise their first word and Verbosity writes everything in lower case, so their first letter is
   position, not spelling ("Tonsillitis", "Sedge warbler");
3. else ConceptNet's own label for it, the URI term with spaces for underscores.

A concept without a spelling of its own takes the nearest more general concept's (its URI prefix: /c/en/paris/n/wp/x,
then /c/en/paris/n, then /c/en/paris), so the walk goes up rules 1 and 2 at each level before rule 3. Equal counts: the
URI term's spelling if it is one of them, else the first in code-point order, so the result does not depend on the
order of the rows.

Usage: conceptnet_names.py <collated/sorted/edges.csv> <assertions/assertions.csv> <names.tsv> [language]
The output lists only the concepts whose name is not the URI term, `<concept URI>\\t<name>`, sorted by URI.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict

DICTIONARIES = ("/d/wiktionary/", "/d/wordnet/")
_LINKED = re.compile(r"\[\[(.*?)\]\]")


def uri_term(uri: str) -> str:
    """The term of a concept URI as ConceptNet labels it: /c/en/new_york/n -> 'new york'."""
    parts = uri.split("/")
    return parts[3].replace("_", " ") if len(parts) > 3 else ""


def spells(surface: str, uri: str) -> bool:
    """True when *surface* is the URI's term apart from case ('New York' for /c/en/new_york/n; not 'a dog' for
    /c/en/dog, which ConceptNet made by dropping the article)."""
    return bool(surface) and surface.lower() == uri_term(uri).lower()


def surfaces(info: dict) -> tuple:
    """(start surface, end surface) of an edge: its surfaceStart and surfaceEnd, or, where a source wrote only a
    sentence, the two linked terms of its surfaceText, as ConceptNet's make_edge reads them."""
    start, end = info.get("surfaceStart"), info.get("surfaceEnd")
    if start is None and end is None and info.get("surfaceText"):
        linked = _LINKED.findall(info["surfaceText"])
        if len(linked) == 2:
            start, end = linked
    return start, end


def evidence(rows, language: str = "en") -> tuple[dict, dict]:
    """(dictionary spellings, other spellings), each {concept URI: Counter of spellings}, from edge-list rows
    (uri, rel, start, end, info JSON); other spellings only if they show case after their first letter."""
    prefix = f"/c/{language}/"
    dictionary, other = defaultdict(Counter), defaultdict(Counter)
    for _, _, start, end, info in rows:
        if not (start.startswith(prefix) or end.startswith(prefix)) or "surface" not in info:
            continue
        d = json.loads(info)
        from_dictionary = d.get("dataset", "").startswith(DICTIONARIES)
        for uri, surface in zip((start, end), surfaces(d)):
            if not uri.startswith(prefix) or not spells(surface, uri):
                continue
            if from_dictionary:
                dictionary[uri][surface] += 1
            elif surface[1:] != surface[1:].lower():
                other[uri][surface] += 1
    return dictionary, other


def commonest(spellings: Counter, uri: str) -> str:
    """The commonest spelling; on equal counts the URI term's spelling if it is one of them, else the first in
    code-point order."""
    top = max(spellings.values())
    tied = sorted(s for s, n in spellings.items() if n == top)
    plain = uri_term(uri)
    return plain if plain in tied else tied[0]


def name(uri: str, dictionary: dict, other: dict) -> str:
    """A concept's name: its own spelling or its nearest more general concept's, dictionary first (module doc)."""
    parts = uri.split("/")
    for depth in range(len(parts), 3, -1):
        level = "/".join(parts[:depth])
        for spellings in (dictionary, other):
            if level in spellings:
                return commonest(spellings[level], level)
    return uri_term(uri)


def concepts(rows, language: str = "en") -> set:
    """The concepts of the given language named in assertion rows (uri, rel, start, end, ...)."""
    prefix = f"/c/{language}/"
    return {uri for row in rows for uri in (row[2], row[3]) if uri.startswith(prefix)}


def _rows(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            yield line.rstrip("\n").split("\t")


def main(edges_path, assertions_path, out_path, language="en"):
    dictionary, other = evidence(_rows(edges_path), language)
    named = 0
    with open(out_path, "w", encoding="utf-8") as out:
        for uri in sorted(concepts(_rows(assertions_path), language)):
            n = name(uri, dictionary, other)
            if n != uri_term(uri):
                out.write(f"{uri}\t{n}\n")
                named += 1
    print(f"{named} concepts named other than their URI term")


if __name__ == "__main__":
    main(*sys.argv[1:])
