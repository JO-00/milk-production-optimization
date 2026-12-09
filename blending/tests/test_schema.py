import json, warnings
import pytest
from pydantic import ValidationError
from schema import *

SAMPLE = {
  "sources": [
    {"id": "ferme_A_P1", "available_l": 5000, "cost": 0.9, "fat": 3.8, "protein": 3.2, "age_class": "P1"},
    {"id": "ferme_B_P3", "available_l": 2000, "cost": 0.7, "fat": 3.2, "protein": 3.0, "age_class": "P3"}],
  "products": [
    {"id": "bouteille", "demand_l": 3000, "fat_min": 3.0, "fat_max": 3.8, "protein_min": 3.0, "allowed_age": ["P1"]},
    {"id": "fromage", "demand_l": 1000, "allowed_age": "P2|P3"}],
  "params": {"shortage_penalty": 5.0}}

def test_valid_roundtrip():
    inp = BlendingInput.model_validate(SAMPLE)
    again = BlendingInput.model_validate_json(inp.model_dump_json())
    assert again == inp
    assert inp.products[1].allowed_age == ["P2", "P3"]   # chaîne CSV parsée
    assert inp.products[0].accepts(inp.sources[0])
    assert not inp.products[0].accepts(inp.sources[1])

def test_unknown_field_rejected():
    bad = json.loads(json.dumps(SAMPLE)); bad["sources"][0]["availible_l"] = 1
    with pytest.raises(ValidationError): BlendingInput.model_validate(bad)

def test_bad_age_class():
    bad = json.loads(json.dumps(SAMPLE)); bad["sources"][0]["age_class"] = "P9"
    with pytest.raises(ValidationError): BlendingInput.model_validate(bad)

def test_fat_range():
    bad = json.loads(json.dumps(SAMPLE)); bad["products"][0]["fat_min"] = 4.5
    with pytest.raises(ValidationError): BlendingInput.model_validate(bad)

def test_duplicate_ids():
    bad = json.loads(json.dumps(SAMPLE)); bad["sources"][1]["id"] = "ferme_A_P1"
    with pytest.raises(ValidationError): BlendingInput.model_validate(bad)

def test_negative_volume():
    bad = json.loads(json.dumps(SAMPLE)); bad["sources"][0]["available_l"] = -1
    with pytest.raises(ValidationError): BlendingInput.model_validate(bad)

def test_penalty_warning():
    bad = json.loads(json.dumps(SAMPLE)); bad["params"]["shortage_penalty"] = 0.5
    with pytest.warns(UserWarning): BlendingInput.model_validate(bad)

def test_output_helpers():
    out = BlendingOutput(status="optimal", total_cost=10.0, allocation=[
        AllocationLine(source="a", product="p", liters=3),
        AllocationLine(source="b", product="p", liters=2)])
    assert out.liters_by_product() == {"p": 5}
    assert out.liters_by_source() == {"a": 3, "b": 2}
    assert out.is_optimal
