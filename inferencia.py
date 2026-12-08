"""Inferência do modelo final.

Lê entrada.csv (coluna id + atributos documentados no README), carrega o modelo
treinado (models/xgb_final.joblib; se não existir, treina com o dataset completo)
e gera resultado.csv com id,valor_previsto.

    python inferencia.py
"""
import sys
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / "src"))
sys.path.append(str(ROOT / "src" / "modelos"))

from treino_xgboost import carregar_para_inferencia, aplicar_localizacao, FEATS, LOCALIZACAO
from utils.modeling import load_final_df


def normalizar(texto):
    """minúsculo e sem acento, para casar grafias diferentes de cidade/bairro"""
    if pd.isna(texto):
        return texto
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower().strip()


def main():
    modelo, coords = carregar_para_inferencia()

    entrada = pd.read_csv(ROOT / "entrada.csv")
    df = entrada.copy()

    # 'vitoria' / 'JARDIM CAMBURI' etc. viram a grafia canônica do nosso dataset
    base = load_final_df(ROOT)
    canon_city = {normalizar(v): v for v in base["city"].unique()}
    canon_nb = {normalizar(v): v for v in base["neighborhood"].unique()}
    if "city" in df.columns:
        df["city"] = df["city"].map(lambda v: canon_city.get(normalizar(v), v))
    if "neighborhood" in df.columns:
        df["neighborhood"] = df["neighborhood"].map(lambda v: canon_nb.get(normalizar(v), v))

    # atributo não enviado vira coluna vazia. localização é derivada de city/neighborhood
    colunas_base = [c for c in FEATS if c not in LOCALIZACAO] + ["neighborhood"]
    for col in colunas_base:
        if col not in df.columns:
            df[col] = pd.NA

    # faltantes: mediana para contínuas, moda para binárias
    for col in colunas_base:
        if col not in base.columns or not pd.api.types.is_numeric_dtype(base[col]):
            continue
        binaria = base[col].dropna().isin([0, 1]).all()
        preenchimento = base[col].mode()[0] if binaria else base[col].median()
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(preenchimento)

    df = aplicar_localizacao(df, coords)
    pred = modelo.predict(df[FEATS])

    resultado = pd.DataFrame({"id": entrada["id"], "valor_previsto": pred.round(2)})
    resultado.to_csv(ROOT / "resultado.csv", index=False)
    print(f"resultado.csv gerado ({len(resultado)} previsões)")


if __name__ == "__main__":
    main()
