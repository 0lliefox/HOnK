"""Write the HOnK v1.6.0 curated layer as N-Triples (22 Oct 2026).

HOnK v1.6.0 = the HOnK v1.5.0 graph (unchanged) + this layer:
  honk:curatedSynonym  symmetric; a pair is kept iff it shares a WordNet synset, is an inflected or alternative form
                       (ConceptNet FormOf, Wiktionary form_of/alt_of), or both ConceptNet Synonym and Wiktionary
                       synonyms assert it (build_curated_synonymy.py). Meant to be used one hop, never as a closure.
  honk:antonym         symmetric, rdfs:subPropertyOf honk:neqTo; a pair is kept iff WordNet lists it as antonyms, or
                       both ConceptNet Antonym and Wiktionary antonyms assert it; ConceptNet DistinctFrom is not an
                       antonym source (build_curated_antonymy.py).
Terms are HOnK's sense-less term IRIs (graph/graph_funcs_oxi.py get_safe_uri). Each unordered pair is written once.

usage: export_layer.py <synonymy_adj.pkl> <antonymy_adj.pkl> <out.nt>"""
import pickle, re, sys
from urllib.parse import quote

BASE = "https://ofox.co.uk/honk#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"


def iri(term):
    local = quote(term) if re.search(r"[^a-zA-Z0-9_-]", term) else term  # as HOnK's get_safe_uri
    return f"<{BASE}{local}>"


def pairs(adj):
    out = set()
    for a, bs in adj.items():
        for b in bs:
            if a != b:
                out.add((a, b) if a < b else (b, a))
    return sorted(out)


syn_pkl, ant_pkl, out_nt = sys.argv[1:4]
syn = pickle.load(open(syn_pkl, "rb"))
ant = pickle.load(open(ant_pkl, "rb"))
syn_pairs, ant_pairs = pairs(syn), pairs(ant)
with open(out_nt, "w", encoding="utf-8") as f:
    for prop, comment in (("curatedSynonym", "HOnK v1.6.0 curated synonymy: shared WordNet synset, inflected or alternative form, or asserted by both ConceptNet Synonym and Wiktionary synonyms. Use one hop."),
                          ("antonym", "HOnK v1.6.0 corroborated antonymy: WordNet antonyms, or asserted by both ConceptNet Antonym and Wiktionary antonyms.")):
        p = f"<{BASE}{prop}>"
        f.write(f"{p} <{RDF}type> <{OWL}ObjectProperty> .\n")
        f.write(f"{p} <{RDF}type> <{OWL}SymmetricProperty> .\n")
        f.write(f'{p} <{RDFS}comment> "{comment}" .\n')
    f.write(f"<{BASE}antonym> <{RDFS}subPropertyOf> <{BASE}neqTo> .\n")
    for prop, ps in (("curatedSynonym", syn_pairs), ("antonym", ant_pairs)):
        p = f"<{BASE}{prop}>"
        for a, b in ps:
            f.write(f"{iri(a)} {p} {iri(b)} .\n")
print(f"curatedSynonym pairs: {len(syn_pairs)} over {len(syn)} terms; antonym pairs: {len(ant_pairs)} over {len(ant)} terms")
