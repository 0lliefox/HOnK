# HOnK v1.6.0: curated layer

HOnK v1.6.0 is the HOnK v1.5.0 graph, unchanged, plus one curated layer,
`HOnK-v1-6-0-curated-layer.nt`. Nothing in v1.5.0 is rebuilt, removed or edited. Use the layer alongside
`HOnK-v1-5-0.nt`.

## What the layer adds

| Relation | Kept when | Pairs (terms) |
|---|---|---|
| `honk:curatedSynonym` (symmetric) | the two terms share a WordNet synset; one is an inflected or alternative form of the other (ConceptNet FormOf, Wiktionary form_of/alt_of); or both ConceptNet Synonym and Wiktionary synonyms assert the pair | 549,842 (690,793) |
| `honk:antonym` (symmetric, `rdfs:subPropertyOf honk:neqTo`) | WordNet lists the pair as antonyms, or both ConceptNet Antonym and Wiktionary antonyms assert it. ConceptNet DistinctFrom is not an antonym source (v1.5.0's neqTo, "distinct from", is unchanged). | 9,204 (14,531) |

- **Corroboration.** Both rules keep a pair only when it is asserted by WordNet or corroborated by two independent
  sources.
- **One hop.** Use `curatedSynonym` one hop only: its closure is not meaningful.
- **Terms.** Terms are HOnK's sense-less term IRIs (`graph/graph_funcs_oxi.py`, `get_safe_uri`). Each unordered pair
  is written once.
- **Not in v1.6.0.** The Parmenides additions and the v1.5.1 bug fixes (Wiktionary POS fan-out, eq provenance) are
  left for a later version, so that v1.6.0 changes nothing that v1.5.0 users already rely on.

## Rebuilding

1. `extract_inputs.sh <dir>` produces two files:
   - `db_syn_edges.tsv`: a read-only export of HOnK's DB-mode source relations eq, Synonym, synonyms, FormOf, form_of
     and alt_of;
   - `conceptnet_neq_en.tsv`: ConceptNet Antonym and DistinctFrom edges between English concepts, from the public
     ConceptNet 5.7.0 assertions. HOnK v1.5.0's own ConceptNet input is the 2025-09-20 build.
2. Run `build_curated_synonymy.py .cache/synset_data.pkl db_syn_edges.tsv <any adjacency blob> <out_blob.pkl> <stats.json>`.
   The `eq` entry of the output blob is the synonymy table.
3. Run `build_curated_antonymy.py conceptnet_neq_en.tsv supporting_files/kb/Wiktionary.json <out.pkl> <stats.json>`.
   WordNet antonym pointers come from NLTK's WordNet.
4. Run `export_layer.py <synonymy.pkl> <antonymy.pkl> HOnK-v1-6-0-curated-layer.nt`.
5. Run `layer_to_tables.py <layer.nt> <out_syn.pkl> <out_ant.pkl> [<check_syn.pkl> <check_ant.pkl>]`. This reads the
   layer back into the one-hop tables LaSSI loads, and checks them against reference tables.

## Verification (22 Oct 2026)

- **Synonymy.** Rebuilding from the recorded inputs gives tables **identical** to those LaSSI v4.4's curated arm has
  used since 13 Oct.
- **Antonymy.** Identical to those used since 16 Oct. The build statistics match too, apart from the antonymy script's
  printed sample of dropped pairs, which is drawn from an unordered set.
- **Round trip.** The layer read back with `layer_to_tables.py` is identical to both tables.
- **Hashes.** `SHA256SUMS` lists the layer, its gzip, the inputs, the scripts and the LaSSI tables (`lassi_tables/`).

The layer's build scripts were first written for LaSSI's curated-knowledge arm. They were decided from the knowledge
bases' structure, not from any benchmark.
