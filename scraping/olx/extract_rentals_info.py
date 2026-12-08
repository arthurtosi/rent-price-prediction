from playwright.sync_api import sync_playwright
from pathlib import Path
import re
from typing import Optional
import time
import random
import json

def create_stealth_browser():
    """Create a browser with stealth configurations"""
    playwright = sync_playwright().start()
    
    browser = playwright.chromium.launch(
        headless=False,
        args=[
            '--disable-blink-features=AutomationControlled',
            '--disable-dev-shm-usage',
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-web-security',
            '--disable-features=IsolateOrigins,site-per-process',
            '--disable-site-isolation-trials',
            '--disable-features=BlockInsecurePrivateNetworkRequests',
            '--disable-features=OutOfBlinkCors',
            '--window-size=1920,1080'
        ]
    )
    
    context = browser.new_context(
        viewport={'width': 1920, 'height': 1080},
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        locale='pt-BR',
        timezone_id='America/Sao_Paulo',
        extra_http_headers={
            'Accept-Language': 'pt-BR,pt;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
        }
    )
    
    page = context.new_page()
    
    # Remove webdriver property
    page.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
        
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });
        
        Object.defineProperty(navigator, 'languages', {
            get: () => ['pt-BR', 'pt', 'en']
        });
        
        // Override the permissions query
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
        
        // Override chrome property
        window.chrome = {
            runtime: {}
        };
    """)
    
    return page, browser, playwright

def random_delay(min_seconds=2, max_seconds=5):
    """Add random delay between actions"""
    time.sleep(random.uniform(min_seconds, max_seconds))

def human_like_scroll(page):
    """Simulate human-like scrolling - FIXED VERSION"""
    # Scroll down gradually
    for _ in range(random.randint(3, 6)):
        # Both delta_x and delta_y are required
        page.mouse.wheel(
            delta_x=0,  # No horizontal scroll
            delta_y=random.randint(100, 400)  # Vertical scroll
        )
        time.sleep(random.uniform(0.3, 0.8))
    
    # Sometimes scroll up a bit (like a human would)
    if random.random() < 0.3:
        page.mouse.wheel(
            delta_x=0,
            delta_y=random.randint(-100, -50)  # Scroll up a bit
        )
        time.sleep(random.uniform(0.2, 0.5))
    
    # Final scroll to bottom
    page.mouse.wheel(
        delta_x=0,
        delta_y=500
    )
    time.sleep(random.uniform(0.5, 1.0))

def extract_number(text: str) -> Optional[float]:
    if not text:
        return None
    match = re.search(r"\d[\d.]*(?:,\d+)?", text)
    if not match:
        return None

    number = match.group()
    number = number.replace(".", "")  # Remove thousands separators
    number = number.replace(",", ".")  # Convert decimal separator

    return float(number)

def extract_int(text: str) -> Optional[int]:
    number = extract_number(text)
    return int(number) if number is not None else None

def get_detail(details_div, page, label: str) -> Optional[str]:
    """Returns the value associated with a detail label (e.g. 'Área útil')."""
    try:
        container = details_div.locator("div").filter(
            has=page.locator("span", has_text=label)
        ).first

        if container.count() == 0:
            return None

        spans = container.locator("span")

        if spans.count() < 2:
            return None

        value = spans.nth(1).text_content()

        return value.strip() if value else None
    except Exception:
        return None

def get_links_from_file():
    LINKS_FILE = Path("ads_links.txt")
    if not LINKS_FILE.exists():
        raise FileNotFoundError(f"Arquivo {LINKS_FILE} não encontrado")

    with open(LINKS_FILE, encoding="utf-8") as f:
        links = [line.strip() for line in f if line.strip()]

    print(f"{len(links)} links de anúncios encontrados em {LINKS_FILE}")
    return links

def scrape_olx():
    links = get_links_from_file()
    rentals_info = []
    failed_links = []

    page, browser, playwright = create_stealth_browser()

    try:
        for idx, link in enumerate(links):
            try:
                info = {"link": link}

                print(f"\nScraping {idx+1}/{len(links)}: {link}")
                
                # Visit the page
                page.goto(link, wait_until="domcontentloaded")
                
                # Wait for content to load
                random_delay(2, 4)
                
                # Human-like scrolling
                human_like_scroll(page)
                
                # Try to find and accept cookies if present
                try:
                    cookie_button = page.locator("button:has-text('Aceitar')")
                    if cookie_button.count() > 0:
                        cookie_button.first.click()
                        print("Accepted cookies")
                        random_delay(1, 2)
                except:
                    pass

                # Prices
                try:
                    # Wait for price elements
                    price_divs = page.locator(
                        "div.flex.flex-row.justify-between.items-center.pb-1-5"
                    )
                    
                    # Wait for at least one element
                    if price_divs.count() > 0:
                        for i in range(price_divs.count()):
                            try:
                                text = (price_divs.nth(i).text_content() or "").lower()

                                if "aluguel" in text:
                                    info["rental_price"] = extract_number(text)
                                elif "condomínio" in text or "condominio" in text:
                                    info["condo_price"] = extract_number(text)
                                elif "iptu" in text:
                                    info["iptu_price"] = extract_number(text)
                            except Exception as e:
                                print(f"Error extracting price: {e}")
                                continue
                except Exception as e:
                    print(f"Error finding price elements: {e}")
                    info["rental_price"] = None
                    info["condo_price"] = None
                    info["iptu_price"] = None

                # CEP
                try:
                    location_text = page.locator("#location").text_content() or ""

                    if "ES," in location_text:
                        cep_text = location_text.split("ES,", 1)[1].strip()
                        cep = extract_number(cep_text)
                        info["cep"] = int(cep) if cep is not None else None
                    else:
                        info["cep"] = None
                except Exception as e:
                    print(f"Error extracting CEP: {e}")
                    info["cep"] = None

                # Property details
                try:
                    # Wait for details section
                    details_div = page.locator("#details")
                    details_div.first.wait_for(timeout=10000)
                except Exception as e:
                    print(f"Details not found for {link}: {e}")
                    # Try alternative selector
                    try:
                        details_div = page.locator("[data-ds-component='DS-Container']")
                        if details_div.count() == 0:
                            print("No details found")
                            continue
                    except:
                        continue

                details = {}
                containers = details_div.locator("[data-ds-component='DS-Container']")
                for i in range(containers.count()):
                    try:
                        content = containers.nth(i).locator("div.ad__sc-2h9gkk-1")
                        children = content.locator(":scope > *")

                        if children.count() < 2:
                            continue
                        label = (children.nth(0).text_content() or "").strip()
                        value = (children.nth(1).text_content() or "").strip()
                        details[label] = value
                    except Exception as e:
                        continue

                info["area"] = extract_int(details.get("Área útil", ""))
                info["bedrooms"] = extract_int(details.get("Quartos", ""))
                info["garage_spaces"] = extract_int(details.get("Vagas na garagem", ""))
                info["bathrooms"] = extract_int(details.get("Banheiros", ""))

                # Badges
                try:
                    badges = page.locator(
                        "span.olx-badge.olx-badge--info.olx-badge--medium.olx-badge--rectangle"
                    )
                    if badges.count() > 0:
                        info["details"] = '-'.join(badges.all_text_contents())
                    else:
                        info["details"] = ""
                except Exception as e:
                    info["details"] = ""

                rentals_info.append(info)
                print(f"✓ Successfully scraped {link}")
                print(f"  - Rental: {info.get('rental_price', 'N/A')}")
                print(f"  - Area: {info.get('area', 'N/A')}")
                print(f"  - Bedrooms: {info.get('bedrooms', 'N/A')}")

                # Random delay between requests
                random_delay(5, 10)

            except Exception as e:
                print(f"✗ Failed to scrape {link}: {str(e)}")
                failed_links.append(link)
                # Add longer delay after failure
                time.sleep(10)
                continue

    except Exception as e:
        print(f"Error during scraping: {e}")
    finally:
        browser.close()
        playwright.stop()

    print(f"\n{'='*50}")
    print(f"✓ Successfully scraped {len(rentals_info)} listings")
    if failed_links:
        print(f"✗ Failed to scrape {len(failed_links)} listings")
        print("Failed links:", failed_links)
    print(f"{'='*50}")

    return rentals_info

if __name__ == "__main__":
    try:
        result = scrape_olx()
        print(f"\nTotal listings scraped: {len(result)}")
        
        # Save results to file
        with open("rentals_info.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("✓ Results saved to rentals_info.json")
        
        # Also save as CSV for easier viewing
        import csv
        if result:
            with open("rentals_info.csv", "w", encoding="utf-8", newline='') as f:
                fieldnames = ['link', 'rental_price', 'condo_price', 'iptu_price', 
                            'cep', 'area', 'bedrooms', 'garage_spaces', 'bathrooms', 'details']
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for item in result:
                    # Ensure all fields exist
                    for field in fieldnames:
                        if field not in item:
                            item[field] = None
                    writer.writerow(item)
            print("✓ Results saved to rentals_info.csv")
    except Exception as e:
        print(f"Error: {e}")