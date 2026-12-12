from types import SimpleNamespace

import pytest

from app.services.raw_span_validation import raw_span_matches


def segment(id, text, start=0, end=1, speaker='s'):
    return SimpleNamespace(id=id, text=text, start=start, end=end, speaker_id=speaker)


@pytest.mark.parametrize('text,raw,expected', [
    ('Thứ Sáu', 'Thứ Sáu', True), ('Thứ Sáu', 'thứ Sáu', False),
    ('thứ  Sáu', 'thứ Sáu', True), ('Thứ 6', 'Thứ Sáu', False),
    ('thứ Sáu', 'Friday', False), ('150', '15', False),
    ('e\u0301', 'é', True), ('thứ Sáu', 'thu Sáu', False),
])
def test_single_segment(text, raw, expected):
    assert raw_span_matches(raw, ('a',), (segment('a', text),)) is expected


def test_span_requires_consecutive_cited_same_speaker_nonoverlapping_segments():
    segments = (segment('a', 'trước', 0, 1), segment('b', 'thứ Sáu', 1, 2))
    assert raw_span_matches('trước thứ Sáu', ('a', 'b'), segments)
    assert not raw_span_matches('trước thứ Sáu', ('a',), segments)
    assert not raw_span_matches('trước thứ Sáu', ('a', 'b'), (segments[0], segment('x', 'x', 1, 2), segment('b', 'thứ Sáu', 2, 3)))
    assert not raw_span_matches('trước thứ Sáu', ('a', 'b'), (segments[0], segment('b', 'thứ Sáu', 1, 2, 'other')))
    assert not raw_span_matches('trước thứ Sáu', ('a', 'b'), (segment('a', 'trước', 0, 1, None), segment('b', 'thứ Sáu', 1, 2, None)))
    assert not raw_span_matches('trước thứ Sáu', ('a', 'b'), (segments[0], segment('b', 'thứ Sáu', .5, 2)))


def test_only_claim_sources_are_searched():
    segments = (segment('a', 'no deadline', 0, 1), segment('b', 'Thứ Sáu', 1, 2))
    assert not raw_span_matches('Thứ Sáu', ('a',), segments)
    assert raw_span_matches('Thứ Sáu', ('b',), segments)


def test_single_segment_may_have_null_speaker():
    assert raw_span_matches('thứ Sáu', ('a',), (segment('a', 'thứ Sáu', speaker=None),))


def test_lexical_match_does_not_prove_qualifier_is_preserved():
    assert raw_span_matches('thứ Sáu', ('a',), (segment('a', 'trước thứ Sáu'),))
