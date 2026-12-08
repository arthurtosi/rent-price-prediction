"""Codificação do bairro pela mediana de aluguel/m². Usa o alvo (rent_price),
então deve ser ajustada apenas com o conjunto de treino.

Escolhida por experimento: venceu cluster K=5, one-hot de bairro cru,
TargetEncoder da sklearn e versões suavizadas (ver relatório).
"""
import pandas as pd

COL_NAME = "nb_median_rent_m2"

def build_neighborhood_medians(train_df: pd.DataFrame, min_listings: int = 2) -> tuple[pd.DataFrame, pd.Series]:
    """
    Aprende o mapa bairro -> mediana de aluguel/m² usando somente o treino

    Retorna (map_df, city_medians):
    - map_df: [city, neighborhood, nb_median_rent_m2], só bairros com amostra suficiente
    - city_medians: Series city -> mediana da cidade (fallback para bairros não mapeados)
    """
    df = train_df.copy()
    df["rent_per_m2"] = df["rent_price"] / df["area_m2"]

    stats = (
        df.groupby(["city", "neighborhood"])["rent_per_m2"]
        .agg(["median", "size"])
        .reset_index()
    )
    map_df = (
        stats[stats["size"] >= min_listings]
        .rename(columns={"median": COL_NAME})
        [["city", "neighborhood", COL_NAME]]
    )
    city_medians = df.groupby("city")["rent_per_m2"].median()
    return map_df, city_medians


def apply_neighborhood_medians(df: pd.DataFrame, map_df: pd.DataFrame, city_medians: pd.Series) -> pd.DataFrame:
    """Aplica o mapa; bairro fora do mapa recebe a mediana da cidade."""
    out = df.merge(map_df, on=["city", "neighborhood"], how="left")
    out.index = df.index  # merge reseta o índice; restaura para manter o split alinhado
    out[COL_NAME] = out[COL_NAME].fillna(out["city"].map(city_medians))
    return out
