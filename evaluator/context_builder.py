import logging
import re
from typing import List, Set, Tuple

logger = logging.getLogger(__name__)


def format_context(
        triples: Set[Tuple[str, str, str]],
        keywords: List[str],
        bridging_triples: List[Tuple[str, str, str]],
        max_context_triples: int = 75,
        max_bridge_triples: int = 20,
) -> str:
    if not triples and not bridging_triples:
        return ""

    kw_regexes = {}
    for k in keywords:
        pattern = rf'(?:^|[^a-zA-Z0-9]){re.escape(k)}(?:[^a-zA-Z0-9]|$)'
        kw_regexes[k] = re.compile(pattern, re.IGNORECASE)

    # Generic hub nodes that bloat context without adding specific semantic value
    generic_hubs = {'entity', 'thing', 'concept', 'node', 'item'}

    def _relevance(triple: Tuple[str, str, str]) -> float:
        s, p, o = triple
        score = 0.0

        for k in keywords:
            k_norm = k.replace(' ', '_')
            kw_len = max(len(k), len(k_norm))
            regex = kw_regexes[k]

            for label in (s, o):
                # Exact matches score highest
                if label.lower() == k.lower() or label.lower() == k_norm.lower():
                    score += 3.0
                    # Strict boundary regex match
                elif regex.search(label):
                    score += kw_len / max(len(label), 1)

                    # Penalise multi-word or hyphenated nodes if the keyword is a single word
                    if " " not in k and (" " in label or "-" in label):
                        score -= 0.5

        # Predicates arrive with a weight suffix (eq1, isA2) in HOnK and with ConceptNet's casing (Synonym, IsA)
        # in the baseline, so both graphs are compared on the same base name.
        relation = re.sub(r'\d+$', '', p).lower()

        # Give priority to strong semantic relationships
        if relation in ['eq', 'synonym', 'equivalentto', 'sameas']:
            score += 1.5
        elif relation in ['isa', 'partof', 'instanceof']:
            score += 1.0
        elif relation in ['relatedto', 'hascontext']:
            score += 0.2

        # Heavily penalise morphological/etymological derivations
        if relation in ['derivedfrom', 'etymologicallyrelatedto', 'formof']:
            score -= 1.0

        # Slightly penalise highly generic hub nodes to filter out noise
        if s.lower() in generic_hubs or o.lower() in generic_hubs:
            score -= 0.5

        return score

    lines = []

    # Bridging triples sorted by relevance so semantic bridges appear before
    # geographic coincidences regardless of pyoxigraph storage order.
    # Ties fall back to the triple itself: `triples` is a set, so its iteration order changes with the hash seed.
    def _rank(triple: Tuple[str, str, str]) -> Tuple[float, Tuple[str, str, str]]:
        return -_relevance(triple), triple

    bridges_sorted = sorted(bridging_triples, key=_rank)
    bridges_shown = bridges_sorted[:max_bridge_triples]
    if bridges_shown:
        lines.append("--- Direct Keyword Connections ---")
        for s, p, o in bridges_shown:
            lines.append(f"({s} -> {p} -> {o})")

    # Remaining budget filled with relevance-positive general triples.
    general_cap = max(0, max_context_triples - len(bridges_shown))
    bridge_set = set(bridging_triples)
    general = sorted(
        (t for t in triples if t not in bridge_set and _relevance(t) > 0),
        key=_rank,
    )
    if general and general_cap > 0:
        lines.append("--- General Semantic Context ---")
        for s, p, o in general[:general_cap]:
            lines.append(f"({s} -> {p} -> {o})")

    return "\n".join(lines)