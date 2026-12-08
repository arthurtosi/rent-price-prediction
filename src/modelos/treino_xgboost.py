"""Treino do modelo final XGBoost (hiperparâmetros do GridSearchCV do estudo em modelagem_xgboost.ipynb)"""
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from xgboost import XGBRegressor

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "src"))

from utils.geo import load_coordinates, apply_coordinates
from utils.modeling import (RANDOM_STATE, TARGET, load_final_df, make_estimator,
                            features, evaluate)

LOCALIZACAO = ["latitude", "longitude"]
FEATS = features(extra_numeric=LOCALIZACAO)

# Melhores hiperparâmetros do GridSearchCV do estudo.
XGB_PARAMS = dict(n_estimators=300, max_depth=6, learning_rate=0.05, subsample=0.8,
                  colsample_bytree=0.8, objective="reg:squarederror",
                  tree_method="hist", random_state=RANDOM_STATE, n_jobs=-1)


def aplicar_localizacao(df, coords):
    """Adiciona latitude/longitude do bairro"""
    return apply_coordinates(df, coords)


def treinar(df_treino):
    modelo = make_estimator(XGBRegressor(**XGB_PARAMS), extra_numeric=LOCALIZACAO)
    modelo.fit(df_treino[FEATS], df_treino[TARGET])
    return modelo


MODELO_SALVO = PROJECT_ROOT / "models/xgb_final.joblib"


def treinar_para_inferencia():
    """Modelo de produção: 100% do dataset limpo. Retorna (modelo, coords)."""
    df = load_final_df(PROJECT_ROOT)
    coords = load_coordinates(PROJECT_ROOT)
    modelo = treinar(aplicar_localizacao(df, coords))

    MODELO_SALVO.parent.mkdir(exist_ok=True)
    joblib.dump({"modelo": modelo, "coords": coords}, MODELO_SALVO)
    return modelo, coords


def carregar_para_inferencia():
    """Usa o modelo salvo no repositório; se não existir, treina."""
    if MODELO_SALVO.exists():
        salvo = joblib.load(MODELO_SALVO)
        return salvo["modelo"], salvo["coords"]
    return treinar_para_inferencia()


def main():
    df = load_final_df(PROJECT_ROOT)
    train, test = train_test_split(df, test_size=0.3, random_state=RANDOM_STATE)

    coords = load_coordinates(PROJECT_ROOT)
    train, test = aplicar_localizacao(train, coords), aplicar_localizacao(test, coords)

    modelo = treinar(train)
    pred = modelo.predict(test[FEATS])
    metricas = evaluate("XGBoost", test[TARGET], pred)

    print("Métricas no teste (nunca visto no treino):")
    for k, v in metricas.items():
        if k != "modelo":
            print(f"  {k:12} {v:8.2f}")

    seg = pd.cut(test[TARGET], [0, 1500, 5000, np.inf], labels=["<=1500", "1500-5000", ">5000"])
    ape = np.abs(test[TARGET].values - pred) / test[TARGET].values
    print("\nPor segmento de preço:")
    print(pd.DataFrame({"seg": seg, "ape": ape}).groupby("seg", observed=True)["ape"].agg(
        n="size", MAPE=lambda s: round(s.mean() * 100, 1),
        dentro15=lambda s: round((s <= .15).mean() * 100, 1)).to_string())


if __name__ == "__main__":
    main()
