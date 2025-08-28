import requests
from bs4 import BeautifulSoup

SCRAPERAPI_KEY = "e6d094304b826345a9973346f0531931"  # Replace with your actual key
SCRAPERAPI_URL = "https://api.scraperapi.com"

def get_amazon_product_url(product_name):
    search_url = f"https://www.amazon.in/s?k={product_name.replace(' ', '+')}"
    params = {
        "api_key": SCRAPERAPI_KEY,
        "url": search_url
    }

    try:
        res = requests.get(SCRAPERAPI_URL, params=params, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        first_result = soup.select_one("a.a-link-normal.s-no-outline")
        if first_result:
            product_url = "https://www.amazon.in" + first_result["href"]
            return product_url
        else:
            print("No product found.")
            return None
    except Exception as e:
        print("Error in product search:", e)
        return None

def clean_review_text(raw_review):
    # Remove "Read more" and unnecessary whitespace
    return raw_review.replace("Read more", "").strip()

def scrape_amazon_reviews_by_product_name(product_name, num_reviews=5):
    product_url = get_amazon_product_url(product_name)
    if not product_url:
        return []

    print("🔗 Product URL:", product_url)

    params = {
        "api_key": SCRAPERAPI_KEY,
        "url": product_url,
        "render": "true"
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }

    try:
        res = requests.get(SCRAPERAPI_URL, params=params, headers=headers, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        review_spans = soup.select('[data-hook="review-body"]')[:num_reviews]

        reviews = [clean_review_text(span.get_text(strip=True)) for span in review_spans]
        return reviews

    except Exception as e:
        print("Error scraping reviews:", e)
        return []

# 🔍 Example
if __name__ == "__main__":
    product = "Samsung Galaxy M13"
    reviews = scrape_amazon_reviews_by_product_name(product, num_reviews=5)
    for i, review in enumerate(reviews, 1):
        print(f"{i}. {review}")
