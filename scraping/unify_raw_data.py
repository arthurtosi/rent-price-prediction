from pathlib import Path
import re

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VIVAREAL_CSV = PROJECT_ROOT / "data/raw/vivareal.csv"
ZAP_CSV = PROJECT_ROOT / "data/raw/zap.csv"
NETIMOVEIS_CSV = PROJECT_ROOT / "data/raw/netimoveis.csv"
OLX_CSV = PROJECT_ROOT / "data/raw/olx.csv"
OUTPUT_CSV = PROJECT_ROOT / "data/unified_raw.csv"


RAW_COLUMNS = [
    "source",
    "listing_id",
    "url",
    "city",
    "neighborhood",
    "street",
    "property_type",
    "state",
    "rent_price",
    "condo_fee",
    "iptu",
    "area_m2",
    "bedrooms",
    "bathrooms",
    "parking_spaces",
    "pets_allowed",
    "amenities_raw",
    "has_pool",
    "has_elevator",
    "has_balcony",
    "has_gym",
    "has_party_hall",
    "has_barbecue_grill",
    "has_furnished",
    "has_air_conditioning",
    "cep",
]


def extract_olx_listing_id(url):
    match = re.search(r"(\d+)(?:/)?$", str(url))
    return match.group(1) if match else None


def text_has_any(value, words):
    text = str(value or "").casefold()
    return int(any(word.casefold() in text for word in words))


def load_vivareal():
    df = pd.read_csv(VIVAREAL_CSV)
    df["source"] = "vivareal"
    df["cep"] = pd.NA
    return df[RAW_COLUMNS]


def load_zap():
    df = pd.read_csv(ZAP_CSV)
    df["source"] = "zap"
    df["cep"] = pd.NA
    return df[RAW_COLUMNS]


def load_netimoveis():
    df = pd.read_csv(NETIMOVEIS_CSV)
    df["source"] = "netimoveis"
    df["cep"] = pd.NA
    return df[RAW_COLUMNS]


def load_olx():
    raw = pd.read_csv(OLX_CSV)

    df = pd.DataFrame(index=raw.index)
    df["source"] = "olx"
    df["listing_id"] = raw["link"].map(extract_olx_listing_id)
    df["url"] = raw["link"]
    df["city"] = raw["localidade"]
    df["neighborhood"] = raw["bairro"]
    df["street"] = raw["logradouro"]
    df["property_type"] = pd.NA
    df["state"] = raw["uf"]
    df["rent_price"] = raw["rental_price"]
    df["condo_fee"] = raw["condo_price"]
    df["iptu"] = raw["iptu_price"]
    df["area_m2"] = raw["area"]
    df["bedrooms"] = raw["bedrooms"]
    df["bathrooms"] = raw["bathrooms"]
    df["parking_spaces"] = raw["garage_spaces"]
    df["pets_allowed"] = raw["details"].map(lambda value: text_has_any(value, ["Permitido animais"]))
    df["amenities_raw"] = raw["details"]
    df["has_pool"] = raw["details"].map(lambda value: text_has_any(value, ["Piscina"]))
    df["has_elevator"] = raw["details"].map(lambda value: text_has_any(value, ["Elevador"]))
    df["has_balcony"] = raw["details"].map(lambda value: text_has_any(value, ["Varanda"]))
    df["has_gym"] = raw["details"].map(lambda value: text_has_any(value, ["Academia"]))
    df["has_party_hall"] = raw["details"].map(lambda value: text_has_any(value, ["Salão de festas", "Salao de festas"]))
    df["has_barbecue_grill"] = raw["details"].map(lambda value: text_has_any(value, ["Churrasqueira"]))
    df["has_furnished"] = raw["details"].map(lambda value: text_has_any(value, ["Mobiliado"]))
    df["has_air_conditioning"] = raw["details"].map(lambda value: text_has_any(value, ["Ar condicionado", "Ar-condicionado"]))
    df["cep"] = raw["cep"]

    return df[RAW_COLUMNS]


def main():
    vivareal = load_vivareal()
    zap = load_zap()
    olx = load_olx()

    frames = [vivareal, zap, olx]
    if NETIMOVEIS_CSV.exists():
        frames.append(load_netimoveis())

    unified = pd.concat(frames, ignore_index=True)
    unified.to_csv(OUTPUT_CSV, index=False)


if __name__ == "__main__":
    main()
