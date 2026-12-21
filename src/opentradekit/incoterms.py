"""Incoterms 2020 reference profiles for trade workflow documentation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IncotermRule:
    """High-level Incoterms 2020 rule reference, not a contract or legal opinion."""

    code: str
    name: str
    transport_modes: tuple[str, ...]
    delivery_point: str
    risk_transfer: str
    main_carriage_payer: str
    export_clearance: str
    import_clearance: str
    seller_must_arrange_insurance: bool
    unloading_at_destination: str


_ANY_MODE = ("Any mode of transport",)
_SEA = ("Sea and inland waterway transport",)

_RULES = {
    "EXW": IncotermRule("EXW", "Ex Works", _ANY_MODE,
        "Goods placed at the buyer’s disposal at the named place, not loaded.",
        "When the goods are placed at the buyer’s disposal at the named place.",
        "Buyer", "Buyer", "Buyer", False, "Buyer"),
    "FCA": IncotermRule("FCA", "Free Carrier", _ANY_MODE,
        "Goods delivered to the buyer-nominated carrier at the named place.",
        "When delivery to the carrier or nominated person is completed at the named place.",
        "Buyer", "Seller", "Buyer", False, "Buyer"),
    "CPT": IncotermRule("CPT", "Carriage Paid To", _ANY_MODE,
        "Goods delivered to the carrier; seller also contracts and pays carriage to the named destination.",
        "When goods are handed to the first carrier, not on arrival at destination.",
        "Seller", "Seller", "Buyer", False, "Depends on the contract of carriage"),
    "CIP": IncotermRule("CIP", "Carriage and Insurance Paid To", _ANY_MODE,
        "Goods delivered to the carrier; seller contracts and pays carriage and insurance to the named destination.",
        "When goods are handed to the first carrier, not on arrival at destination.",
        "Seller", "Seller", "Buyer", True, "Depends on the contract of carriage"),
    "DAP": IncotermRule("DAP", "Delivered at Place", _ANY_MODE,
        "Goods placed at the buyer’s disposal on the arriving means of transport, ready for unloading.",
        "At the named destination, ready for unloading.",
        "Seller", "Seller", "Buyer", False, "Buyer"),
    "DPU": IncotermRule("DPU", "Delivered at Place Unloaded", _ANY_MODE,
        "Goods delivered after unloading from the arriving means of transport at the named destination.",
        "At the named destination after unloading.",
        "Seller", "Seller", "Buyer", False, "Seller"),
    "DDP": IncotermRule("DDP", "Delivered Duty Paid", _ANY_MODE,
        "Import-cleared goods placed at the buyer’s disposal on the arriving means of transport, ready for unloading.",
        "At the named destination, ready for unloading.",
        "Seller", "Seller", "Seller", False, "Buyer"),
    "FAS": IncotermRule("FAS", "Free Alongside Ship", _SEA,
        "Goods placed alongside the vessel nominated by the buyer at the named port of shipment.",
        "When goods are placed alongside the vessel at the port of shipment.",
        "Buyer", "Seller", "Buyer", False, "Buyer"),
    "FOB": IncotermRule("FOB", "Free on Board", _SEA,
        "Goods delivered on board the vessel nominated by the buyer at the named port of shipment.",
        "When goods are on board the vessel at the port of shipment.",
        "Buyer", "Seller", "Buyer", False, "Buyer"),
    "CFR": IncotermRule("CFR", "Cost and Freight", _SEA,
        "Goods delivered on board the vessel; seller contracts and pays freight to the named port of destination.",
        "When goods are on board the vessel at the port of shipment, not on arrival.",
        "Seller", "Seller", "Buyer", False, "Depends on the contract of carriage"),
    "CIF": IncotermRule("CIF", "Cost, Insurance and Freight", _SEA,
        "Goods delivered on board the vessel; seller contracts and pays freight and insurance to the named port of destination.",
        "When goods are on board the vessel at the port of shipment, not on arrival.",
        "Seller", "Seller", "Buyer", True, "Depends on the contract of carriage"),
}


def get_incoterm(code: str) -> IncotermRule:
    """Return an Incoterms 2020 profile by its three-letter code."""
    if not isinstance(code, str):
        raise ValueError("Incoterm code must be a three-letter string")
    normalized = code.strip().upper()
    try:
        return _RULES[normalized]
    except KeyError as exc:
        raise ValueError(f"unknown Incoterms 2020 code: {normalized!r}") from exc


def list_incoterms(*, transport: str | None = None) -> tuple[IncotermRule, ...]:
    """List Incoterms 2020 profiles, optionally filtered by transport mode.

    Use transport="sea" for the four sea/inland-waterway rules; use
    transport="any" for the seven rules suitable for any mode.
    """
    if transport is None:
        return tuple(_RULES.values())
    if not isinstance(transport, str):
        raise ValueError('transport must be "any", "sea", or None')
    mode = transport.strip().lower()
    if mode == "any":
        return tuple(rule for rule in _RULES.values() if rule.transport_modes == _ANY_MODE)
    if mode == "sea":
        return tuple(rule for rule in _RULES.values() if rule.transport_modes == _SEA)
    raise ValueError('transport must be "any", "sea", or None')
