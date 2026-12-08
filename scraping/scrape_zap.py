
import argparse
import time
from datetime import datetime

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from scraping.common import (
    amenity_flags,
    clean_text,
    normalize_amenities,
    parse_listing_id,
    parse_money,
    parse_money_after,
    parse_neighborhood,
    parse_number,
    parse_parking_spaces,
    write_csv,
)


# URLs copiadas manualmente do ZAP para as cidades da Regiao Metropolitana da
# Grande Vitoria. O site nao parece oferecer uma busca estadual boa para esse
# caso, entao a forma mais simples e rodar uma busca por cidade.
ZAP_CITY_URLS = {
    "vitoria": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+vitoria/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CVit%C3%B3ria%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3EVitoria%2C-20.319664%2C-40.338475%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "serra": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+serra/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CSerra%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3ESerra%2C-20.127987%2C-40.308105%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "viana": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+viana/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CViana%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3EViana%2C-20.366867%2C-40.421581%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "vila_velha": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+vila-velha/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CVila+Velha%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3EVila+Velha%2C-20.347782%2C-40.294918%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "cariacica": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+cariacica/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CCariacica%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3ECariacica%2C-20.264292%2C-40.420343%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "guarapari": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+guarapari/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CGuarapari%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3EGuarapari%2C-20.673893%2C-40.499984%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
    "fundao": (
        "https://www.zapimoveis.com.br/aluguel/apartamentos/es+fundao/"
        "?onde=%2CEsp%C3%ADrito+Santo%2CFund%C3%A3o%2C%2C%2C%2C%2Ccity%2CBR%3EEspirito+Santo%3ENULL%3EFundao%2C-19.933243%2C-40.406666%2C"
        "&tipos=apartamento_residencial%2Ckitnet_residencial%2Ccasa_residencial%2Ccondominio_residencial"
        "%2Ccobertura_residencial%2Cflat_residencial%2Cloft_residencial%2Csobrado_residencial"
        "%2Cstudio_residencial%2Ccasa-vila_residencial"
    ),
}

MAX_LOAD_ATTEMPTS = 3


def build_page_url(base_url, page_number):
    """Monta a URL da pagina N.

    Assim como na VivaReal, a pagina 1 usa a URL normal. Da pagina 2 em diante,
    o ZAP usa o parametro `pagina=N`.
    """
    if page_number <= 1:
        return base_url

    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}pagina={page_number}"


def extract_raw_page_data(page):
    """Le JSON-LD e cards da pagina aberta no navegador."""
    return page.evaluate(
        """
        () => {
            const parseId = (url) => {
                const match = String(url || '').match(/id-(\\d+)/);
                return match ? match[1] : null;
            };

            const jsons = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
                .map((script) => {
                    try {
                        return JSON.parse(script.textContent || 'null');
                    } catch {
                        return null;
                    }
                });

            const itemList = jsons.find((item) => item && item['@type'] === 'ItemList');
            const items = (itemList && itemList.itemListElement ? itemList.itemListElement : [])
                .map((entry) => entry.item || entry)
                .filter(Boolean);

            const cards = Array.from(document.querySelectorAll('a[href*="/imovel/"]'))
                .map((anchor) => ({
                    listing_id: parseId(anchor.href),
                    href: anchor.href,
                    text: (anchor.innerText || anchor.textContent || '').replace(/\\s+/g, ' ').trim(),
                }))
                .filter((card) => card.listing_id);

            return { items, cards };
        }
        """
    )


def additional_property_value(offer, property_name):
    """Busca um valor dentro de `offers.additionalProperty`."""
    properties = offer.get("additionalProperty") if isinstance(offer, dict) else None
    if not properties:
        return None
    if isinstance(properties, dict):
        properties = [properties]

    for item in properties:
        name = clean_text(item.get("name")) or ""
        if property_name.casefold() in name.casefold():
            return item.get("value")
    return None


def get_offer_price(offer):
    """Extrai o preco do aluguel do JSON-LD."""
    if not isinstance(offer, dict):
        return None

    direct_price = parse_money(offer.get("price"))
    if direct_price is not None:
        return direct_price

    potential_action = offer.get("potentialAction")
    if not isinstance(potential_action, dict):
        return None

    price_spec = potential_action.get("priceSpecification")
    if not isinstance(price_spec, dict):
        return None

    return parse_money(price_spec.get("price"))


def normalize_item(item, card, page_number, captured_at):
    """Converte um anuncio bruto do ZAP para uma linha padronizada do CSV."""
    offer = item.get("offers") if isinstance(item.get("offers"), dict) else {}
    url = offer.get("url") or item.get("url") or ""
    listing_id = parse_listing_id(url) or parse_listing_id(card.get("href"))
    title = clean_text(item.get("name"))
    address = item.get("address") if isinstance(item.get("address"), dict) else {}
    floor_size = item.get("floorSize") if isinstance(item.get("floorSize"), dict) else {}
    amenities = normalize_amenities(item.get("amenityFeature"))
    flags = amenity_flags(amenities)
    card_text = card.get("text") or ""

    row = {
        "source": "zap",
        "listing_id": listing_id,
        "url": url,
        "property_type": item.get("@type"),
        "state": address.get("addressRegion"),
        "city": address.get("addressLocality"),
        "neighborhood": parse_neighborhood(title),
        "street": clean_text(address.get("streetAddress")),
        "rent_price": get_offer_price(offer),
        "condo_fee": parse_money(additional_property_value(offer, "Condominium Fee")),
        "iptu": parse_money_after(card_text, "IPTU"),
        "area_m2": parse_number(floor_size.get("value")),
        "bedrooms": parse_number(item.get("numberOfBedrooms")),
        "bathrooms": parse_number(item.get("numberOfBathroomsTotal")),
        "rooms": parse_number(item.get("numberOfRooms")),
        "parking_spaces": parse_parking_spaces(title),
        "pets_allowed": item.get("petsAllowed"),
        "amenities_raw": "; ".join(amenities),
        "description": clean_text(item.get("description")),
        "page_number": page_number,
        "captured_at": captured_at,
    }

    if row["condo_fee"] is None:
        row["condo_fee"] = parse_money_after(card_text, r"Cond\.")

    row.update(flags)
    return row


def load_page_data(browser, url):
    """Abre uma pagina do ZAP e extrai os anuncios brutos."""
    for attempt in range(1, MAX_LOAD_ATTEMPTS + 1):
        page = browser.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_selector('script[type="application/ld+json"]', state="attached", timeout=20000)
            page.wait_for_timeout(1000)

            raw_data = extract_raw_page_data(page)
            return raw_data.get("items", []), raw_data.get("cards", [])

        except PlaywrightTimeoutError:
            title = page.title()
            try:
                body_text = page.locator("body").inner_text(timeout=5000)
            except PlaywrightTimeoutError:
                body_text = ""

            blocked = "cloudflare" in title.casefold() or "blocked" in body_text.casefold()
            if blocked:
                raise RuntimeError("O ZAP bloqueou o navegador. Tente rodar novamente com --headed.") from None

            if attempt < MAX_LOAD_ATTEMPTS:
                print(f"  Timeout ao carregar a pagina. Tentando de novo ({attempt + 1}/{MAX_LOAD_ATTEMPTS})...")
            else:
                print("  Nao encontrei JSON-LD de anuncios depois de varias tentativas.")

        finally:
            page.close()

    return [], []


def scrape_search(browser, search_name, base_url, delay, rows, captured_at):
    """Coleta todas as paginas de uma busca do ZAP.

    Uma "busca" aqui significa uma URL inicial, normalmente de uma cidade.
    A funcao recebe `rows` de fora para juntar varias cidades no mesmo CSV.
    A deduplicacao entre fontes fica para uma etapa posterior do projeto.
    """
    page_number = 1
    while True:
        url = build_page_url(base_url, page_number)
        print(f"Coletando {search_name}, pagina {page_number}: {url}")

        items, cards = load_page_data(browser, url)

        if not items:
            print(f"Nenhum imovel encontrado em {search_name}. Encerrando esta busca.")
            break

        cards_by_id = {card["listing_id"]: card for card in cards}
        page_rows = []

        for item in items:
            offer = item.get("offers") if isinstance(item.get("offers"), dict) else {}
            listing_id = parse_listing_id(offer.get("url") or item.get("url") or "")
            card = cards_by_id.get(listing_id, {})
            row = normalize_item(item, card, page_number, captured_at)

            if row["listing_id"]:
                rows.append(row)
                page_rows.append(row)

        print(f"  {len(page_rows)} imoveis extraidos")

        page_number += 1
        if delay > 0:
            time.sleep(delay)


def scrape_zap(output, searches, delay, headed):
    """Percorre uma ou mais buscas do ZAP e salva tudo em um CSV unico."""
    rows = []
    captured_at = datetime.now().isoformat(timespec="seconds")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)

        for search_name, base_url in searches:
            scrape_search(browser, search_name, base_url, delay, rows, captured_at)

        browser.close()

    write_csv(rows, output)
    print(f"Salvo: {output} ({len(rows)} imoveis)")


def parse_args():
    """Define os argumentos de linha de comando do scraper."""
    parser = argparse.ArgumentParser(description="Scraper simples do ZAP Imoveis para alugueis.")
    parser.add_argument("--output", default="data/raw/zap.csv", help="Caminho do CSV de saida.")
    parser.add_argument("--url", help="URL da primeira pagina de uma busca especifica no ZAP.")
    parser.add_argument("--city", choices=sorted(ZAP_CITY_URLS), help="Coleta apenas uma cidade cadastrada para teste.")
    parser.add_argument("--delay", type=float, default=1.0, help="Espera em segundos entre paginas.")
    parser.add_argument("--headed", dest="headed", action="store_true", help="Abre o navegador visivel.")
    parser.add_argument("--headless", dest="headed", action="store_false", help="Tenta rodar sem janela.")
    parser.set_defaults(headed=True)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    if args.city:
        selected_searches = [(args.city, ZAP_CITY_URLS[args.city])]
    elif args.url:
        selected_searches = [("url_informada", args.url)]
    else:
        selected_searches = list(ZAP_CITY_URLS.items())

    scrape_zap(
        output=args.output,
        searches=selected_searches,
        delay=args.delay,
        headed=args.headed,
    )
