"""Curated synonymy for the 'curated HOnK' arm (Oliver, 13 Oct 2026). Applied KB-wide, decided without reference to CURB.

An undirected eq link a~b is kept iff one of:
  1. a and b are lemmas of the same WordNet synset (synset_data.pkl, wn31);
  2. one is an inflected/alternative form of the other (ConceptNet FormOf, Wiktionary form_of/alt_of);
  3. corroboration: ConceptNet /r/Synonym AND Wiktionary `synonyms` both assert the pair (case-insensitive).
LaSSI then uses these links one hop only (no transitive closure).

usage: build_curated_eq.py <synset_data.pkl> <db_syn_edges.tsv> <lassi_adj_v2.pkl> <out_adj.pkl> <out_stats.json>
"""
import csv, json, pickle, sys, collections

syn_pkl, edges_tsv, base_adj, out_adj, out_stats = sys.argv[1:6]
csv.field_size_limit(10**9)
adj = collections.defaultdict(set)
why = collections.Counter()

def link(a, b, tag):
    a, b = a.strip(), b.strip()
    if not a or not b or a.lower() == b.lower():
        return
    if b not in adj[a]:
        why[tag] += 1
    adj[a].add(b); adj[b].add(a)

for sid, s in pickle.load(open(syn_pkl, "rb")).items():
    lemmas = sorted(s["lemmas"])
    for i, a in enumerate(lemmas):
        for b in lemmas[i + 1:]:
            link(a, b, "wordnet_synset")

cn, wk, wk_spell, cn_spell = set(), set(), {}, {}
with open(edges_tsv, newline="") as f:
    r = csv.reader(f, delimiter="\t"); next(r)
    for rel, src, a, _, _, b, _, _, _ in r:
        if rel in ("FormOf", "form_of", "alt_of"):
            link(a, b, "form_of")
        elif rel == "Synonym" and src == "ConceptNet":
            k = frozenset((a.lower(), b.lower())); cn.add(k); cn_spell.setdefault(k, (a, b))
        elif rel == "synonyms" and src == "Wiktionary":
            k = frozenset((a.lower(), b.lower())); wk.add(k); wk_spell.setdefault(k, (a, b))
for k in cn & wk:
    if len(k) == 2:
        link(*cn_spell[k], "cn_and_wk"); link(*wk_spell[k], "cn_and_wk")

base = pickle.load(open(base_adj, "rb"))
base["eq"] = {k: set(v) for k, v in adj.items()}
pickle.dump(base, open(out_adj, "wb"))

deg = sorted((len(v) for v in adj.values()), reverse=True)
top = sorted(adj, key=lambda k: -len(adj[k]))[:15]
stats = {"terms": len(adj), "undirected_links_added_by_rule": dict(why), "cn_pairs": len(cn), "wk_pairs": len(wk),
         "cn_and_wk_pairs": len(cn & wk), "max_degree": deg[0], "p99_degree": deg[len(deg) // 100],
         "median_degree": deg[len(deg) // 2], "highest_degree_terms": {k: len(adj[k]) for k in top}}
json.dump(stats, open(out_stats, "w"), indent=1)
print(json.dumps(stats, indent=1))
