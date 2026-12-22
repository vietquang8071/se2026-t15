from types import SimpleNamespace

from app.services.raw_span_validation import TranscriptIndex


def test_cited_spans_preserve_boundaries_contiguity_and_speaker():
    def segment(id_, text, speaker, start, end):
        return SimpleNamespace(id=id_, text=text, speaker_id=speaker, start=start, end=end)

    index = TranscriptIndex([
        segment("a", "hạn   thứ", "one", 0, 1),
        segment("b", "Sa\u0301u này", "one", 1, 2),
        segment("c", "tuần sau", "one", 1.5, 3),
        segment("d", "vào tháng", "two", 3, 4),
        segment("e", "mười hai", None, 4, 5),
    ])
    assert index.matches("thứ Sáu này", ("b", "a"))
    assert not index.matches("thứ tuần sau", ("a", "c"))
    assert not index.matches("này tuần", ("b", "c"))
    assert not index.matches("sau vào", ("c", "d"))
    assert not index.matches("tháng mười", ("d", "e"))
    assert not index.matches("áu", ("b",))
    assert index.matches("mười hai", ("missing", "e"))
