"""Offline versioned minor-unit facts from SIX List One; no guessed defaults.

Currency codes/funds metadata do not establish FX rates, enabled markets,
provider acceptance, cash rounding, tax policy or actual account charges.
"""
import hashlib
import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

from app.core.domain.money_validation import currency_label

SOURCE_URL = "https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml"
RECORD_SHA256 = "314b8d0367c9ad7ee2796d8c598d287effaaa18cb6d8ee6daf59d56164908ddd"
FILE_SHA256 = "843ef34a32a59b74415460677c1728c0f03e445e4fed3dd0d9939260379d13b8"
REFERENCE_PATH = Path(__file__).with_name("currency_reference_2026_09_17.json")


@lru_cache(maxsize=1)
def _reference():
    try:
        with REFERENCE_PATH.open("rb") as stream:
            content = stream.read(65537)
        # Git's Windows checkout can use CRLF while container checkouts use LF.
        # Only those line endings are equivalent; metadata/content still pin.
        if len(content) > 65536:
            raise ValueError()
        content = content.replace(b"\r\n", b"\n")
        if hashlib.sha256(content).hexdigest() != FILE_SHA256:
            raise ValueError()
        payload = json.loads(content)
        values = payload["minor_units"]
        if type(values) is not dict or len(values) != 178:
            raise ValueError()
        for code, digits in values.items():
            if currency_label(code) != code or digits is not None and (type(digits) is not int or digits not in {0, 2, 3, 4}):
                raise ValueError()
        digest = hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if digest != RECORD_SHA256 or payload["record_sha256"] != RECORD_SHA256:
            raise ValueError()
        published = date.fromisoformat(payload["published"])
        retrieved = datetime.fromisoformat(payload["retrieved_at_utc"])
        if (payload["schema_version"] != 1 or payload["source_url"] != SOURCE_URL
            or published != date(2026, 9, 17) or retrieved.utcoffset() is None or published > retrieved.date()
            or payload["source_sha256"] != "cc54c0b87fc74f807185d27892fae859acb6cbb44232a9f0ba0e4f9486bd9086"):
            raise ValueError()
        provenance = {key: payload[key] for key in ["published", "retrieved_at_utc", "source_url", "source_sha256", "hash_basis", "record_sha256"]}
        return MappingProxyType(values), MappingProxyType(provenance)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ValueError("Pinned currency precision reference is unavailable or invalid.") from None


def optional_minor_unit(currency):
    return _reference()[0].get(currency_label(currency))


def minor_unit_exponent(currency):
    value = optional_minor_unit(currency)
    if value is None:
        raise ValueError("Currency minor-unit precision is unavailable in the pinned reference.")
    return value


def configured_minor_units():
    return MappingProxyType({key: value for key, value in _reference()[0].items() if value is not None})


def precision_provenance(currency):
    code = currency_label(currency)
    return dict(_reference()[1], currency=code, digits=optional_minor_unit(code),
        status="PINNED_REFERENCE" if optional_minor_unit(code) is not None else "UNAVAILABLE")
