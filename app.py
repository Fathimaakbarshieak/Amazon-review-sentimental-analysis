import streamlit as st
from html import unescape
import re
import requests
from bs4 import BeautifulSoup
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
import io


# Your API key and endpoint
SCRAPERAPI_KEY = "3ecf29643789673ac2b881fcc284c4ea"
SCRAPERAPI_URL = "http://api.scraperapi.com"

from joblib import load

# Load model and vectorizer globally
model = load("sentiment_model1.pkl")
vectorizer = load("vectorizer1.pkl")


# --- Function to Search for Amazon URL from Product Name ---
# Replace your product URL fetch block with this:
# --- Instead of get_product_url_from_name ---
def search_amazon_for_product(product_name):
    search_url = f"https://www.amazon.in/s?k={product_name.replace(' ', '+')}"
    payload = {
        'api_key': SCRAPERAPI_KEY,
        'url': search_url
    }

    try:
        response = requests.get(SCRAPERAPI_URL, params=payload)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # ✅ Filter all links and find the first valid non-sponsored product
        link_tags = soup.select("a.a-link-normal.s-no-outline")
        for link_tag in link_tags:
            href = link_tag.get("href", "")
            if "/dp/" in href and not href.startswith("/sspa"):
                return "https://www.amazon.in" + href.split("?")[0]
        
        return None  # No valid product link found

    except Exception as e:
        st.error(f"❌ Error during product search: {e}")
        return None



# --- Extract Product Title from URL ---
def get_product_title_from_url(product_url):
    try:
        params = {"api_key": SCRAPERAPI_KEY, "url": product_url}
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(SCRAPERAPI_URL, params=params, headers=headers, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        title_tag = soup.select_one("#productTitle") or soup.select_one("h1 span")
        return title_tag.get_text(strip=True) if title_tag else None
    except Exception as e:
        st.error(f"❌ Could not fetch original title: {e}")
        return None


#recommend better 
def normalize_title(text):
    return re.sub(r'[^a-z0-9]', '', text.lower().strip())

def clean_amazon_url(url):
    return url.split("/ref=")[0].split("?")[0].strip()

from concurrent.futures import ThreadPoolExecutor
from html import unescape

def recommend_better_product(original_product_name, original_title=None, original_url=None):
    if not original_product_name:
        st.warning("⚠️ No product name provided for recommendation.")
        return []

    search_url = f"https://www.amazon.in/s?k={original_product_name.replace(' ', '+')}"
    params = {"api_key": SCRAPERAPI_KEY, "url": search_url}

    try:
        with st.spinner("🔄 Searching for better products..."):
            res = requests.get(SCRAPERAPI_URL, params=params, timeout=12)
            soup = BeautifulSoup(res.text, "html.parser")

            cards = soup.select('div.s-result-item[data-asin]')
            st.info(f"🔍 Found {len(cards)} product cards")

            original_title_norm = normalize_title(original_title) if original_title else ""

            def process_candidate(card):
                try:
                    title_tag = card.select_one("h2 span")
                    link_tag = card.select_one("a.a-link-normal.s-no-outline")
                    rating_tag = card.select_one("span.a-icon-alt")

                    if not (title_tag and link_tag and rating_tag):
                        return None

                    title = title_tag.get_text(strip=True)
                    url = "https://www.amazon.in" + link_tag["href"].split("?")[0]

                    # Exclude original product
                    if original_url and original_url.split("/ref=")[0] in url:
                        return None
                    if original_title and normalize_title(title) == original_title_norm:
                        return None

                    rating = float(rating_tag.text.split()[0])
                    if rating < 3.8:
                        st.info(f"⏩ Skipping '{title}' (Rating: {rating})")
                        return None

                    reviews = fetch_amazon_reviews(url)
                    clean_reviews = [
                        re.sub(r'<[^>]*>', '', unescape(r)).strip()
                        for r in reviews if not r.startswith(("⚠️", "❌")) and len(r.strip()) > 10
                    ]

                    if not clean_reviews:
                        st.info(f"⏩ Skipping '{title}' (No valid reviews)")
                        return None

                    sentiment_score = sum(model.predict(vectorizer.transform(clean_reviews))) / len(clean_reviews)

                    return {
                        "title": title,
                        "url": url,
                        "rating": rating,
                        "sentiment_score": sentiment_score,
                        "sample_review": clean_reviews[0]
                    }

                except Exception as e:
                    st.warning(f"⛔ Error processing product: {e}")
                    return None

            # ✅ Process more products for better chance
            cards = cards[:20]

            with ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(process_candidate, card) for card in cards]
                results = [f.result() for f in futures if f.result() is not None]

            st.info(f"✅ {len(results)} products passed all filters")

            if not results:
                return []

            results.sort(key=lambda x: (x["sentiment_score"], x["rating"]), reverse=True)
            return results[:4]  # ✅ Return top 3

    except Exception as e:
        st.error(f"❌ Recommendation error: {e}")
        return []


        # ✅ Process more products for better chance
        cards = cards[:20]

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(process_candidate, card) for card in cards]
            results = [f.result() for f in futures if f.result() is not None]

        st.info(f"✅ {len(results)} products passed all filters")

        if not results:
            return []

        results.sort(key=lambda x: (x["sentiment_score"], x["rating"]), reverse=True)
        return results[:3]  # ✅ Return top 3

    except Exception as e:
        st.error(f"❌ Recommendation error: {e}")
        return []


#pdf generation

def generate_pdf_from_recommendations(recommendations):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("🎯 Recommended Better Products", styles['Title']))
    elements.append(Spacer(1, 12))

    for rec in recommendations:
        elements.append(Paragraph(f"<b>🛒 {rec['title']}</b>", styles['Heading3']))
        elements.append(Paragraph(f"🔗 <a href='{rec['url']}'>{rec['url']}</a>", styles['Normal']))
        elements.append(Paragraph(f"⭐ Rating: {rec['rating']} / 5.0", styles['Normal']))
        elements.append(Paragraph(f"💬 Sample Review: {rec['sample_review']}", styles['Normal']))
        elements.append(Spacer(1, 12))

    doc.build(elements)
    buffer.seek(0)
    return buffer


# --- Function to Fetch Reviews from Amazon via ScraperAPI ---
def fetch_amazon_reviews(product_url):
    try:
        payload = {
            'api_key': SCRAPERAPI_KEY,
            'url': product_url,
            'autoparse': 'false'
        }

        response = requests.get(SCRAPERAPI_URL, params=payload,timeout=8)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')

        selectors = [
            '.review-text-content span',
            '.review-text span',
            '.a-size-base.review-text',
            '.a-size-base.review-text-content span',
        ]

        blacklist_phrases = [
            "IMEI", "exchange offer", "Buy Now", "Terms & Conditions", 
            "Add to Cart", "up or down arrows", "View reference images", 
            "Clicking", "old phone will be rejected"
        ]

        reviews = []
        for selector in selectors:
            for tag in soup.select(selector):
                text = tag.get_text(strip=True)
                if not text or any(p.lower() in text.lower() for p in blacklist_phrases):
                    continue
                if len(text.split()) < 5:
                    continue  # Avoid short, non-informative texts
                reviews.append(text)

        # Fallback scan for <span> tags with high word count (heuristic)
        if not reviews:
            for tag in soup.find_all('span'):
                text = tag.get_text(strip=True)
                if len(text.split()) > 7 and not any(p.lower() in text.lower() for p in blacklist_phrases):
                    reviews.append(text)

        return reviews if reviews else ["⚠️ No valid reviews found."]


    except requests.exceptions.RequestException as e:
        return [f"❌ Error fetching reviews: {e}"]




# Initialize session state for theme
if 'dark_theme' not in st.session_state:
    st.session_state.dark_theme = False

# Dynamic CSS based on theme
def load_dynamic_css():
    theme = st.session_state.dark_theme
    
    # Light theme colors - Purple/Violet theme inspired by the image
    if not theme:
        bg_gradient = "linear-gradient(135deg, #E6E6FA 0%, #DDA0DD 25%, #DA70D6 50%, #BA55D3 75%, #9370DB 100%)"
        card_bg = "rgba(255, 255, 255, 0.15)"
        text_color = "#4B0082"
        title_color = "#6A0DAD"
        button_bg = "linear-gradient(135deg, #DDA0DD, #BA55D3)"
        button_hover_bg = "linear-gradient(135deg, #BA55D3, #9370DB)"
        button_text = "#FFFFFF"
        input_bg = "rgba(255, 255, 255, 0.4)"
        input_text = "#4B0082"
        bubble_effects = """
            radial-gradient(circle at 15% 85%, rgba(255, 255, 255, 0.4) 0%, transparent 50%),
            radial-gradient(circle at 85% 15%, rgba(255, 255, 255, 0.35) 0%, transparent 50%),
            radial-gradient(circle at 35% 45%, rgba(255, 255, 255, 0.3) 0%, transparent 50%),
            radial-gradient(circle at 65% 75%, rgba(255, 255, 255, 0.25) 0%, transparent 50%),
            radial-gradient(circle at 90% 85%, rgba(255, 255, 255, 0.35) 0%, transparent 50%)
        """
        theme_icon = "🌙"
        select_method_color = "#4B0082"
    else:
        # Dark theme colors - Deep purple/violet theme
        bg_gradient = "linear-gradient(135deg, #1a0a2e 0%, #16213e 25%, #0f3460 50%, #533483 75%, #7209b7 100%)"
        card_bg = "rgba(255, 255, 255, 0.05)"
        text_color = "#DDA0DD"
        title_color = "#DDA0DD"
        button_bg = "linear-gradient(135deg, #533483, #7209b7)"
        button_hover_bg = "linear-gradient(135deg, #7209b7, #a663cc)"
        button_text = "#FFFFFF"
        input_bg = "rgba(255, 255, 255, 0.12)"
        input_text = "#000000"
        bubble_effects = """
            radial-gradient(circle at 15% 85%, rgba(255, 255, 255, 0.1) 0%, transparent 50%),
            radial-gradient(circle at 85% 15%, rgba(221, 160, 221, 0.15) 0%, transparent 50%),
            radial-gradient(circle at 35% 45%, rgba(138, 43, 226, 0.12) 0%, transparent 50%),
            radial-gradient(circle at 65% 75%, rgba(147, 112, 219, 0.1) 0%, transparent 50%),
            radial-gradient(circle at 90% 85%, rgba(255, 255, 255, 0.08) 0%, transparent 50%)
        """
        theme_icon = "🌞"
        select_method_color = "#E6E6FA"  # Light color for dark mode

    st.markdown(f"""
    <style>
    /* Import Google Fonts */
    @import url('https://fonts.googleapis.com/css2?family=Segoe+UI:wght@300;400;500;600;700&display=swap');
    
    /* Hide Streamlit default elements and remove ALL padding */
    #MainMenu {{visibility: hidden;}}
    footer {{visibility: hidden;}}
    header {{visibility: hidden;}}
    .stApp > header {{display: none;}}a
    .main .block-container {{
        padding-top: 1rem !important;
        padding-bottom: 1rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
        max-width: 900px !important;
        margin-top: 0rem !important;
    }}
                
    
    /* Remove any extra containers or spacing */
    .main {{
        padding: 0 !important;
    }}
    
    /* Main background with gradient and animated bubbles */
    .stApp {{
        background: {bg_gradient};
        min-height: 100vh;
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        position: relative;
        overflow-x: hidden;
        padding: 0 !important;
        margin: 0 !important;
    }}
    
    /* Animated floating bubbles - Enhanced for more visual appeal */
    .stApp::before {{
        content: '';
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: {bubble_effects};
        pointer-events: none;
        z-index: 0;
        animation: float 30s ease-in-out infinite;
    }}
    
    /* Additional animated layer for depth */
    .stApp::after {{
        content: '';
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: 
            radial-gradient(circle at 25% 25%, rgba(255, 255, 255, 0.15) 0%, transparent 35%),
            radial-gradient(circle at 75% 75%, rgba(255, 255, 255, 0.1) 0%, transparent 35%);
        pointer-events: none;
        z-index: 0;
        animation: float 35s ease-in-out infinite reverse;
    }}
    
    @keyframes float {{
        0%, 100% {{ transform: translateY(0px) rotate(0deg) scale(1); }}
        25% {{ transform: translateY(-20px) rotate(1deg) scale(1.02); }}
        50% {{ transform: translateY(-10px) rotate(-0.5deg) scale(0.98); }}
        75% {{ transform: translateY(-15px) rotate(0.5deg) scale(1.01); }}
    }}
    
    /* Smooth emoji animation on page load */
    @keyframes emojiSlide {{
        0% {{
            left: -100px;
            opacity: 0;
            transform: scale(0.5) rotate(-10deg);
        }}
        15% {{
            opacity: 1;
            transform: scale(1.2) rotate(5deg);
        }}
        85% {{
            opacity: 1;
            transform: scale(1) rotate(-2deg);
        }}
        100% {{
            left: calc(100% + 100px);
            opacity: 0;
            transform: scale(0.8) rotate(10deg);
        }}
    }}
    
   
    
    /* Theme toggle button - Enhanced and positioned outside main container */
    .theme-toggle {{
        position: absolute;
        top: 1rem;
        right: 1rem;
        background: {card_bg};
        backdrop-filter: blur(12px);
        border-radius: 50px;
        padding: 0.5rem;
        border: 1px solid rgba(255, 255, 255, 0.3);
        box-shadow: 
            0 6px 20px rgba(0, 0, 0, 0.12),
            inset 0 1px 0 rgba(255, 255, 255, 0.3);
        cursor: pointer;
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
        display: flex;
        align-items: center;
        justify-content: center;
        min-width: 50px;
        height: 50px;
        z-index: 1000;
    }}
    
    .theme-toggle:hover {{
        transform: scale(1.08) rotate(5deg);
        box-shadow: 
            0 8px 25px rgba(0, 0, 0, 0.18),
            inset 0 1px 0 rgba(255, 255, 255, 0.4);
    }}
    
    .theme-toggle-btn {{
        background: {button_bg};
        border: none;
        border-radius: 50%;
        width: 40px;
        height: 40px;
        cursor: pointer;
        font-size: 1.2rem;
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
    }}
    
    .theme-toggle-btn:hover {{
        transform: scale(1.15) rotate(-5deg);
        background: {button_hover_bg};
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
    }}
    
    .theme-toggle-btn:active {{
        transform: scale(0.95);
    }}
    
    /* Main container - Clean rectangular style that wraps main content */
    .main-container {{
        background: {card_bg};
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        border-radius: 16px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
        padding: 2.5rem;
        margin: 2rem auto;
        max-width: 800px;
        position: relative;
        z-index: 1;
        transition: all 0.3s ease;
    }}
    
    .main-container:hover {{
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.15);
    }}
    
    /* Title styling */
    .main-title {{
        color: {title_color};
        font-size: 2.5rem;
        font-weight: 700;
        margin: 0 0 2rem 0;
        text-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
        text-align: center;
        background: linear-gradient(135deg, {title_color}, #9370DB);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }}
    
    /* Specific styling for "Select Analysis Method" text */
    .select-analysis-method {{
        color: {select_method_color} !important;
        font-size: 1.4rem !important;
        font-weight: 600 !important;
        margin-bottom: 1rem !important;
        text-align: center !important;
    }}
    
    /* Input styling - Enhanced */
    .stTextInput > div > div > input,
    .stTextArea > div > div > textarea,
    .stSelectbox > div > div > select {{
        background: {input_bg} !important;
        backdrop-filter: blur(12px) !important;
        border: 1px solid rgba(255, 255, 255, 0.3) !important;
        border-radius: 16px !important;
        color: {input_text} !important;
        font-weight: 500 !important;
        padding: 0.85rem !important;
        font-family: 'Segoe UI', sans-serif !important;
        box-shadow: 
            0 4px 12px rgba(0, 0, 0, 0.08),
            inset 0 1px 0 rgba(255, 255, 255, 0.2) !important;
        transition: all 0.3s ease !important;
    }}
    
    .stTextInput > div > div > input:focus,
    .stTextArea > div > div > textarea:focus,
    .stSelectbox > div > div > select:focus {{
        border-color: {button_bg} !important;
        box-shadow: 
            0 0 0 3px rgba(186, 85, 211, 0.25),
            0 6px 16px rgba(0, 0, 0, 0.12) !important;
        transform: translateY(-1px) !important;
    }}
    
    /* Button styling - Premium glassmorphic style */
    .stButton > button {{
        background: {button_bg} !important;
        color: {button_text} !important;
        border: none !important;
        border-radius: 16px !important;
        padding: 0.85rem 2.5rem !important;
        font-weight: 600 !important;
        font-size: 1rem !important;
        font-family: 'Segoe UI', sans-serif !important;
        box-shadow: 
            0 6px 20px rgba(0, 0, 0, 0.15),
            0 2px 8px rgba(0, 0, 0, 0.1),
            inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1) !important;
        backdrop-filter: blur(12px) !important;
        position: relative !important;
        overflow: hidden !important;
    }}
    
    .stButton > button::before {{
        content: '';
        position: absolute;
        top: 0;
        left: -100%;
        width: 100%;
        height: 100%;
        background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.3), transparent);
        transition: left 0.6s ease;
    }}
    
    .stButton > button:hover {{
        transform: translateY(-3px) scale(1.02) !important;
        box-shadow: 
            0 10px 30px rgba(0, 0, 0, 0.25),
            0 6px 16px rgba(0, 0, 0, 0.15),
            inset 0 1px 0 rgba(255, 255, 255, 0.5) !important;
        background: {button_hover_bg} !important;
    }}
    
    .stButton > button:hover::before {{
        left: 100%;
    }}
    
    .stButton > button:active {{
        transform: translateY(-1px) scale(0.98) !important;
        box-shadow: 
            0 4px 15px rgba(0, 0, 0, 0.2),
            inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
    }}
    
    /* Labels and text */
    .stSelectbox > label,
    .stTextInput > label,
    .stTextArea > label,
    .stMarkdown,
    .stMarkdown p {{
        color: {text_color} !important;
        font-weight: 500 !important;
        font-family: 'Segoe UI', sans-serif !important;
    }}
    
    .stSelectbox > label,
    .stTextInput > label,
    .stTextArea > label {{
        font-size: 1.1rem !important;
        font-weight: 600 !important;
    }}
    
    /* Selectbox dropdown */
    .stSelectbox > div > div > div {{
        background: {input_bg} !important;
        backdrop-filter: blur(12px) !important;
        border-radius: 16px !important;
        color: {text_color} !important;
        border: 1px solid rgba(255, 255, 255, 0.3) !important;
    }}
    
    /* Custom markdown styling */
    .stMarkdown h1, .stMarkdown h2, .stMarkdown h3 {{
        color: {title_color} !important;
        font-family: 'Segoe UI', sans-serif !important;
    }}
    
    /* Mobile responsiveness */
    @media (max-width: 768px) {{
        .main-container {{
            margin: 1rem;
            padding: 1.5rem;
        }}
        
        .main-title {{
            font-size: 1.8rem;
        }}
        
        .theme-toggle {{
            top: 0.5rem;
            right: 0.5rem;
        }}
        
    }}
    
    /* Success/Warning/Error messages - Enhanced */
    .stSuccess, .stWarning, .stError {{
        background: {card_bg} !important;
        backdrop-filter: blur(12px) !important;
        border-radius: 16px !important;
        border: 1px solid rgba(255, 255, 255, 0.2) !important;
        color: {text_color} !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1) !important;
    }}
    
    /* Download button special styling */
    .stDownloadButton > button {{
        background: linear-gradient(135deg, #28a745, #20c997) !important;
        color: white !important;
        border: none !important;
        border-radius: 16px !important;
        padding: 0.85rem 2rem !important;
        font-weight: 600 !important;
        font-size: 1rem !important;
        box-shadow: 
            0 6px 20px rgba(40, 167, 69, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.4) !important;
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1) !important;
    }}
    
    .stDownloadButton > button:hover {{
        transform: translateY(-3px) scale(1.02) !important;
        background: linear-gradient(135deg, #20c997, #17a2b8) !important;
        box-shadow: 
            0 10px 30px rgba(40, 167, 69, 0.4),
            inset 0 1px 0 rgba(255, 255, 255, 0.5) !important;
    }}
    </style>
    
    """, unsafe_allow_html=True)

# Load dynamic CSS
load_dynamic_css()

# Theme toggle button (positioned outside container)
theme_icon = "🌞" if st.session_state.dark_theme else "🌙"
if st.button(theme_icon, key="theme_toggle", help="Toggle Theme"):
    st.session_state.dark_theme = not st.session_state.dark_theme
    st.rerun()

# Create the main container with subtle glassmorphism


# Main title
st.markdown('<h1 class="main-title">🛍️ Amazon Review Sentiment Analyzer</h1>', unsafe_allow_html=True)

# Main dropdown selection with custom styling
st.markdown('<div class="select-analysis-method">Select Analysis Method</div>', unsafe_allow_html=True)
mode = st.selectbox(
    "Choose your input method:",
    ["🔍 Product Name", "✍️ Manual Review", "🔗 Product URL"],
    label_visibility="collapsed"
)

# ✅ Fix: Ensure safe default values to prevent NameError
product_name = ""
product_url = ""

st.markdown("---")

# 🔄 Reset fetched reviews when changing input mode
# Track mode change to reset session data
if "last_mode" not in st.session_state:
    st.session_state.last_mode = mode
elif st.session_state.last_mode != mode:
    # ✅ Mode has changed — clear session variables
    st.session_state.last_mode = mode
    for key in [
        "fetched_reviews",
        "all_reviews",
        "all_review_sentiments",
        "original_name",
        "original_title",
        "original_url"
    ]:
        if key in st.session_state:
            del st.session_state[key]


# --- Product Name Analysis ---
if mode == "🔍 Product Name":
    st.markdown("#### 🔍 Analyze by Product Name")
    product_name = st.text_input("Enter the product name to search and analyze reviews:")

    if st.button("🚀 Search & Analyze Reviews", key="search_by_name"):
        if product_name.strip():
            st.success(f"✅ Searching for reviews of: {product_name}")
            product_url = search_amazon_for_product(product_name)

            if product_url:
                st.success(f"🔗 Found product URL: {product_url}")
                st.info("📥 Fetching reviews using ScraperAPI...")

                reviews = fetch_amazon_reviews(product_url)

                # ✅ Clean all reviews first (no slicing)
                unique_reviews = list(dict.fromkeys([r.strip() for r in reviews if r.strip()]))

                # ✅ Filter valid reviews (remove error/warning tags)
                valid_reviews = [r for r in unique_reviews if not r.startswith("⚠️") and not r.startswith("❌")]
                if valid_reviews:
                   st.session_state.fetched_reviews = valid_reviews[:5]  # only display top 5
                   st.session_state.all_reviews = valid_reviews           # store all valid reviews
                   st.session_state.all_review_sentiments = model.predict(vectorizer.transform(valid_reviews)).tolist()
                   
                   # ✅ Store original product info for recommendation
                   original_title = get_product_title_from_url(product_url)
                   st.session_state.original_name = product_name
                   st.session_state.original_title = original_title
                   st.session_state.original_url = product_url

                   
                   st.rerun()


                else:
                    st.warning("⚠️ No valid reviews found.")
            else:
                st.error("❌ Could not find a valid Amazon product URL.")
        else:
            st.warning("⚠️ Please enter a product name.")

elif mode == "✍️ Manual Review":
    st.markdown("#### ✍️ Analyze Manual Review")
    manual_review = st.text_area(
        "Enter your product review text:",
        height=120,
        placeholder="Type your review here..."
    )

    if st.button("🤖 Analyze Sentiment"):
        if manual_review.strip():
            st.success("✅ Review submitted for analysis!")
            review_vec = vectorizer.transform([manual_review])
            prediction = model.predict(review_vec)[0]
            st.success(f"📊 Predicted Sentiment: {'Positive 😊' if prediction == 1 else 'Negative 😞'}")
        else:
            st.warning("⚠️ Please enter a review.")

elif mode == "🔗 Product URL":
    st.markdown("#### 🔗 Analyze by Product URL")
    product_url = st.text_input("Enter the Amazon product URL:", placeholder="https://www.amazon.com/product-link")

    if st.button("🌐 Fetch & Analyze Reviews"):
        if product_url.strip():
            st.success(f"✅ Processing URL: {product_url}")
            st.info("📥 Fetching reviews using ScraperAPI...")

            reviews = fetch_amazon_reviews(product_url)
            unique_reviews = list(dict.fromkeys([r.strip() for r in reviews if r.strip()]))


            if unique_reviews:
                
               st.session_state.fetched_reviews = unique_reviews[:5]  # Display top 5
               st.session_state.all_reviews = unique_reviews          # Store all reviews
               st.session_state.all_review_sentiments = model.predict(vectorizer.transform(unique_reviews)).tolist()

               # ✅ Also store original title for recommendations
               original_title = get_product_title_from_url(product_url)
               st.session_state.original_name = original_title  # fallback
               st.session_state.original_title = original_title
               st.session_state.original_url = product_url


               st.rerun()

            else:
                st.warning("⚠️ No valid reviews found.")
        else:
            st.warning("⚠️ Please enter a valid product URL.")

# Close main container here - after the input section
st.markdown('</div>', unsafe_allow_html=True)

# ✅ Review display section - Outside the main container
if "fetched_reviews" in st.session_state:
    st.markdown("### 🧠 Analyzing Sentiment for Top 5 Reviews")

    # Show only top 5 (or all if fewer)
    for i, review in enumerate(st.session_state.fetched_reviews[:5], 1):
        review_vec = vectorizer.transform([review])
        prediction = model.predict(review_vec)[0]
        sentiment = "✅ Positive 😊" if prediction == 1 else "❌ Negative 😞"
        st.markdown(f"**{i}. Review:** {review}\n\n**Sentiment:** {sentiment}")

    # ✅ Sentiment summary from all reviews
    if "all_review_sentiments" in st.session_state:
        total_pos = sum(1 for p in st.session_state.all_review_sentiments if p == 1)
        total_neg = sum(1 for p in st.session_state.all_review_sentiments if p == 0)

        st.markdown("---")
        st.markdown("### 📈 Overall Sentiment Summary from All Reviews")
        st.markdown(f"- ✅ Total Positive Reviews: **{total_pos}** 😊")
        st.markdown(f"- ❌ Total Negative Reviews: **{total_neg}** 😞")

# ✅ Product Recommendation Section - Outside the main container
if (
    "original_name" in st.session_state and
    "original_title" in st.session_state and
    "original_url" in st.session_state
):
    recommendations = recommend_better_product(
        st.session_state.original_name,
        st.session_state.original_title,
        st.session_state.original_url
    )

    if recommendations:
        st.markdown("### 🎯 Recommended Better Products")
        for rec in recommendations:
            st.markdown(f"**🛒 {rec['title']}**")
            st.markdown(f"[🔗 View on Amazon]({rec['url']})")
            st.markdown(f"⭐ Rating: {rec['rating']} / 5.0")
            st.markdown(f"💬 Sample Review: {rec['sample_review']}")
            st.markdown("---")

        # 📄 Add PDF download button
        pdf_buffer = generate_pdf_from_recommendations(recommendations)
        st.download_button(
            label="📄 Download Recommendations as PDF",
            data=pdf_buffer,
            file_name="recommended_products.pdf",
            mime="application/pdf"
        )
    else:
        st.warning("❌ Couldn't find better product recommendations.")

# Footer
current_theme = "Dark" if st.session_state.dark_theme else "Light"
st.markdown(f"""
<div style="text-align: center; margin-top: 1rem; color: {'#E6E6FA' if st.session_state.dark_theme else '#6A0DAD'}; opacity: 0.8; font-family: 'Segoe UI', sans-serif;">
    <p>✨ Powered by Machine Learning & Beautiful Design | Current Theme: {current_theme}</p>
</div>
""", unsafe_allow_html=True)