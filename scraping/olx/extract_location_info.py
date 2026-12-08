from pathlib import Path
import json
import time

import pandas as pd
import requests

DIR = Path(__file__).parent
RENTALS_CSV = DIR / "rentals_info.csv"
RENTALS_JSON = DIR / "rentals_info.json"

VIACEP_URL = "https://viacep.com.br/ws/{cep}/json/"
LOCATION_COLUMNS = ["logradouro", "bairro", "localidade", "uf"]


def fetch_cep(cep: str) -> dict:
    response = requests.get(VIACEP_URL.format(cep=cep), timeout=10)
    response.raise_for_status()
    data = response.json()
    if data.get("erro"):
        return {}
    return {col: data.get(col) for col in LOCATION_COLUMNS}


def enrich_with_location(df: pd.DataFrame) -> pd.DataFrame:
    cache: dict[int, dict] = {}
    unique_ceps = df["cep"].dropna().astype(int).unique()

    for i, cep_int in enumerate(unique_ceps, start=1):
        cep = f"{cep_int:08d}"
        print(f"Fetching {i}/{len(unique_ceps)}: {cep}")
        try:
            cache[cep_int] = fetch_cep(cep)
        except requests.RequestException as exc:
            print(f"  failed: {exc}")
            cache[cep_int] = {}
        time.sleep(0.1)

    for col in LOCATION_COLUMNS:
        df[col] = df["cep"].map(
            lambda cep: cache.get(int(cep), {}).get(col) if pd.notna(cep) else None
        )

    return df


def save_outputs(df: pd.DataFrame) -> None:
    df["cep"] = df["cep"].astype("Int64")
    df.to_csv(RENTALS_CSV, index=False)

    records = json.loads(df.to_json(orient="records"))
    with RENTALS_JSON.open("w", encoding="utf-8") as file:
        json.dump(records, file, ensure_ascii=False, indent=2)


def main() -> None:
    df = pd.read_csv(RENTALS_CSV)
    df = enrich_with_location(df)
    save_outputs(df)
    print(f"Saved {len(df)} rows to {RENTALS_CSV.name} and {RENTALS_JSON.name}")


if __name__ == "__main__":
    main()
