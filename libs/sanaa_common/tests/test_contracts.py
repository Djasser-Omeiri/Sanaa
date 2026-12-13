"""M3.5: the contract files themselves are valid, and their examples follow them."""

import pytest
from jsonschema import Draft202012Validator, ValidationError

from sanaa_common import contracts


@pytest.mark.parametrize("name", contracts.ENDPOINTS)
def test_each_endpoint_schema_is_valid_and_its_examples_follow_it(name):
    Draft202012Validator.check_schema(contracts.schema(name))
    assert contracts.examples(name), f"{name} needs at least one example answer"
    for example in contracts.examples(name):
        contracts.validate(name, example)


@pytest.mark.parametrize("name", contracts.EVENTS)
def test_each_event_schema_is_valid_and_its_examples_follow_it(name):
    Draft202012Validator.check_schema(contracts.schema(f"events/{name}"))
    for example in contracts.examples(name):
        contracts.validate_event(name, example)


def test_a_renamed_field_breaks_the_contract():
    answer = contracts.examples("search_area")[0]
    answer["radius"] = answer.pop("radius_km")
    with pytest.raises(ValidationError):
        contracts.validate("search_area", answer)


def test_an_extra_field_breaks_the_contract():
    """A new field is a change of contract too: the schema changes first (README)."""
    answer = contracts.examples("can_apply")[0]
    answer["reason"] = "new"
    with pytest.raises(ValidationError):
        contracts.validate("can_apply", answer)


def test_a_wrong_type_breaks_the_contract():
    answer = contracts.examples("search_area")[0]
    answer["latitude"] = 36.75  # a float, not the decimal text
    with pytest.raises(ValidationError):
        contracts.validate("search_area", answer)


def test_events_carry_no_personal_details():
    for name in contracts.EVENTS:
        properties = contracts.schema(f"events/{name}")["properties"]
        assert not {"phone", "full_name", "latitude", "longitude"} & set(properties), name


def test_an_unknown_contract_name_is_an_error():
    with pytest.raises(KeyError):
        contracts.validate("nope", {})
    with pytest.raises(KeyError):
        contracts.validate_event("request.exploded", {})


def test_the_contracts_ship_with_the_installed_library(tmp_path):
    """Built as a wheel (as CI installs it), the package keeps the JSON files."""
    import subprocess
    import sys
    import zipfile
    from pathlib import Path

    root = Path(contracts.__file__).resolve().parents[2]
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", "-w", str(tmp_path), str(root)],
        check=True,
    )
    wheel = next(tmp_path.glob("sanaa_common-*.whl"))
    names = zipfile.ZipFile(wheel).namelist()
    for name in contracts.ENDPOINTS:
        assert f"sanaa_common/contracts/{name}.json" in names
    for name in contracts.EVENTS:
        assert f"sanaa_common/contracts/events/{name}.json" in names
