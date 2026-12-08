from pathlib import Path
from playwright.sync_api import sync_playwright
import random
import time
import re

BASE_URL = "https://www.olx.com.br/imoveis/aluguel/estado-es"
AD_SELECTOR = "a.olx-adcard__link"
LINKS_FILE = "ads_links.txt"
START_PAGE = 1

def extract_total_results(text: str) -> int:
    match = re.search(r"de\s+([\d.]+)\s+resultados", text, re.IGNORECASE)
    return int(match.group(1).replace(".", ""))

links = set()

if Path(LINKS_FILE).exists():
    with open(LINKS_FILE, encoding="utf-8") as f:
        links = {line.strip() for line in f if line.strip()}

print(f"Já existem {len(links)} links salvos.")

with sync_playwright() as p:

    browser = p.chromium.launch(
        headless=False,
    )

    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
    )

    page = context.new_page()

    print("Abrindo primeira página...")

    page.goto(BASE_URL)

    page.wait_for_selector("div[class^='TotalOfAds_titleContainer'] > p")

    total_text = page.locator(
        "div[class^='TotalOfAds_titleContainer'] > p"
    ).inner_text()

    total_results = extract_total_results(total_text)

    print(total_results)

    page_number = START_PAGE

    while len(links) < total_results:

        url = f"{BASE_URL}?o={page_number}"

        print(f"\nPágina {page_number}")

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)

        except Exception as e:
            print(e)
            break

        if "Attention Required" in page.title():
            print("Cloudflare detectado.")
            break

        try:
            page.wait_for_selector(
                AD_SELECTOR,
                timeout=15000,
            )
        except:
            print("Nenhum anúncio encontrado.")
            break

        ads = page.locator(AD_SELECTOR)

        novos = 0

        for i in range(ads.count()):
            href = ads.nth(i).get_attribute("href")

            if href and href not in links:
                links.add(href)
                novos += 1

        with open(LINKS_FILE, "w", encoding="utf-8") as f:
            for link in sorted(links):
                f.write(link + "\n")

        print(f"Novos: {novos}")
        print(f"Total: {len(links)}")

        page_number += 1

        time.sleep(random.uniform(2.5, 5.5))

    context.close()
    browser.close()