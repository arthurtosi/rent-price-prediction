import argparse
import json
from datetime import datetime

import requests

try:
    from scraping.common import clean_text, parse_money, parse_number, write_csv
except ModuleNotFoundError:
    from common import clean_text, parse_money, parse_number, write_csv


API_URL = "https://www.netimoveis.com/pesquisa"
SITE_URL = "https://www.netimoveis.com"
OUTPUT_CSV = "data/raw/netimoveis.csv"
PAGE_STEP = 3

HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Referer": "https://www.netimoveis.com/locacao/espirito-santo?transacao=locacao&localizacao=BR-ES&pagina=1",
    "User-Agent": "Mozilla/5.0",
    "X-Requested-With": "XMLHttpRequest",
}

ES_LOCATION = {
    "urlPais": "BR",
    "urlEstado": "espirito-santo",
    "urlCidade": "",
    "urlRegiao": "",
    "urlBairro": "",
    "urlLogradouro": "",
    "idAgrupamento": "",
    "tipo": "estado",
    "idLocalizacao": "BR-ES",
}

AMENITIES = {
    "has_pool": ("piscina", "Piscina"),
    "has_elevator": ("elevadorSocial", "Elevador"),
    "has_balcony": ("varanda", "Varanda"),
    "has_gym": ("academia", "Academia"),
    "has_party_hall": ("salaoDeFestas", "Salao de festas"),
    "has_barbecue_grill": ("churrasqueira", "Churrasqueira"),
    "has_furnished": ("mobiliado", "Mobiliado"),
    "has_air_conditioning": ("arCondicionado", "Ar condicionado"),
}


def property_type_from_netimoveis(raw_type):
    """Converte o tipo da Netimoveis para o padrão simples do dataset."""
    text = (clean_text(raw_type) or "").casefold()

    if text.startswith("apartamento") or text in {"kitchenette", "dúplex"}:
        return "Apartment"

    if text in {"casa", "casa em condomínio"}:
        return "House"

    return None


def absolute_url(path):
    """Monta a URL completa do anuncio."""
    if not path:
        return None
    if str(path).startswith("http"):
        return path
    return f"{SITE_URL}/{str(path).lstrip('/')}"


def fetch_page(page_number):
    """Busca uma pagina/bloco de anuncios na API da Netimoveis."""
    params = {
        "localizacao": json.dumps([ES_LOCATION], ensure_ascii=False, separators=(",", ":")),
        "pagina": page_number,
        "transacao": "locacao",
        "retornaPaginacao": "true",
        "outrasPags": "true",
    }
    return requests.get(API_URL, params=params, headers=HEADERS, timeout=30).json()


def amenities_from_item(item):
    """Transforma as comodidades booleanas da API em texto simples."""
    amenities = []
    for raw_field, label in AMENITIES.values():
        if item.get(raw_field):
            amenities.append(label)
    if item.get("permiteAnimais"):
        amenities.append("Permite animais")
    return amenities


def normalize_item(item, page_number, captured_at):
    """Converte um anuncio da Netimoveis para as colunas usadas no projeto."""
    property_type = property_type_from_netimoveis(item.get("tipoImovel1"))
    if not property_type:
        return None

    row = {
        "source": "netimoveis",
        "listing_id": clean_text(item.get("imovelSan_Id")),
        "url": absolute_url(item.get("urlDetalheImovel")),
        "property_type": property_type,
        "state": clean_text(item.get("nomeEstado")) or "Espírito Santo",
        "city": clean_text(item.get("nomeCidade")),
        "neighborhood": clean_text(item.get("nomeBairro")),
        "street": clean_text(item.get("logradouroPublico")),
        "rent_price": parse_money(item.get("valorLocacao")),
        "condo_fee": parse_money(item.get("valorCondominio")),
        "iptu": parse_money(item.get("valorIPTU")),
        "area_m2": parse_number(item.get("areaRealPrivativa")),
        "bedrooms": parse_number(item.get("quartos")),
        "bathrooms": parse_number(item.get("banho") or item.get("banhos")),
        "rooms": None,
        "parking_spaces": parse_number(item.get("vagaGaragem") or item.get("vagasGaragem")),
        "pets_allowed": item.get("permiteAnimais"),
        "amenities_raw": "; ".join(amenities_from_item(item)),
        "description": clean_text(item.get("textoAnuncio") or item.get("descricao")),
        "page_number": page_number,
        "captured_at": captured_at,
    }

    for output_field, (raw_field, _) in AMENITIES.items():
        row[output_field] = int(bool(item.get(raw_field)))

    return row


def scrape_netimoveis(output):
    """Coleta anuncios residenciais da Netimoveis e salva em CSV."""
    captured_at = datetime.now().isoformat(timespec="seconds")
    rows_by_id = {}
    page_number = 1

    while True:
        print(f"Coletando Netimoveis, pagina {page_number}")
        items = fetch_page(page_number).get("lista") or []

        if not items:
            break

        for item in items:
            row = normalize_item(item, page_number, captured_at)
            if row and row["listing_id"] not in rows_by_id:
                rows_by_id[row["listing_id"]] = row

        page_number += PAGE_STEP

    rows = list(rows_by_id.values())
    write_csv(rows, output)
    print(f"Salvo: {output} ({len(rows)} imoveis residenciais)")


def parse_args():
    """Permite trocar apenas o caminho de saida quando necessario."""
    parser = argparse.ArgumentParser(description="Scraper Netimoveis.")
    parser.add_argument("--output", default=OUTPUT_CSV)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    scrape_netimoveis(args.output)
