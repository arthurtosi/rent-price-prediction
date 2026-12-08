"""Base comum da modelagem.

Todos os experimentos carregam o mesmo dado, usam o mesmo pré-processamento e as
mesmas métricas — sem isso a comparação entre variantes não é justa.
"""
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RANDOM_STATE = 51  # seed única do split, compartilhada por todos os notebooks/scripts

TARGET = "rent_price"
BASE_CATEGORICAL = ["city"]
BASE_NUMERIC = [
    "condo_fee", "area_m2", "bedrooms", "bathrooms", "parking_spaces", "pets_allowed",
    "has_pool", "has_gym", "has_party_hall", "has_barbecue_grill", "is_house",
    "has_air_conditioning", "has_balcony", "has_furnished", "has_elevator",
]

def load_final_df(project_root: str | Path) -> pd.DataFrame:
    return pd.read_csv(project_root / "data/cleaned_data.csv")

def make_estimator(model, extra_numeric=(), extra_categorical=(), scale_numeric=False):
    """Pipeline padrão: OneHot nas categóricas + alvo em log1p.

    As colunas de localização entram por extra_numeric (mediana, lat/long) ou
    extra_categorical (cluster). scale_numeric=True para modelos sensíveis a escala.
    """
    categorical = BASE_CATEGORICAL + list(extra_categorical)
    numeric = BASE_NUMERIC + list(extra_numeric)
    numeric_transformer = StandardScaler() if scale_numeric else "passthrough"
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), categorical),
        ("num", numeric_transformer, numeric),
    ])
    pipe = Pipeline([("prep", prep), ("model", model)])
    return TransformedTargetRegressor(regressor=pipe, func=np.log1p, inverse_func=np.expm1)

def features(extra_numeric=(), extra_categorical=()):
    """Lista completa de colunas que o estimator espera."""
    return (BASE_CATEGORICAL + list(extra_categorical)
            + BASE_NUMERIC + list(extra_numeric))

def evaluate(name: str, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ape = np.abs(y_true - y_pred) / y_true
    return {
        "modelo": name,
        "MAE": mean_absolute_error(y_true, y_pred),
        "RMSE": root_mean_squared_error(y_true, y_pred),
        "R2": r2_score(y_true, y_pred),
        "MAPE_%": ape.mean() * 100,
        "dentro_15%": (ape <= 0.15).mean() * 100,
    }
