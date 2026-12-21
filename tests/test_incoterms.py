import pytest

from opentradekit import get_incoterm, list_incoterms


def test_all_eleven_incoterms_2020_are_available():
    rules = list_incoterms()
    assert len(rules) == 11
    assert {rule.code for rule in rules} == {
        "EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP",
        "FAS", "FOB", "CFR", "CIF",
    }


def test_sea_rules_are_filtered_separately():
    assert {rule.code for rule in list_incoterms(transport="sea")} == {
        "FAS", "FOB", "CFR", "CIF"
    }
    assert len(list_incoterms(transport="any")) == 7


@pytest.mark.parametrize("code", ["cip", "CIP", " Cip "])
def test_lookup_is_case_and_whitespace_insensitive(code):
    rule = get_incoterm(code)
    assert rule.code == "CIP"
    assert rule.seller_must_arrange_insurance is True
    assert rule.risk_transfer.startswith("When goods are handed")


def test_ddp_import_clearance_and_dpu_unloading_are_explicit():
    assert get_incoterm("DDP").import_clearance == "Seller"
    assert get_incoterm("DPU").unloading_at_destination == "Seller"
    assert get_incoterm("DAP").unloading_at_destination == "Buyer"


def test_cfr_freight_payment_does_not_mean_risk_transfers_at_destination():
    rule = get_incoterm("CFR")
    assert rule.main_carriage_payer == "Seller"
    assert "on board the vessel" in rule.risk_transfer
    assert "not on arrival" in rule.risk_transfer


@pytest.mark.parametrize("code", ["", "XYZ", "2020", None, True])
def test_unknown_or_invalid_code_rejected(code):
    with pytest.raises(ValueError, match="Incoterm code|unknown Incoterms"):
        get_incoterm(code)


@pytest.mark.parametrize("transport", ["road", "air", "", 1])
def test_invalid_transport_filter_rejected(transport):
    with pytest.raises(ValueError, match="transport must be"):
        list_incoterms(transport=transport)
