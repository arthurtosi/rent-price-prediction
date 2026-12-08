# Predição de Preço de Aluguel — Grande Vitória (ES)

Projeto final de Inteligência Artificial (2026/2). Modelo de machine learning que
estima o valor de aluguel de imóveis residenciais na Grande Vitória, com dados
coletados pelo próprio grupo em 4 fontes: VivaReal, ZAP Imóveis, OLX e Netimóveis.

Requer **Python 3.13+**.

```bash
python3 -m pip install -r requirements.txt
```

## Como rodar a inferência (correção)

Coloque o `entrada.csv` na raiz do repositório e rode:

```bash
python3 inferencia.py
```

O script carrega o modelo treinado (`models/xgb_final.joblib`, versionado no
repositório) e gera o `resultado.csv` no formato `id,valor_previsto`. Se o arquivo do
modelo não existir, ele treina na hora com `data/cleaned_data.csv` — nos dois casos o
resultado é o mesmo e não precisa de nenhum passo manual.

### Atributos do entrada.csv

| coluna | descrição |
|---|---|
| `id` | identificação da amostra |
| `city` | cidade (Vitória, Vila Velha, Serra, Cariacica, Viana, Fundão ou Guarapari) |
| `neighborhood` | bairro |
| `area_m2` | área total em m² |
| `bedrooms` | número de quartos |
| `bathrooms` | número de banheiros |
| `parking_spaces` | vagas de garagem |
| `condo_fee` | valor do condomínio (R$) |
| `pets_allowed` | aceita animais (0/1) |
| `is_house` | é casa (1) ou apartamento/outro (0) |
| `has_pool`, `has_gym`, `has_party_hall`, `has_barbecue_grill` | comodidades (0/1) |
| `has_air_conditioning`, `has_balcony`, `has_furnished`, `has_elevator` | comodidades (0/1) |

Atributos ausentes ou vazios são preenchidos automaticamente (mediana do dataset para
numéricos). Bairros desconhecidos recebem as coordenadas do centro da cidade.

## Estrutura do projeto

```
scraping/                     coleta de dados
  scrape_vivareal.py            VivaReal (Playwright, JSON-LD)
  scrape_zap.py                 ZAP Imóveis (Playwright, JSON-LD)
  scrape_netimoveis.py          Netimóveis (API JSON)
  olx/                          OLX (Playwright, 2 etapas + CEP via ViaCEP)
  unify_raw_data.py             junta as 4 fontes em data/unified_raw.csv

data/
  raw/                          coletas brutas por fonte
  unified_raw.csv               merge bruto (7.193 anúncios)
  cleaned_data.csv              dataset final de treinamento (2.670 imóveis)
  bairros_grande_vitoria_latlon.csv   coordenadas dos bairros (Nominatim)

src/
  data_cleaning.ipynb           limpeza: deduplicação (inclusive entre fontes),
                                filtros de erro/temporada, imputações
  latlon.ipynb                  geocodificação dos bairros (geopy/Nominatim)
  clusterizacao_bairros.ipynb   estudo de hipótese: clusterização de bairros (não
                                entrou no modelo final, perdeu para lat/long)
  modelagem_xgboost.ipynb       comparação das codificações de localização, tuning
                                (GridSearchCV) e avaliação do modelo final
  utils/                        funções compartilhadas (bairro, geo, modeling)
  modelos/treino_xgboost.py     treino do modelo final (usado pelo inferencia.py)

models/xgb_final.joblib         modelo treinado (gerado por treino_xgboost.py)
inferencia.py                   script de inferência (correção)
```

## Pipeline (para reproduzir do zero)

1. Coleta: scripts de `scraping/` (VivaReal e ZAP precisam de navegador visível:
   `python3 -m playwright install chromium`)
2. `python3 scraping/unify_raw_data.py`
3. `src/data_cleaning.ipynb` → gera `data/cleaned_data.csv`
4. `src/latlon.ipynb` → atualiza o cache de coordenadas (só se surgirem bairros novos)
5. `src/modelagem_xgboost.ipynb` → experimentos e avaliação
6. `python3 src/modelos/treino_xgboost.py` → treina e reporta as métricas finais

## Resultados

Modelo final: XGBoost com localização por latitude/longitude do bairro, alvo em
log, hiperparâmetros via GridSearchCV (5-fold no treino).

## Contribuições

- **Arthur Tosi**
  1. Scrape VivaReal, ZAP e NetImóveis
  2. Script de unificação dos dados extraídos das diferentes fontes
  3. Auxílio na limpeza e tratamento dos dados brutos
  4. Auxílio na avaliação de desempenho do modelo
- **João Loss**
  1. Scrape OLX
  2. Auxílio na engenharia de features
  3. Auxílio na limpeza e tratamento dos dados brutos
  4. Auxílio na avaliação de desempenho do modelo
- **Pedro Sodré**
  1. Auxílio na limpeza e tratamento dos dados brutos
  2. Auxílio na avaliação de desempenho do modelo
  3. Desenvolvimento do relatório técnico
  4. Organização da estrutura de pastas e dos notebooks do projeto
