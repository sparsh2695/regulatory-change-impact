import pytest
from pydantic import ValidationError

from engine.pack.schema import Pack

VALID = {
    "id": "finance",
    "name": "Credit cards (Reg Z)",
    "amendments": [
        {
            "id": "regz-late-fee-adjustment-2019",
            "regulation": "regz",
            "source": "ecfr",
            "title": 12,
            "part": 1026,
            "sections": ["1026.52"],
            "compare_dates": {"old": "2018-08-27", "new": "2019-01-01"},
        }
    ],
}


def _with_amendment(overrides: dict) -> dict:
    pack = {**VALID, "amendments": [{**VALID["amendments"][0], **overrides}]}
    return pack


def test_valid_pack_parses():
    pack = Pack.model_validate(VALID)
    assert pack.id == "finance"
    assert pack.amendments[0].regulation == "regz"


@pytest.mark.parametrize(
    "bad_id",
    ["RegZ-late-fee", "regz_late_fee", "regz--late-fee", "-regz-late-fee", "regz-late-fee-"],
)
def test_bad_id_format_rejected(bad_id):
    with pytest.raises(ValidationError, match="lowercase"):
        Pack.model_validate(_with_amendment({"id": bad_id}))


def test_duplicate_ids_rejected():
    pack = {**VALID, "amendments": [VALID["amendments"][0], VALID["amendments"][0]]}
    with pytest.raises(ValidationError, match="duplicate"):
        Pack.model_validate(pack)


def test_compare_dates_old_must_precede_new():
    with pytest.raises(ValidationError, match="must be before"):
        Pack.model_validate(
            _with_amendment({"compare_dates": {"old": "2019-01-01", "new": "2018-08-27"}})
        )


def test_empty_sections_rejected():
    with pytest.raises(ValidationError):
        Pack.model_validate(_with_amendment({"sections": []}))


def test_unknown_source_rejected():
    with pytest.raises(ValidationError):
        Pack.model_validate(_with_amendment({"source": "web_scrape"}))
