"""Codificação do bairro por latitude/longitude, via cache gerado pelo latlon.ipynb
(geopy/Nominatim). Coordenadas não derivam do alvo, então não há fit-no-treino:
é só um merge com o cache.
"""
from pathlib import Path
import pandas as pd

CACHE_PATH = "data/bairros_grande_vitoria_latlon.csv"


def load_coordinates(project_root: str | Path) -> pd.DataFrame:
    """Lê o cache de coordenadas [neighborhood, city, latitude, longitude]."""
    return pd.read_csv(project_root / CACHE_PATH)


def apply_coordinates(df: pd.DataFrame, coords_df: pd.DataFrame) -> pd.DataFrame:
    """
    Adiciona latitude/longitude por (city, neighborhood).

    Bairro sem coordenada no cache recebe o centroide da cidade (mediana das
    coordenadas dos bairros da cidade), consistente com o fallback por cidade
    das outras codificações.
    """
    out = df.merge(
        coords_df[["city", "neighborhood", "latitude", "longitude"]],
        on=["city", "neighborhood"],
        how="left",
    )
    out.index = df.index  # merge reseta o índice; restaura para manter o split alinhado

    city_centroids = coords_df.groupby("city")[["latitude", "longitude"]].median()
    for col in ["latitude", "longitude"]:
        out[col] = out[col].fillna(out["city"].map(city_centroids[col]))
    return out
