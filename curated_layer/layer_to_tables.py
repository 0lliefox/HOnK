"""Read the HOnK v1.6.0 curated layer back into the one-hop adjacency tables LaSSI loads (22 Oct 2026).

usage: layer_to_tables.py <layer.nt> <out_synonymy.pkl> <out_antonymy.pkl> [<check_synonymy.pkl> <check_antonymy.pkl>]
With the two check files, exits non-zero unless the tables read from the layer are identical to them."""
import pickle, re, sys
from collections import defaultdict
from urllib.parse import unquote

BASE = "https://ofox.co.uk/honk#"
TRIPLE = re.compile(r"^<" + re.escape(BASE) + r"([^>]*)> <" + re.escape(BASE) + r"(curatedSynonym|antonym)> <" + re.escape(BASE) + r"([^>]*)> \.$")

layer, out_syn, out_ant = sys.argv[1:4]
tables = {"curatedSynonym": defaultdict(set), "antonym": defaultdict(set)}
for line in open(layer, encoding="utf-8"):
    m = TRIPLE.match(line.rstrip("\n"))
    if m:
        a, prop, b = unquote(m.group(1)), m.group(2), unquote(m.group(3))
        tables[prop][a].add(b); tables[prop][b].add(a)
syn, ant = dict(tables["curatedSynonym"]), dict(tables["antonym"])
pickle.dump(syn, open(out_syn, "wb"), protocol=4)
pickle.dump(ant, open(out_ant, "wb"), protocol=4)
print(f"synonymy: {len(syn)} terms; antonymy: {len(ant)} terms")
if len(sys.argv) > 5:
    ok = True
    for name, got, ref in (("synonymy", syn, pickle.load(open(sys.argv[4], "rb"))), ("antonymy", ant, pickle.load(open(sys.argv[5], "rb")))):
        same = got.keys() == ref.keys() and all(set(got[k]) == set(ref[k]) for k in ref)
        print(f"{name}: {'IDENTICAL' if same else 'DIFFERENT'} to {sys.argv[4 if name == 'synonymy' else 5]}")
        ok &= same
    sys.exit(0 if ok else 1)
