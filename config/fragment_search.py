from dataclasses import dataclass
import json
from pathlib import Path
from unicodedata import normalize

from django.conf import settings


def format_time(milliseconds):
    minutes, remaining = divmod(milliseconds, 60_000)
    seconds, millis = divmod(remaining, 1_000)
    return f'{minutes:02d}:{seconds:02d}.{millis // 10:02d}'


@dataclass(frozen=True)
class Fragment:
    id: str
    start_ms: int
    end_ms: int
    text: str
    terms: tuple[str, ...]
    fallback_terms: tuple[str, ...]

    @property
    def time_label(self):
        return format_time(self.start_ms)


@dataclass(frozen=True)
class Recording:
    id: str
    title: str
    theme: str
    description: str
    filename: str
    duration_ms: int
    fragments: tuple[Fragment, ...]

    @property
    def duration_seconds(self):
        return (self.duration_ms + 500) // 1000

    @property
    def audio_path(self):
        return Path(settings.BASE_DIR) / 'samples' / self.filename


@dataclass(frozen=True)
class Hit:
    recording: Recording
    fragment: Fragment


def load_catalog():
    path = Path(settings.BASE_DIR) / 'samples' / 'catalog.json'
    recordings = []
    for row in json.loads(path.read_text(encoding='utf-8')):
        fragments = tuple(Fragment(
            id=part['id'], start_ms=part['start_ms'], end_ms=part['end_ms'],
            text=part['text'], terms=tuple(part['terms']),
            fallback_terms=tuple(part.get('fallback_terms', ())),
        ) for part in row['fragments'])
        recordings.append(Recording(
            id=row['id'], title=row['title'], theme=row['theme'],
            description=row['description'], filename=row['filename'],
            duration_ms=row['duration_ms'], fragments=fragments,
        ))
    return tuple(recordings)


RECORDINGS = load_catalog()
RECORDINGS_BY_ID = {recording.id: recording for recording in RECORDINGS}
DEFAULT_RECORDING = RECORDINGS[0]


def score_terms(query, terms):
    matched = [term for term in terms if term in query]
    return sum(len(term) for term in matched
               if not any(term != other and term in other for other in matched))


def find_fragments(question, recording_id=''):
    query = ''.join(char for char in normalize('NFKC', question).casefold() if char.isalnum())
    recordings = (RECORDINGS_BY_ID[recording_id],) if recording_id else RECORDINGS
    strong, broad = [], []
    for recording in recordings:
        for fragment in recording.fragments:
            hit = Hit(recording, fragment)
            score = score_terms(query, fragment.terms)
            if score:
                strong.append((score, hit))
            elif any(term in query for term in fragment.fallback_terms):
                broad.append(hit)
    return [hit for _, hit in sorted(strong, key=lambda pair: -pair[0])] if strong else broad
