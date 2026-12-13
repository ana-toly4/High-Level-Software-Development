import json
import os
import re
import time
from datetime import datetime
import requests
import socket
import requests
import urllib3.util.connection as urllib3_cn
import subprocess
from bs4 import BeautifulSoup

urllib3_cn.allowed_gai_family = lambda: socket.AF_INET
from bs4 import BeautifulSoup

# ==================== НАЛАШТУВАННЯ ПОШУКУ ====================
BRAND = "toyota"              # Марка авто в URL AutoRia (наприклад: "toyota", "volkswagen")
MAX_MILEAGE_THOUSAND = 300 # Максимальний пробіг, тис. км
ALLOWED_GEARBOXES = ["Механіка"]  # Бажані типи КПП (залиште [], щоб брати всі)
TARGET_CITY = ""          # Місто пошуку (залиште "", щоб не фільтрувати за містом)
MAX_PRICE_USD = 30000         # Максимальна ціна в USD
MAX_PAGES_TO_SCAN = 10         # Скільки перших сторінок перевіряти за один запуск

# ==================== НАЛАШТУВАННЯ TELEGRAM ====================
TELEGRAM_BOT_TOKEN = "YOUR_BOT_TOKEN"
TELEGRAM_CHAT_ID = "YOUR_CHAT_ID"
SEEN_ADS_FILE = "seen_ads.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7",
}


def load_seen_ads() -> set:
    """Завантажує ID вже надісланих оголошень, щоб уникнути дублів."""
    if os.path.exists(SEEN_ADS_FILE):
        with open(SEEN_ADS_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_seen_ads(seen_ids: set) -> None:
    """Зберігає оновлений список ID переглянутих оголошень."""
    with open(SEEN_ADS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_ids), f, ensure_ascii=False, indent=2)




def send_to_telegram(message: str) -> bool:
    """Надсилає повідомлення в Telegram через системний curl.exe по IPv4."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    cmd = [
        "curl.exe", "-4", "-s", "-X", "POST", url,
        "-d", f"chat_id={TELEGRAM_CHAT_ID}",
        "-d", "parse_mode=HTML",
        "-d", "disable_web_page_preview=true",
        "--data-urlencode", f"text={message}",
    ]
    try:
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", timeout=25
        )
        if res.returncode == 0 and '"ok":true' in res.stdout:
            return True
        print(f"Помилка Telegram/curl: {res.stdout} {res.stderr}")
    except Exception as e:
        print(f"Помилка запуску curl: {e}")
    return False


def get_num_pages(soup: BeautifulSoup) -> int:
    """Визначає кількість доступних сторінок за посиланнями a.page-link."""
    page_links = soup.select("a.page-link")
    pages = []
    for link in page_links:
        href = link.get("href", "")
        match = re.search(r"[?&]page=(\d+)", href)
        if match:
            pages.append(int(match.group(1)))
        else:
            text = link.get_text(strip=True)
            if text.isdigit():
                pages.append(int(text))
    return max(pages) if pages else 1


def parse_car_card(card: BeautifulSoup) -> dict | None:
    """Витягує параметри одного автомобіля з картки a.product-card."""
    ad_id = card.get("data-car-id") or card.get("id")
    if not ad_id:
        return None

    # Посилання на оголошення
    href = card.get("href", "")
    link = f"https://auto.ria.com{href}" if href.startswith("/") else href

    # Назва моделі та рік випуску
    title_tag = card.select_one("div.titleS")
    if not title_tag:
        return None
    full_title = " ".join(title_tag.get_text(strip=True).split())

    year_match = re.search(r"\b(19\d{2}|20\d{2})\b$", full_title)
    year = year_match.group(1) if year_match else "Не вказано"

    # Ціна в USD та UAH
    usd_tag = card.select_one("span.titleM.c-green")
    price_usd_text = usd_tag.get_text(strip=True) if usd_tag else ""
    price_usd_digits = re.sub(r"\D", "", price_usd_text)
    price_usd = int(price_usd_digits) if price_usd_digits else None

    uah_tag = usd_tag.find_next_sibling("span", class_="body") if usd_tag else None
    price_uah_text = (
        uah_tag.get_text(strip=True).lstrip("·").strip()
        if uah_tag
        else "Не вказано"
    )

    # Характеристики з блоку div.grid-wrapper (пробіг, КПП, пальне, місто)
    mileage_text = "Не вказано"
    mileage_thousand = None
    gearbox = "Не вказано"
    fuel = "Не вказано"
    location = "Не вказано"

    spec_spans = card.select("div.grid-wrapper span.body")
    gearbox_keywords = ("Автомат", "Ручна", "Механіка", "Робот", "Варіатор", "Типтронік")
    fuel_keywords = ("Бензин", "Дизель", "Газ", "Електро", "Гібрид")

    for span in spec_spans:
        text = " ".join(span.get_text(strip=True).split())
        if "тис. км" in text or "без пробігу" in text.lower():
            mileage_text = text
            if "без пробігу" in text.lower():
                mileage_thousand = 0
            else:
                m = re.search(r"(\d+)", text)
                mileage_thousand = int(m.group(1)) if m else None
        elif any(k.lower() in text.lower() for k in gearbox_keywords):
            gearbox = text
        elif any(k.lower() in text.lower() for k in fuel_keywords):
            fuel = text
        else:
            location = text

    if location == "Не вказано" and len(spec_spans) >= 4:
        location = " ".join(spec_spans[-1].get_text(strip=True).split())

    # Час публікації оголошення
    pub_time = "Не вказано"
    for f_span in card.select("span.footnote.c-contrastSecondary"):
        t = " ".join(f_span.get_text(strip=True).split())
        if t and t != "Переглянуто":
            pub_time = t
            break

    return {
        "id": str(ad_id),
        "title": full_title,
        "year": year,
        "mileage_text": mileage_text,
        "mileage_thousand": mileage_thousand,
        "gearbox": gearbox,
        "fuel": fuel,
        "location": location,
        "price_usd": price_usd,
        "price_uah_text": price_uah_text,
        "time": pub_time,
        "link": link,
    }


def matches_filters(car: dict) -> bool:
    """Перевіряє, чи відповідає авто заданим критеріям фільтрації."""
    if MAX_PRICE_USD is not None:
        if car["price_usd"] is None or car["price_usd"] > MAX_PRICE_USD:
            return False

    if MAX_MILEAGE_THOUSAND is not None:
        if car["mileage_thousand"] is None or car["mileage_thousand"] > MAX_MILEAGE_THOUSAND:
            return False

    if ALLOWED_GEARBOXES:
        if not any(g.lower() in car["gearbox"].lower() for g in ALLOWED_GEARBOXES):
            return False

    if TARGET_CITY:
        if TARGET_CITY.lower() not in car["location"].lower():
            return False

    return True


def main():
    base_url = f"https://auto.ria.com/uk/car/{BRAND}/"
    seen_ads = load_seen_ads()
    matched_cars = []

    print(f"Запуск пошуку для марки '{BRAND}'...")
    try:
        first_resp = requests.get(base_url, headers=HEADERS, timeout=15)
        first_resp.raise_for_status()
    except requests.RequestException as e:
        print(f"Не вдалося завантажити стартову сторінку: {e}")
        return

    first_soup = BeautifulSoup(first_resp.text, "html.parser")
    total_pages = get_num_pages(first_soup)
    pages_to_scan = min(total_pages, MAX_PAGES_TO_SCAN)
    print(f"Виявлено сторінок пагінації: {total_pages}. Перевіряємо перші {pages_to_scan}...")

    for page in range(1, pages_to_scan + 1):
        if page == 1:
            soup = first_soup
        else:
            page_url = f"{base_url}?page={page}"
            try:
                resp = requests.get(page_url, headers=HEADERS, timeout=15)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
            except requests.RequestException as e:
                print(f"Помилка завантаження сторінки {page}: {e}")
                continue

        cards = soup.find_all("a", class_="product-card", attrs={"data-car-id": True})
        print(f"Сторінка {page}: знайдено {len(cards)} оголошень.")

        for card in cards:
            car = parse_car_card(card)
            if not car or car["id"] in seen_ads:
                continue

            if matches_filters(car):
                matched_cars.append(car)
                seen_ads.add(car["id"])

        time.sleep(1.0)

    print(f"\nНових автомобілів за заданими параметрами: {len(matched_cars)}")

    if matched_cars:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        header = f"<b>Знайдені автомобілі {now_str}:</b>\n\n"
        blocks = []

        for car in matched_cars[:10]:
            block = (
                f"<b>{car['title']}</b>\n"
                f"Year: {car['year']}\n"
                f"Mileage: {car['mileage_text']}\n"
                f"Transmission: {car['gearbox']}\n"
                f"Fuel: {car['fuel']}\n"
                f"Location: {car['location']}\n"
                f"<a href=\"{car['link']}\">Переглянути оголошення</a>\n"
                f"Time: {car['time']}\n"
                f"Price: {car['price_usd']} $ ({car['price_uah_text']})"
            )
            blocks.append(block)

        full_message = header + "\n\n".join(blocks)
        print(full_message)

        if "ВСТАВТЕ_" not in TELEGRAM_BOT_TOKEN and "ВСТАВТЕ_" not in TELEGRAM_CHAT_ID:
            if send_to_telegram(full_message):
                print("Повідомлення успішно надіслано у Telegram!")
                save_seen_ads(seen_ads)
        else:
            print("Токен або Chat ID не вказано — результат виведено лише в консоль.")
            save_seen_ads(seen_ads)


if __name__ == "__main__":
    main()
