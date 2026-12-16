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


def raw_span_matches(raw: str, source_ids: tuple[str, ...], segments: tuple) -> bool:
    """Check only cited, contiguous transcript text using approved normalization."""
    normalized = _normalize(raw)
    if not normalized:
        return False
    cited = set(source_ids)
    run = []
    previous = None
    for current in segments:
        selected = current.id in cited
        if run and (not selected or previous.speaker_id is None
                    or current.speaker_id != previous.speaker_id or previous.end > current.start):
            if _contains(_normalize(" ".join(run)), normalized):
                return True
            run.clear()
        if selected:
            run.append(current.text)
        previous = current
    return bool(run) and _contains(_normalize(" ".join(run)), normalized)
