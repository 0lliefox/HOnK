"""Curated antonyms for the 'curated HOnK' arm (Oliver, 15-16 Oct 2026). Applied KB-wide, decided without reference
to CURB or the held-out data.

HOnK v1.5.0's neqTo merges ConceptNet Antonym and DistinctFrom with the WordNet and Wiktionary antonym relations. The
curated arm keeps an undirected antonym link a~b iff one of:
  1. WordNet lists a and b as antonyms (lemma antonym pointers);
  2. corroboration: ConceptNet /r/Antonym AND Wiktionary `antonyms` both assert the pair (case-insensitive).
ConceptNet DistinctFrom ("distinct from", not "opposite of") is not an antonym source. LaSSI uses the links one hop only.

usage: build_curated_neq.py <conceptnet_neq_en.tsv> <Wiktionary.json> <out_adj.pkl> <out_stats.json>
  conceptnet_neq_en.tsv: rel<TAB>a<TAB>b rows (/r/Antonym or /r/DistinctFrom) extracted from conceptnet-assertions-5.7.0
  Wiktionary.json: HOnK's source dump (supporting_files/kb/Wiktionary.json), streamed one top-level entry at a time
"""
import collections, json, pickle, sys

cn_tsv, wk_json, out_adj, out_stats = sys.argv[1:5]
norm = lambda t: " ".join(str(t).replace("_", " ").split()).lower()

# 1. WordNet antonyms
from nltk.corpus import wordnet as wn
wn_pairs = set()
for s in wn.all_synsets():
    for lemma in s.lemmas():
        for ant in lemma.antonyms():
            a, b = norm(lemma.name()), norm(ant.name())
            if a and b and a != b:
                wn_pairs.add(frozenset((a, b)))

# 2a. ConceptNet Antonym (DistinctFrom excluded)
cn_pairs = set()
for line in open(cn_tsv, encoding="utf-8"):
    rel, a, b = line.rstrip("\n").split("\t")
    if rel.endswith("/Antonym"):
        a, b = norm(a), norm(b)
        if a and b and a != b:
            cn_pairs.add(frozenset((a, b)))

# 2b. Wiktionary antonyms, read as HOnK's wiktionary_loader reads them (top-level `antonyms` of each entry)
wk_pairs = set()
entries = 0
buf = None
with open(wk_json, encoding="utf-8") as f:
    for line in f:
        if line == "    {\n":
            buf = [line]
        elif buf is not None:
            buf.append(line)
            if line in ("    },\n", "    }\n"):
                text = "".join(buf).rstrip().rstrip(",")
                buf = None
                entries += 1
                try:
                    entry = json.loads(text)
                except json.JSONDecodeError:
                    continue
                word = norm(entry.get("word", ""))
                for item in entry.get("antonyms", []) or []:
                    other = norm(item.get("word", "")) if isinstance(item, dict) else ""
                    if word and other and word != other:
                        wk_pairs.add(frozenset((word, other)))

kept = {p: "wordnet" for p in wn_pairs}
for p in cn_pairs & wk_pairs:
    kept.setdefault(p, "cn_and_wk")
adj = collections.defaultdict(set)
for p in kept:
    a, b = tuple(p)
    adj[a].add(b); adj[b].add(a)
pickle.dump(dict(adj), open(out_adj, "wb"))

why = collections.Counter(kept.values())
stats = {"wiktionary_entries_read": entries, "wordnet_pairs": len(wn_pairs), "conceptnet_antonym_pairs": len(cn_pairs),
         "wiktionary_antonym_pairs": len(wk_pairs), "cn_and_wk_pairs": len(cn_pairs & wk_pairs),
         "kept_pairs": len(kept), "kept_by_rule": dict(why), "terms": len(adj),
         "examples_dropped_cn_only": sorted(" / ".join(sorted(p)) for p in list(cn_pairs - wk_pairs - wn_pairs)[:15])}
json.dump(stats, open(out_stats, "w"), indent=1)
print(json.dumps(stats, indent=1))
