from datetime import date

import pytest

from app.services.grouped_temporal import grouped_temporal_eligible


def test_rejects_detached_untrusted_verdict():
    with pytest.raises(ValueError):
        grouped_temporal_eligible(None, None, anchor_date=date(2026, 12, 7))
