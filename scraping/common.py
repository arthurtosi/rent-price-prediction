import csv
import re
from pathlib import Path

# Ordem fixa das colunas no CSV final. Isso facilita comparar coletas diferentes
# e carregar o arquivo depois no pandas sem depender da ordem dos dicionarios.
CSV_FIELDS = [
    "source",
    "listing_id",
    "url",
    "property_type",
    "state",
    "city",
    "neighborhood",
    "street",
    "rent_price",
    "condo_fee",
    "iptu",
    "area_m2",
    "bedrooms",
    "bathrooms",
    "rooms",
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
    "description",
    "page_number",
    "captured_at",
]


AMENITY_ALIASES = {
    "has_pool": {"pool", "piscina"},
    "has_elevator": {"elevator", "elevador"},
    "has_balcony": {"balcony", "varanda"},
    "has_gym": {"gym", "fitness room", "academia"},
    "has_party_hall": {"party hall", "salao de festas", "salão de festas"},
    "has_barbecue_grill": {"barbecue grill", "churrasqueira"},
    "has_furnished": {"furnished", "mobiliado"},
    "has_air_conditioning": {"air conditioning", "ar-condicionado", "ar condicionado"},
}


def clean_text(value):
    """Remove quebras de linha e espacos repetidos de textos vindos do site."""
    if value is None:
        return None
    return re.sub(r"\s+", " ", str(value)).strip()


def parse_listing_id(url):
    """Extrai o id numerico do anuncio a partir de URLs que contem `id-123`."""
    if not url:
        return None
    match = re.search(r"id-(\d+)", url)
    return match.group(1) if match else None


def parse_number(value):
    """Converte numeros em formatos de texto brasileiros para int ou float."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else float(value)

    text = str(value).strip().replace("\xa0", " ")
    if not text:
        return None

    match = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if not match:
        return None

    number = match.group(0).replace(".", "").replace(",", ".")
    parsed = float(number)
    return int(parsed) if parsed.is_integer() else parsed


def parse_money(value):
    """Converte valores monetarios do site para numero, tratando isento/vazio."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else float(value)

    text = str(value).strip().replace("\xa0", " ")
    lowered = text.casefold()
    if "nao informado" in lowered or "não informado" in lowered:
        return None
    if "isento" in lowered:
        return 0

    return parse_number(text)


def parse_money_after(text, label_pattern):
    """Procura um valor monetario depois de um rotulo, como `IPTU R$ 60`."""
    if not text:
        return None

    normalized = clean_text(text) or ""
    match = re.search(
        rf"{label_pattern}\s*(?:R\$\s*)?([\d.]+(?:,\d+)?|isento|não informado|nao informado)",
        normalized,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return parse_money(match.group(1))


def parse_neighborhood(title):
    """Tenta obter o bairro a partir do titulo do anuncio."""
    if not title:
        return None
    match = re.search(r"\bem\s+(.+?),\s*([^,]+)$", title, flags=re.IGNORECASE)
    if not match:
        return None
    return clean_text(match.group(1))


def parse_parking_spaces(title):
    """Extrai a quantidade de vagas quando ela aparece no titulo do anuncio."""
    if not title:
        return None

    lowered = title.casefold()
    if "sem vaga" in lowered or "sem garagem" in lowered:
        return 0

    match = re.search(r"(\d+)\s+vaga", title, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None


def normalize_amenities(raw_amenities):
    """Transforma a lista de comodidades do JSON-LD em uma lista simples de textos."""
    if not raw_amenities:
        return []

    values = []
    for item in raw_amenities:
        if isinstance(item, dict):
            value = item.get("value") or item.get("name")
        else:
            value = item
        value = clean_text(value)
        if value:
            values.append(value)
    return values


def amenity_flags(amenities):
    """Cria colunas booleanas simples para comodidades que interessam ao modelo."""
    normalized = {amenity.casefold() for amenity in amenities}
    return {
        field: int(bool(normalized & aliases))
        for field, aliases in AMENITY_ALIASES.items()
    }


def write_csv(rows, output_path):
    """Escreve as linhas coletadas no CSV final usando o schema definido acima."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in CSV_FIELDS})
