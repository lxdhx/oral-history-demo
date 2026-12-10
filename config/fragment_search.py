from dataclasses import dataclass
import logging
from unicodedata import normalize

from .recording_tools import ToolError, search_parts

logger = logging.getLogger(__name__)


def format_time(milliseconds):
    minutes, remaining = divmod(milliseconds, 60_000)
    seconds, millis = divmod(remaining, 1_000)
    return f'{minutes:02d}:{seconds:02d}.{millis // 10:02d}'


@dataclass(frozen=True)
class Hit:
    recording: object
    fragment: object


def normalize_query(text):
    return ''.join(char for char in normalize('NFKC', text).casefold() if char.isalnum())


def score_terms(query, terms):
    matched = [term for term in terms if term in query]
    return sum(len(term) for term in matched
               if not any(term != other and term in other for other in matched))


def find_fragments(question, recordings):
    query = normalize_query(question)
    if not query:
        return []
    strong, broad, indexed = [], [], []
    for recording in recordings:
        for fragment in recording.segments.all():
            hit = Hit(recording, fragment)
            score = score_terms(query, fragment.terms)
            if score:
                strong.append((score, hit))
            elif any(term in query for term in fragment.fallback_terms):
                broad.append(hit)
            elif fragment.vector:
                indexed.append(hit)
    semantic = []
    if indexed:
        parts = [{'text': hit.fragment.text} for hit in indexed]
        try:
            semantic = [indexed[index] for index in search_parts(
                question, parts, [hit.fragment.vector for hit in indexed])]
        except (ToolError, ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.warning('Street archive semantic search unavailable: %s', exc)
            semantic = [hit for hit in indexed if len(query) >= 2 and query in normalize_query(hit.fragment.text)][:5]
    literal = [hit for _, hit in sorted(strong, key=lambda pair: -pair[0])] if strong else broad
    return literal + semantic
