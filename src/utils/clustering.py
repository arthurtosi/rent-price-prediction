"""Clusterização de bairros por preço/m² (mediana). Como usa o alvo (rent_price),
deve ser ajustada apenas com o conjunto de treino."""
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

RANDOM_STATE = 42
RARE_LABEL = "rare"


def build_neighborhood_clusters(train_df: pd.DataFrame, k: int=5, min_listings: int=2) -> pd.DataFrame:
    """
    Retorna DataFrame [city, neighborhood, neighborhood_cluster], com clusters
    ordenados por preço/m² (maior = mais caro) e bairros raros como 'rare'.
    """
    df = train_df.copy()
    df["rent_per_m2"] = df["rent_price"] / df["area_m2"]

    stats = (
        df.groupby(["city", "neighborhood"])
        .agg(
            listing_count=("rent_price", "size"),
            median_rent_per_m2=("rent_per_m2", "median"),
        )
        .reset_index()
    )

    base = stats[stats["listing_count"] >= min_listings].copy()

    x_scaled = StandardScaler().fit_transform(base[["median_rent_per_m2"]])
    kmeans = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=20)
    base["raw_cluster"] = kmeans.fit_predict(x_scaled)

    # Reordena os rótulos arbitrários do KMeans: cluster maior = bairro mais caro.
    ordem = base.groupby("raw_cluster")["median_rent_per_m2"].median().sort_values()
    renumeracao = {antigo: novo for novo, antigo in enumerate(ordem.index)}
    base["neighborhood_cluster"] = base["raw_cluster"].map(renumeracao).astype(str)

    map_df = stats[["city", "neighborhood"]].merge(
        base[["city", "neighborhood", "neighborhood_cluster"]],
        on=["city", "neighborhood"],
        how="left",
    )
    map_df["neighborhood_cluster"] = map_df["neighborhood_cluster"].fillna(RARE_LABEL)
    return map_df


def apply_clusters(df: pd.DataFrame, map_df: pd.DataFrame) -> pd.DataFrame:
    """Aplica o mapa a qualquer DataFrame; bairro fora do mapa vira 'rare'."""
    out = df.merge(map_df, on=["city", "neighborhood"], how="left")
    out.index = df.index  # merge reseta o índice; restaura para manter o split alinhado
    out["neighborhood_cluster"] = out["neighborhood_cluster"].fillna(RARE_LABEL)
    return out
