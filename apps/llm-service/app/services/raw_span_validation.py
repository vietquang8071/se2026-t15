"""Lexical raw evidence matching in cited, contiguous transcript text."""
import unicodedata


def _normalize(value):
    return ' '.join(unicodedata.normalize('NFC', value).split())


def _token(character):
    return character == '_' or unicodedata.category(character)[0] in ('L', 'N', 'M')


def _contains(text, raw):
    start = 0
    while (index := text.find(raw, start)) != -1:
        end = index + len(raw)
        if ((not _token(raw[0]) or index == 0 or not _token(text[index - 1]))
                and (not _token(raw[-1]) or end == len(text) or not _token(text[end]))):
            return True
        start = index + 1
    return False


class TranscriptIndex:
    """Find cited segments in transcript order and reuse lexical normalization."""

    def __init__(self, segments):
        self.segments = segments
        self.positions = {segment.id: index for index, segment in enumerate(segments)}
        self._text = {}

    def matches(self, raw, source_ids):
        normalized = _normalize(raw)
        if not normalized:
            return False
        run = []
        previous = None
        for index in sorted({self.positions[id_] for id_ in source_ids if id_ in self.positions}):
            current = self.segments[index]
            if previous is not None:
                prior = self.segments[previous]
                if (index != previous + 1 or prior.speaker_id is None
                        or current.speaker_id != prior.speaker_id or prior.end > current.start):
                    if _contains(" ".join(run), normalized):
                        return True
                    run.clear()
            if index not in self._text:
                self._text[index] = _normalize(current.text)
            run.append(self._text[index])
            previous = index
        return bool(run) and _contains(" ".join(run), normalized)


def raw_span_matches(raw: str, source_ids: tuple[str, ...], segments: tuple) -> bool:
    return TranscriptIndex(segments).matches(raw, source_ids)
