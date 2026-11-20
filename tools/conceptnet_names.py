"""Names for ConceptNet's English concepts, written once from ConceptNet's own build (HOnK v2.0.0).

ConceptNet writes a concept's URI in lower case (/c/en/paris), so the URI term is not a name: Paris, New York and Hoover
Dam would share no hub with Wiktionary and GeoNames. The names its readers recorded (each edge's surfaceStart and
surfaceEnd) are in the build's edge list, collated/sorted/edges.csv; its last step, which combines the edges into
assertions/assertions.csv, keeps an assertion's surface text only where a source wrote a sentence (259k English terms
keep one, of the 1.06M the edge list names). So the names are taken from the edge list, for the concepts of the
assertions, by these rules:

1. the commonest spelling that a dictionary ConceptNet reads gives the concept (Wiktionary in its English, French and
   German editions, and WordNet), equal to the URI term apart from case; dictionaries record a word in its own case;
   failing one at any level, a spelling equal to it apart from case and the punctuation the URI drops inside the term
   (well-timed: /c/en/well_timed; see spells);
2. else the commonest spelling another source gives it that shows case after its first letter ("Hoover Dam"): DBpedia
   writes every Wikipedia title with a capital first letter (99.8% of its 1.19M English surfaces), the crowd-sourced
   sentences capitalise their first word and Verbosity writes everything in lower case, so their first letter is
   position, not spelling ("Tonsillitis", "Sedge warbler");
3. else ConceptNet's own label for it, the URI term with spaces for underscores.

A concept without a spelling of its own takes the nearest more general concept's (its URI prefix: /c/en/paris/n/wp/x,
then /c/en/paris/n, then /c/en/paris), so the walk goes up rules 1 and 2 at each level before rule 3: first for
spellings of the term itself, then for those that differ from it in punctuation too. Equal counts: the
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


def words(text: str) -> list:
    """A text's words as ConceptNet's URIs keep them: lower case, without the punctuation between and inside them."""
    return re.sub(r"[\W_]+", " ", text).lower().split()


def spells(surface: str, uri: str) -> bool:
    """True when *surface* is the URI's term apart from case ('New York' for /c/en/new_york/n; not 'a dog' for
    /c/en/dog, which ConceptNet made by dropping the article), or apart from case and the punctuation ConceptNet's URI
    drops inside the term ('well-timed' for /c/en/well_timed, 'St. Kitts and Nevis' for /c/en/st_kitts_and_nevis).
    Punctuation at either end can make another word, and the URI joins them (18+ and 18 are /c/en/18, the suffix -ess
    and the letter ess /c/en/ess, .357 /c/en/357), so such a spelling must begin and end with a letter or digit, and
    each of its words have one ('@ party' is no spelling of /c/en/party). Until 21 Nov 2026 punctuation had to match
    too: 50,602 concepts were named by their URI term without the punctuation their dictionary spelling has
    ('well timed'); 39,650 of the names are now Wiktionary entries, against 2,924 before (Oliver, 20 Nov 2026)."""
    if not surface:
        return False
    term = uri_term(uri)
    if surface.lower() == term.lower():
        return True
    return (bool(re.match(r"\w", surface)) and bool(re.search(r"\w$", surface))
            and all(re.search(r"\w", w) for w in surface.split()) and words(surface) == words(term))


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


def exact(spellings: Counter, uri: str) -> Counter:
    """The spellings that are the URI term apart from case."""
    term = uri_term(uri).lower()
    return Counter({s: n for s, n in spellings.items() if s.lower() == term})


def name(uri: str, dictionary: dict, other: dict) -> str:
    """A concept's name: its own spelling or its nearest more general concept's, dictionary first (module doc). A
    spelling of the URI term itself, at any level, comes before one that differs from it in punctuation too: a URI
    joins words that differ only in punctuation (the letter A, A+ and the suffix -a are all /c/en/a), so /c/en/a/n is
    named A, its more general concept's spelling, not A+, its own."""
    parts = uri.split("/")
    levels = ["/".join(parts[:depth]) for depth in range(len(parts), 3, -1)]
    for strict in (True, False):
        for level in levels:
            for spellings in (dictionary, other):
                found = spellings.get(level)
                if found and strict:
                    found = exact(found, level)
                if found:
                    return commonest(found, level)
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
