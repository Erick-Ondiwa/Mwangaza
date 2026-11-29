import json

import pytest

from app.financial_context import get_public_financial_context


@pytest.fixture
def public_data_dir(tmp_path):
    (tmp_path / "kenya_macro_financial_indicators.csv").write_text(
        "country,country_iso3,indicator_code,indicator_name,year,value,unit,source_url\n"
        "Kenya,KEN,FR.INR.LEND,Lending interest rate (%),2019,12.5,,https://example.test/lending\n"
        "Kenya,KEN,FR.INR.LEND,Lending interest rate (%),2020,11.0,,https://example.test/lending\n"
        "Kenya,KEN,FR.INR.LEND,Lending interest rate (%),2021,10.5,,https://example.test/lending\n"
        "Kenya,KEN,FS.AST.PRVT.GD.ZS,Domestic credit (% GDP),2021,32.0,,https://example.test/credit\n",
        encoding="utf-8",
    )
    (tmp_path / "source_manifest.json").write_text(
        json.dumps({"source": "World Bank Indicators API", "retrieved_at_utc": "2022-01-01T00:00:00Z"}),
        encoding="utf-8",
    )
    return tmp_path


def test_public_context_returns_latest_value_with_provenance(public_data_dir):
    result = get_public_financial_context("FR.INR.LEND", data_dir=public_data_dir)

    assert result["unit"] == "%"
    assert result["observations"] == [{"year": 2021, "value": 10.5}]
    assert result["source"] == "World Bank Indicators API"
    assert result["source_url"] == "https://example.test/lending"


def test_public_context_returns_requested_series_and_correct_unit(public_data_dir):
    result = get_public_financial_context(
        "FS.AST.PRVT.GD.ZS", 2021, 2021, data_dir=public_data_dir
    )

    assert result["unit"] == "% of GDP"
    assert result["observations"] == [{"year": 2021, "value": 32.0}]


@pytest.mark.parametrize(
    ("indicator_code", "start_year", "end_year"),
    [
        ("not-approved", None, None),
        ("FR.INR.LEND", 2021, None),
        ("FR.INR.LEND", 2022, 2021),
        ("FR.INR.LEND", True, 2021),
        ("FR.INR.LEND", 1960, 1961),
    ],
)
def test_public_context_rejects_invalid_requests(
    public_data_dir, indicator_code, start_year, end_year
):
    with pytest.raises(ValueError):
        get_public_financial_context(
            indicator_code, start_year, end_year, data_dir=public_data_dir
        )
