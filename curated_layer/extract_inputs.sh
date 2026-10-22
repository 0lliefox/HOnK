#!/bin/bash
# Inputs to the HOnK v1.6.0 curated layer (recorded 22 Oct 2026; the extractions were run on 13 and 15 Oct 2026).
# usage: extract_inputs.sh <out_dir>
set -e
OUT=${1:?out_dir}
mkdir -p "$OUT"
# 1. Synonym and form edges from HOnK's own DB-mode source relations (read-only; ontology_db is never modified).
PGOPTIONS='-c default_transaction_read_only=on -c statement_timeout=1200000' psql -d ontology_db -c "\copy (select r.relation_type, r.source, a.term, a.part_of_speech, a.sense, b.term, b.part_of_speech, b.sense, r.weight from relations r join concepts a on a.id=r.start_concept_id join concepts b on b.id=r.end_concept_id where r.relation_type in ('eq','Synonym','synonyms','FormOf','form_of','alt_of')) to '$OUT/db_syn_edges.tsv' with (format csv, delimiter E'\t', header true)"
# 2. ConceptNet Antonym and DistinctFrom edges between English concepts, from the public ConceptNet 5.7.0 assertions
#    (conceptnet-assertions-5.7.0.csv.gz). Note: HOnK v1.5.0's own ConceptNet build is the 2025-09-20 CSV; the antonym
#    corroboration used the public 5.7.0 dump.
gzcat "${CONCEPTNET_ASSERTIONS:-conceptnet-assertions-5.7.0.csv.gz}" | LC_ALL=C awk -F'\t' '($2=="/r/Antonym"||$2=="/r/DistinctFrom") && $3 ~ /^\/c\/en\// && $4 ~ /^\/c\/en\// {split($3,a,"/"); split($4,b,"/"); print $2"\t"a[4]"\t"b[4]}' > "$OUT/conceptnet_neq_en.tsv"
# 3. Also used, as they are: .cache/synset_data.pkl (HOnK's WordNet 3.1 synset cache) and
#    supporting_files/kb/Wiktionary.json (HOnK's Wiktionary source, 2026-03-03), and NLTK's WordNet for antonym pointers.
