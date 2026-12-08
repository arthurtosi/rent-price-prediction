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


BASE_URL = (
    "https://www.vivareal.com.br/aluguel/espirito-santo/apartamento_residencial/"
    "?onde=%2CEsp%C3%ADrito+Santo%2C%2C%2C%2C%2C%2Cstate%2CBR%3EEspirito+Santo%2C"
    "%2C%2C&tipos=apartamento_residencial%2Ccasa_residencial%2Ccondominio_residencial"
    "%2Ccobertura_residencial%2Cflat_residencial%2Ckitnet_residencial%2Csobrado_residencial%2Cedificio-residencial_comercial"
)

MAX_LOAD_ATTEMPTS = 3


def build_page_url(base_url, page_number):
    """Monta a URL de uma pagina de resultados da VivaReal.
    """
    if page_number <= 1:
        return base_url

    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}pagina={page_number}"


def extract_raw_page_data(page):
    """Executa JavaScript no navegador e retorna os dados brutos da pagina atual.

    A VivaReal coloca os anuncios em JSON-LD dentro de tags
    `script[type="application/ld+json"]`. Esse formato e mais estavel do que
    depender de nomes de classes CSS. Ainda assim, tambem lemos o texto dos
    cards para capturar IPTU/condominio quando esses valores nao aparecem no JSON.
    """
    return page.evaluate(
        """
        () => {
            // Este codigo roda no navegador, nao no Python.
            // Ele enxerga o HTML da pagina atraves do objeto `document`.

            const parseId = (url) => {
                // As URLs dos anuncios tem um trecho como `id-2894907216`.
                // Esse id e usado depois para juntar JSON-LD e card HTML.
                const match = String(url || '').match(/id-(\\d+)/);
                return match ? match[1] : null;
            };

            // JSON-LD sao blocos de JSON dentro de tags <script>.
            // Eles existem para SEO/dados estruturados, mas tambem sao uteis
            // para scraping porque ja trazem os anuncios em formato organizado.
            const jsons = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
                .map((script) => {
                    try {
                        return JSON.parse(script.textContent || 'null');
                    } catch {
                        return null;
                    }
                });

            // O bloco que interessa e o ItemList, porque ele contem a lista de
            // imoveis daquela pagina de resultados.
            const itemList = jsons.find((item) => item && item['@type'] === 'ItemList');
            const items = (itemList && itemList.itemListElement ? itemList.itemListElement : [])
                .map((entry) => entry.item || entry)
                .filter(Boolean);

            // Nem todo dado que queremos vem no JSON-LD. IPTU, por exemplo,
            // costuma aparecer no texto visual do card. Por isso coletamos
            // tambem o texto dos links de anuncio.
            const cards = Array.from(document.querySelectorAll('a[href*="/imovel/"]'))
                .map((anchor) => ({
                    listing_id: parseId(anchor.href),
                    href: anchor.href,
                    text: (anchor.innerText || anchor.textContent || '').replace(/\\s+/g, ' ').trim(),
                }))
                .filter((card) => card.listing_id);

            return {
                h1: document.querySelector('h1') ? document.querySelector('h1').innerText : null,
                items,
                cards,
            };
        }
        """
    )


def additional_property_value(offer, property_name):
    """Busca um campo extra dentro de `offers.additionalProperty` do JSON-LD.

    No JSON-LD da VivaReal, o aluguel fica em `offers.price`. Ja o condominio
    costuma vir dentro de `offers.additionalProperty`, com um nome parecido com
    "Condominium Fee". Esta funcao percorre esses extras e devolve o valor do
    campo que tiver o nome desejado.
    """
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
    """Extrai o preco do aluguel a partir dos formatos usados no JSON-LD.

    Normalmente o preco vem em `offer["price"]`. Em alguns JSON-LD, ele pode vir
    dentro de `potentialAction.priceSpecification.price`. A funcao tenta o caso
    simples primeiro e so depois tenta o segundo formato.
    """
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
    """Converte um anuncio bruto da VivaReal para uma linha padronizada do CSV.

    `item` vem do JSON-LD e contem os dados mais estruturados: preco, area,
    quartos, cidade, descricao, comodidades etc.

    `card` vem do HTML visual da listagem. Usamos ele como complemento para
    campos que aparecem no card mas nem sempre aparecem no JSON-LD, como IPTU.

    O retorno e um dicionario Python. Cada chave desse dicionario vira uma
    coluna no CSV final.
    """
    offer = item.get("offers") if isinstance(item.get("offers"), dict) else {}
    url = offer.get("url") or item.get("url") or ""
    listing_id = parse_listing_id(url) or parse_listing_id(card.get("href"))
    title = clean_text(item.get("name"))
    address = item.get("address") if isinstance(item.get("address"), dict) else {}
    floor_size = item.get("floorSize") if isinstance(item.get("floorSize"), dict) else {}
    amenities = normalize_amenities(item.get("amenityFeature"))
    flags = amenity_flags(amenities)
    card_text = card.get("text") or ""

    # Este dicionario e a "linha" final do dataset antes de escrever no CSV.
    row = {
        "source": "vivareal",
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
        # Plano B: se o condominio nao veio no JSON-LD, tentamos ler do texto
        # do card, que normalmente aparece como "Cond. R$ 407".
        row["condo_fee"] = parse_money_after(card_text, r"Cond\.")

    # Adiciona has_pool, has_elevator, has_balcony etc.
    row.update(flags)
    return row


def load_page_data(browser, url):
    """Abre uma pagina da VivaReal e extrai os anuncios brutos."""
    for attempt in range(1, MAX_LOAD_ATTEMPTS + 1):
        page = browser.new_page()

        try:
            # Abre a URL e espera o HTML inicial carregar.
            page.goto(url, wait_until="domcontentloaded", timeout=60000)

            # "attached": ela precisa existir no DOM, nao aparecer visualmente.
            page.wait_for_selector('script[type="application/ld+json"]', state="attached", timeout=20000)

            # Pequena espera para dar tempo de a pagina terminar de montar
            page.wait_for_timeout(1000)

            raw_data = extract_raw_page_data(page)
            return raw_data.get("items", []), raw_data.get("cards", [])

        except PlaywrightTimeoutError:
            # Timeout pode ser pagina lenta, fim da paginacao ou bloqueio.
            title = page.title()
            try:
                body_text = page.locator("body").inner_text(timeout=5000)
            except PlaywrightTimeoutError:
                body_text = ""

            blocked = "cloudflare" in title.casefold() or "blocked" in body_text.casefold()
            if blocked:
                raise RuntimeError("A VivaReal bloqueou o navegador. Tente rodar novamente com --headed.") from None

            if attempt < MAX_LOAD_ATTEMPTS:
                print(f"  Timeout ao carregar a pagina. Tentando de novo ({attempt + 1}/{MAX_LOAD_ATTEMPTS})...")
            else:
                print("  Nao encontrei JSON-LD de anuncios depois de varias tentativas.")

        finally:
            page.close()

    return [], []


def scrape_vivareal(output, base_url, delay, headed):
    """Percorre a paginacao da VivaReal ate nao encontrar mais anuncios.

    `rows_by_id` e um dicionario usado para evitar anuncios duplicados. A chave
    e o `listing_id`. Se o mesmo anuncio aparecer duas vezes, a linha mais
    recente substitui a anterior.
    """
    rows_by_id = {}
    captured_at = datetime.now().isoformat(timespec="seconds")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)

        page_number = 1
        while True:
            url = build_page_url(base_url, page_number)
            print(f"Coletando pagina {page_number}: {url}")

            items, cards = load_page_data(browser, url)

            if not items:
                print("Nenhum imovel encontrado. Encerrando.")
                break

            cards_by_id = {card["listing_id"]: card for card in cards}
            page_rows = []
            for item in items:
                # O JSON-LD e o card HTML descrevem o mesmo anuncio. O id na URL
                # permite cruzar as duas fontes sem depender da posicao na pagina.
                offer = item.get("offers") if isinstance(item.get("offers"), dict) else {}
                listing_id = parse_listing_id(offer.get("url") or item.get("url") or "")
                card = cards_by_id.get(listing_id, {})
                row = normalize_item(item, card, page_number, captured_at)
                if row["listing_id"]:
                    rows_by_id[row["listing_id"]] = row
                    page_rows.append(row)

            print(f"  {len(page_rows)} imoveis extraidos")

            page_number += 1
            if delay > 0:
                time.sleep(delay)

        browser.close()

    rows = list(rows_by_id.values())
    write_csv(rows, output)
    print(f"Salvo: {output} ({len(rows)} imoveis)")


def parse_args():
    """Define os argumentos de linha de comando do scraper. """
    parser = argparse.ArgumentParser(description="Scraper simples da VivaReal para alugueis no ES.")
    parser.add_argument("--output", default="data/raw/vivareal.csv", help="Caminho do CSV de saida.")
    parser.add_argument("--url", default=BASE_URL, help="URL da primeira pagina da busca na VivaReal.")
    parser.add_argument("--delay", type=float, default=1.0, help="Espera em segundos entre paginas.")
    parser.add_argument("--headed", dest="headed", action="store_true", help="Abre o navegador visivel.")
    parser.add_argument("--headless", dest="headed", action="store_false", help="Tenta rodar sem janela.")
    parser.set_defaults(headed=True)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    scrape_vivareal(
        output=args.output,
        base_url=args.url,
        delay=args.delay,
        headed=args.headed,
    )
