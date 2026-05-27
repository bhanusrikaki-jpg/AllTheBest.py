import cloudscraper
import requests
import time
import re
import os
from datetime import datetime, timedelta, timezone
from deep_translator import GoogleTranslator
import threading
import telebot
import feedparser
from bs4 import BeautifulSoup
from flask import Flask

# --- CONFIG ---
TOKEN = os.getenv("BOT_TOKEN") 
CHAT_ID = os.getenv("CHAT_ID") 
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")  
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

bot = telebot.TeleBot(TOKEN)
MODEL_NAME = "gemini-2.5-flash" # 💡 requests ద్వారా వాడటానికి స్టేబుల్ మోడల్

# ఇండియా టైమ్‌జోన్ (IST) సెటప్ (Render లేదా కంప్యూటర్ ఎక్కడైనా టైమ్ కరెక్ట్ గా ఉండటానికి)
IST = timezone(timedelta(hours=5, minutes=30))

app = Flask('')

@app.route('/')
def home():
    return "Bot is running!"

def run_server():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# --- LOG ---
def log(msg, level="INFO"):
    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] [{level}] {msg}")

# --- DATA ---
rss_news_store = []
sent_links = set()
pinned_messages_store = []  
MAX_NEWS = 5000
CLEAR_COUNT = 1000

## 🔴 చంటి గారి 100% పక్కా మాస్టర్ వాచ్‌లిస్ట్
MY_WATCHLIST = [
    # 1. A - B Stocks
    "ANANTRAJ", "ANANT RAJ", "APOLLO", "APOLLO HOSPITALS", "BBOX", "BLACK BOX", 
    "BEL", "BHARAT ELECTRONICS", "BHARTIARTL", "BHARTI AIRTEL", "AIRTEL", 
    "BLS", "BLS INTERNATIONAL", "BLUECLOUD", "BLUE CLOUD", "BSE", "BSE LTD",

    # 2. C - G Stocks
    "CDSL", "CGPOWER", "CG POWER", "CHOLAFIN", "CHOLAMANDALAM", "CLEANMAX", "CLEAN MAX",
    "COFORGE", "DIXON", "DIXON TECH", "E2E", "E2E NETWORKS", "EIEL", "Enviro Infra Engineers Ltd", 
    "ETERNAL", "FRACTAL", "GMDCLTD", "GMDC", "GOKEX", "GOKALDAS EXPORTS", 
    "GROWW", "GRSE", "EMMVEE", "EMMVEE SOLAR", "EMMVEE PHOTOVOLTAIC", 

    # 3. H - K Stocks
    "HAL", "HINDUSTAN AERONAUTICS", "HDFCBANK", "HDFC BANK", "HINDCOPPER", "HINDUSTAN COPPER",
    "IDEA", "VODAFONE IDEA", "IDFCFIRSTB", "IDFC FIRST", "INDIGO", "INTERGLOBE AVIATION",
    "INFY", "INFOSYS", "INTERARCH", "ITC", "ITCHOTELS", "ITC HOTELS", "JKTYRE", "JK TYRE",
    "JSWSTEEL", "JSW STEEL", "KALAMANDIR", "SAI SILKS", "KALYANKJIL", "KALYAN JEWELLERS", 
    "KAYNES", "KAYNES TECH", "KEC", "KEC INTERNATIONAL",

    # 4. L - R Stocks
    "LEMONTREE", "LEMON TREE", "LENSKART", "LGEINDIA", "LG ELECTRONICS", "LT", "L&T", 
    "LARSEN", "M&M", "MAHINDRA", "MAZDOCK", "MAZAGON DOCK", "MCX", "MEESHO", 
    "NESTLEIND", "NESTLE", "NESTLE INDIA", "NH", "NARAYANA HRUDAYALAYA", 
    "NTPC", "NYKAA", "FSN E-COMMERCE","OLAELEC", "OLA ELECTRIC", "POLYCAB", "PROTEAN", 
    "RELIANCE", "RIL", "PROTEAN eGOV TECHNOLOGIES", "PROTEAN eGOV", "RELIANCE INDUSTRIES", "RELIANCE JIO", "RELIANCE RETAIL", 

    # 5. S - Z Stocks
    "SAILIFE", "SAI LIFE", "SBIN", "SBI", "STATE BANK", "SEPC", "SHAKTIPUMP", "SHAKTI PUMPS",
    "SHRIRAMFIN", "SHRIRAM FINANCE", "SJS", "SJS ENTERPRISES", "SKIPPER", "SONACOMS", "SONA BLW",
    "SUZLON", "SUZLON ENERGY", "TATASTEEL", "TATA STEEL", "TCS", "TIPSMUSIC", "TIPS MUSIC",
    "TITAN", "TITAN COMPANY", "TVSMOTOR", "TVS MOTOR", "URBANCO", "URBAN COMPANY",
    "WABAG", "VA TECH WABAG", "WAAREEENER", "WAAREE ENERGIES", "YATHARTH", "YATHARTH HOSPITAL", 
    "YATRA", "YATRA ONLINE", "ZAGGLE", "ZAGGLE PREPAID"
]

# 🔴 2. మార్కెట్ దిశను మార్చే అత్యంత కీలకమైన గ్లోబల్ & డొమెస్టిక్ కీవర్డ్స్
MARKET_KEYWORDS = [
    "rbi rate", "repo rate", "rate cut", "rate hike", "fed decision", "fomc", 
    "powell", "shaktikanta", "monetary policy", "వడ్డీ రేటు", "రెపో రేటు",
    "budget 2026", "union budget", "gst rate change", "government policy", "corporate tax",
    "cabinet decision", "import duty", "export ban", "ప్రభుత్వ निर्णयం", "బడ్జెట్",
    "gdp growth", "us gdp", "cpi inflation", "india gdp", "ద్రవ్యోల్బణం",
    "war breaks out", "sanctions", "crude spike", "opec decision", "యుద్ధం", "ఆంక్షలు",
    "market crash", "circuit breaker", "scam", "sebi ban", "అత్యవసర"
]

# 🔴 3. రెండింటినీ కలిపి ఒకే మాస్టర్ లిస్ట్‌గా మార్చడం
IMPORTANT_KEYWORDS = MARKET_KEYWORDS + [stock.lower() for stock in MY_WATCHLIST]

# --- 🆕 API REQUESTS METHODS FOR AI (NO LIBRARIES NEEDED) ---
def ask_gemini_raw(prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
    headers = {'Content-Type': 'application/json'}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        if response.status_code == 200:
            return response.json()['candidates'][0]['content']['parts'][0]['text']
    except Exception as e:
        log(f"Gemini API Exception: {e}", "ERROR")
    return None

def ask_groq_raw(prompt):
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        # Timeout 15 సెకన్లు పెట్టాము, సర్వర్ రెస్పాండ్ అవ్వకపోతే ఎర్రర్ చూపిస్తుంది
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"[DEBUG GROQ] Status Code: {response.status_code}") # టెర్మినల్‌లో చెక్ చేయడానికి
        if response.status_code == 200:
            return response.json()['choices'][0]['message']['content']
        else:
            print(f"[DEBUG GROQ] Error Response: {response.text}")
    except Exception as e:
        print(f"[DEBUG GROQ] Exception Occurred: {str(e)}")
    return None


def translate(text):
    try:
        return GoogleTranslator(source='auto', target='te').translate(text)
    except:
        return text

def safe_html_text(text):
    if not text: return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def safe_html_url(url):
    if not url: return ""
    return str(url).replace("&", "&amp;").replace('"', '&quot;').replace("'", "&#39;")

def clean_html_tags(text):
    if not text: return ""
    return re.sub('<[^>]+>', '', text).strip()

def check_if_important(text_to_check):
    if not text_to_check: return False
    lowercase_text = text_to_check.lower()
    for keyword in IMPORTANT_KEYWORDS:
        if re.search(r'\b' + re.escape(keyword) + r'\b', lowercase_text):
            return True
    return False

def send_long_message(chat_id, text, parse_mode='HTML'):
    if len(text) <= 3800:
        try:
            bot.send_message(chat_id, text, parse_mode=parse_mode, disable_web_page_preview=True)
        except Exception as e:
            log(f"⚠️ HTML Parse Error, sending plain text: {e}", "WARNING")
            clean_text = clean_html_tags(text)
            bot.send_message(chat_id, clean_text)
        return

    log("⚠️ Message too long, splitting...", "WARNING")
    lines = text.split('\n\n')
    current_chunk = ""
    for line in lines:
        if len(current_chunk) + len(line) + 2 > 3800:
            try:
                bot.send_message(chat_id, current_chunk, parse_mode=parse_mode, disable_web_page_preview=True)
            except:
                bot.send_message(chat_id, clean_html_tags(current_chunk))
            current_chunk = line + '\n\n'
        else:
            current_chunk += line + '\n\n'
    
    if current_chunk:
        try:
            bot.send_message(chat_id, current_chunk, parse_mode=parse_mode, disable_web_page_preview=True)
        except:
            bot.send_message(chat_id, clean_html_tags(current_chunk))

def manage_memory():
    global rss_news_store
    if len(rss_news_store) > MAX_NEWS:
        rss_news_store = rss_news_store[CLEAR_COUNT:]
        log(f"✅ Memory cleaned.")

def auto_unpin_old_messages():
    global pinned_messages_store
    now = datetime.now(IST)
    cutoff_time = now - timedelta(days=2)

    remaining_pins = []
    for item in pinned_messages_store:
        if item["time"] < cutoff_time:
            try:
                bot.unpin_chat_message(CHAT_ID, item["message_id"])
                log(f"🗑️ 2 రోజుల పాత మెసేజ్ అన్‌పిన్ చేయబడింది: ID {item['message_id']}")
            except Exception as e:
                log(f"⚠️ Unpin Error: {e}", "WARNING")
        else:
            remaining_pins.append(item)
    pinned_messages_store = remaining_pins

# =========================
# 🟢 NORMAL RSS
# =========================
RSS_FEEDS = {
    "CNBC": "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/latest.xml",
}

def fetch_normal_rss():
    log("🌍 NORMAL RSS STARTED...")
    while True:
        for name, url in RSS_FEEDS.items():
            try:
                res = requests.get(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                        "Accept": "application/rss+xml, application/xml;q=0.9,*/*;q=0.8"
                    },
                    timeout=15
                )
                feed = feedparser.parse(res.content)
                if not feed.entries:
                    log(f"⚠️ No entries from {name}")
                    continue

                for entry in feed.entries[:10]:
                    link = entry.get("link", "").strip()
                    if not link or link in sent_links:
                        continue
                    sent_links.add(link)

                    title = clean_html_tags(entry.get("title", ""))
                    summary_raw = entry.get("summary") or entry.get("description") or ""
                    clean_desc = clean_html_tags(summary_raw).replace("\n", " ")

                    tel_title = translate(title)
                    tel_desc = translate(clean_desc[:800])

                    is_important = check_if_important(title) or check_if_important(tel_title)
                    g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={link}"

                    s_name = safe_html_text(name)
                    s_title = safe_html_text(title)
                    s_tel_title = safe_html_text(tel_title)
                    s_tel_desc = safe_html_text(tel_desc)
                    s_link = safe_html_url(link)
                    s_g_trans = safe_html_url(g_trans_url)

                    header = "🚨🚨 <b>IMPORTANT MARKET ALERT</b> 🚨🚨\n\n" if is_important else "📌 "

                    msg = (
                        f'{header}<b>{s_tel_title}</b>\n\n'
                        f'🇬🇧 <b>English Title:</b>\n{s_title}\n\n'
                        f'🇮🇳 <b>తెలుగు సమ్మరీ:</b>\n{s_tel_desc}\n\n'
                        f'🌐 <b>{s_name}</b>\n'
                        f'🔗 <a href="{s_g_trans}">Read More in Telugu</a> | <a href="{s_link}">English Original</a>'
                    )
                    
                    ist_now = datetime.now(IST)

                    news_entry = {
                        "time": ist_now,
                        "type": "NORMAL",
                        "source": name,
                        "title": tel_title,
                        "desc": tel_desc,
                        "link": link,
                        "full_text": title + " " + clean_desc
                    }
                    rss_news_store.append(news_entry)
                    manage_memory()

                    try:
                        sent_msg = bot.send_message(CHAT_ID, msg, parse_mode='HTML', disable_web_page_preview=False)
                        if is_important:
                            bot.pin_chat_message(CHAT_ID, sent_msg.message_id, disable_notification=False)
                            log(f"📌 Normal RSS Important News Pinned: {title}")
                            pinned_messages_store.append({"message_id": sent_msg.message_id, "time": ist_now})
                            auto_unpin_old_messages()
                    except Exception as e:
                        log(f"❌ Telegram send/pin error: {e}", "ERROR")

                    time.sleep(1)
            except Exception as e:
                log(f"❌ RSS Error {name}: {e}", "ERROR")
        time.sleep(120)

# =========================
# 🔵 X RSS
# =========================
X_RSS_FEEDS = {
    "ET NOW (X)": "https://nitter.net/ETNOWlive/rss",
    "Redbox X": "https://nitter.net/REDBOXINDIA/rss"
}

def get_image_url(entry):
    try:
        if hasattr(entry, 'media_content') and entry.media_content:
            return entry.media_content[0]['url']
        soup = BeautifulSoup(str(entry.get('summary', '')), 'html.parser')
        img = soup.find('img')
        return img['src'] if img and img.get('src') else None
    except: return None

def clean_x_text(text):
    junk = [r'http\S+', r'www\.\S+', r'@\w+', r'#\w+', r'⤵️', r'\|']
    for p in junk:
        text = re.sub(p, '', text, flags=re.IGNORECASE)
    return clean_html_tags(re.sub(r'\s+', ' ', text).strip())

def fetch_x_rss():
    log("🐦 X RSS STARTED...")
    scraper = cloudscraper.create_scraper()
    while True:
        for name, url in X_RSS_FEEDS.items():
            try:
                res = scraper.get(url, timeout=20)
                if res.status_code != 200: continue
                feed = feedparser.parse(res.content)

                for entry in feed.entries[:5]:
                    link = entry.get("link", "").strip()
                    if not link or link in sent_links: continue
                    sent_links.add(link)

                    title = clean_x_text(entry.get("title", ""))
                    tel_title = translate(title)
                    is_important = check_if_important(title) or check_if_important(tel_title)
                    g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={link}"

                    s_name = safe_html_text(name)
                    s_title = safe_html_text(title)
                    s_tel_title = safe_html_text(tel_title)
                    s_link = safe_html_url(link)
                    s_g_trans = safe_html_url(g_trans_url)

                    header = "🚀 <b>IMPORTANT X UPDATE</b> 🚨\n\n" if is_important else f"🚀 <b>{s_name} Update</b>\n\n"

                    msg = (
                        f"{header}"
                        f"📌 <b>{s_tel_title}</b>\n\n"
                        f"🇬🇧 {s_title}\n\n"
                        f'🔗 <a href="{s_g_trans}">Read More in Telugu</a> | <a href="{s_link}">English Original</a>'
                    )
                    ist_now = datetime.now(IST)

                    news_entry = {
                        "time": ist_now,
                        "type": "X",
                        "source": name,
                        "title": tel_title,
                        "link": link
                    }
                    rss_news_store.append(news_entry)
                    manage_memory()

                    image_url = get_image_url(entry)
                    try:
                        if image_url:
                            try:
                                sent_msg = bot.send_photo(CHAT_ID, image_url, caption=msg[:1024], parse_mode='HTML')
                            except Exception as html_err:
                                log(f"⚠️ X Caption HTML error, sending plain text: {html_err}", "WARNING")
                                clean_caption = clean_html_tags(msg)[:1024]
                                sent_msg = bot.send_photo(CHAT_ID, image_url, caption=clean_caption)
                        else:
                            sent_msg = bot.send_message(CHAT_ID, msg, parse_mode='HTML', disable_web_page_preview=False)
                        
                        if is_important:
                            bot.pin_chat_message(CHAT_ID, sent_msg.message_id, disable_notification=False)
                            log(f"📌 X RSS Important News Pinned: {title}")
                            pinned_messages_store.append({"message_id": sent_msg.message_id, "time": ist_now})
                            auto_unpin_old_messages()
                    except Exception as e:
                        log(f"❌ X Telegram Send/Pin Error: {e}", "ERROR")
                    time.sleep(2)
            except Exception as e:
                log(f"❌ X RSS Error {name}: {e}", "ERROR")
        time.sleep(120)
        
# ==================================
# 📜 COMMANDS LIST TEXT DESCRIPTION
# ==================================
def get_commands_list_text():
    return (
        "╔════════════════════════╗\n"
        "    🤖  <b>MARKET BOT COMMANDS</b>  📊\n"
        "╚════════════════════════╝\n\n"
        
        "🧠 <b>AI SMART SUMMARIES</b>\n"
        "▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔\n"
        "🔹 <code>/summary [page]</code>\n"
        "┗ <i>Normal RSS (50-50 వార్తల విశ్లేషణ)</i>\n"
        "    💡 <u>उदा:</u> <code>/summary 2</code>\n\n"
        
        "🔹 <code>/summarytime [hour]</code>\n"
        "┗ <i>X RSS (NDTV & ET NOW) సమ్మరీ</i>\n\n"
        
        "🔹 <code>/summaryred [hour]</code>\n"
        "┗ <i>Redbox India ఫ్లాష్ న్యూస్ సమ్మరీ</i>\n\n"
        
        "⏱ <b>FETCH NEWS BY HOUR</b>\n"
        "▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔\n"
        "🔸 <code>/get [hour]</code>   ━ Normal RSS వార్తలు\n"
        "🔸 <code>/getx [hour]</code>  ━ X RSS వార్తలు\n"
        "🔸 <code>/getred [hour]</code> ━ Redbox వార్తలు\n"
        "    💡 <u>उदा:</u> <code>/get 9</code> (9 గంటల నుండి)\n\n"
        
        "📋 <b>UTILITY COMMANDS</b>\n"
        "▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔\n"
        "🔹 <code>/list [page]</code>  ━ స్టోర్ అయిన మొత్తం వార్తలు\n\n"
        
        "──────────────────────\n"
        "📌 <i>చంటి గారు, కమాండ్స్ కాపీ చేయడానికి వాటిపై ఒక్కసారి క్లిక్ (Tap) చేయండి చాలు!</i>"
    )

def hourly_command_alerts_loop():
    log("⏰ HOURLY COMMAND LIST ALERTS THREAD STARTED...")
    while True:
        now = datetime.now(IST)
        next_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        sleep_seconds = (next_hour - now).total_seconds()
        time.sleep(sleep_seconds)
        
        msg_text = get_commands_list_text()
        send_long_message(CHAT_ID, msg_text, parse_mode='HTML')

# ==================================
# ⏱️ 🆕 30 MINUTES AUTONOMOUS AI FILTER LOOP (Groq వాడబడింది + 6AM-10PM టైమింగ్)
# ==================================
def half_hourly_market_pulse_loop():
    log("⏱️ 30 MINUTE AI MARKET PULSE THREAD STARTED...")
    while True:
        now = datetime.now(IST)
        minutes_to_add = 30 - (now.minute % 30)
        next_run = (now + timedelta(minutes=minutes_to_add)).replace(second=0, microsecond=0)
        sleep_seconds = (next_run - now).total_seconds()
        time.sleep(sleep_seconds)
        
        # 🆕 కండిషన్ చెక్: ఇండియా సమయం ఉదయం 6:00 AM నుండి రాత్రి 10:00 PM లోపు మాత్రమే రన్ అవ్వాలి
        if 6 <= next_run.hour < 22:
            log("🔍 Running 30-Minute AI Market Pulse Filtering (Powered by Groq)...")
            cutoff_30min = next_run - timedelta(minutes=30)
            
            recent_news = []
            for n in rss_news_store:
                # 🎯 మార్పు: వాచ్‌లిస్ట్ లేదా ఫీడ్ టైప్స్ తో సంబంధం లేకుండా గత 30 నిమిషాల్లో వచ్చిన ప్రతి వార్తనూ తీసుకుంటుంది
                if isinstance(n, dict) and n.get('time') >= cutoff_30min:
                    recent_news.append(f"Source: {n.get('source', 'Unknown')} | Title: {n.get('title', '')}")

            if not recent_news:
                log("⏳ గత 30 నిమిషాల్లో విశ్లేషించడానికి కొత్త వార్తలు ఏవీ లేవు.")
                continue

            news_payload = "\n".join(recent_news)
            
            prompt = f"""
You are a highly premium institutional financial analyst.
Your job is to read all stock market news from the last 30 minutes and filter out the noise.
Do NOT include generic updates, regular market movements, or morning greetings.
ONLY select top news that directly impacts indices (Nifty, Bank Nifty) or specific stocks in a major way (Results, Deals, Regulatory orders, Policy decisions).

Format the output strictly in Telugu as specified below:

⚡ <b>🎯 30-MINUTES MARKET PULSE</b> ⚡
(గత 30 నిమిషాల అత్యంత కీలకమైన వార్తల విశ్లేషణ)
──────────────────────

• <b>[కంపెనీ/వ్యవస్థ పేరు - ఇంగ్లీష్ లో]</b>
  <b>వార్త:</b> [వార్తను సింపుల్ తెలుగులో వివరించండి]
  <b>ఇంపాక్ట్:</b> Bullish / Bearish / Neutral

• <b>[కంపెనీ/వ్యవస్థ పేరు - ఇంగ్లీష్ లో]</b>
  <b>వార్త:</b> [వార్తను సింపుల్ తెలుగులో వివరించండి]
  <b>ఇంపాక్ట్:</b> Bullish / Bearish / Neutral

[Provide maximum 8-9 highly critical items only. If fewer critical news exists, only output those.]

Rules:
- Strictly output in Telugu prose (except entity names/impact status).
- No markdown stars (*) or HTML tags except <b> and <code>.
- Completely ignore low-impact updates.

DATA:
{news_payload}
"""
             # 🎯 ఈ కింద లైన్ యాడ్ చేయండి: గ్రోక్ కి పంపే ముందు టెర్మినల్ లో చూపిస్తుంది
            log(f"📤 Sending {len(recent_news)} news items to Groq API...")
            try:
                # 30 నిమిషాల లాజిక్ కోసం Groq సర్వర్ ఉపయోగించబడుతోంది
                final_report = ask_groq_raw(prompt)
                
                if final_report:
                    send_long_message(CHAT_ID, final_report.strip(), parse_mode='HTML')
                    log("✅ 30-Minute AI Market Pulse Report Sent successfully.")
            except Exception as e:
                log(f"❌ 30-Min AI Filter Loop Error: {e}", "ERROR")
                
                error_msg = (
                    "⚠️ <b>🎯 30-MINUTES MARKET PULSE ALERT</b> ⚠️\n"
                    "──────────────────────\n"
                    "📌 చంటి గారు, ఏఐ సర్వర్లలో రద్దీ వల్ల ఈ అరగంట స్మార్ట్ సమ్మరీ రిపోర్ట్ జనరేట్ అవ్వలేదు సార్.\n\n"
                    "💡 <i>లైవ్ వార్తలు ఎప్పటికప్పుడు ఛానెల్‌లో వస్తూనే ఉంటాయి. తదుపరి అరగంట (Next 30 Mins) రిపోర్ట్ యథావిధిగా వస్తుంది.</i>"
                )
                try:
                    bot.send_message(CHAT_ID, error_msg, parse_mode='HTML')
                except Exception as tel_err:
                    log(f"❌ Could not send error notice: {tel_err}", "ERROR")
        else:
            log("🌙 రాత్రి 10 PM దాటింది లేదా ఉదయం 6 AM కాలేదు. 30 నిమిషాల ఆటోమేటిక్ లూప్ రన్ అవ్వదు.")


# =========================
# 📊 1. NORMAL RSS SUMMARY (Gemini వాడబడింది)
# =========================
@bot.message_handler(commands=['summary'])
def summary(message):
    normal_news = [n['full_text'] for n in rss_news_store if isinstance(n, dict) and n.get('type') == "NORMAL"]
    if not normal_news:
        bot.reply_to(message, "⚠️ విశ్లేషించడానికి Normal RSS వార్తలు లేవు.")
        return

    args = message.text.split()
    page = 1
    try:
        if len(args) > 1 and args[1].isdigit():
            page = int(args[1])
            if page < 1: page = 1
    except: page = 1

    per_page = 50
    total_news = len(normal_news)
    total_pages = (total_news + per_page - 1) // per_page

    if page > total_pages:
        bot.reply_to(message, f"❌ అంత సమాచారం లేదు సార్! ప్రస్తుతం మొత్తం {total_pages} పేజీల వార్తలు మాత్రమే ఉన్నాయి.")
        return

    reversed_news = list(reversed(normal_news))
    start_index = (page - 1) * per_page
    end_index = start_index + per_page
    sliced_news = reversed_news[start_index:end_index]

    bot.send_message(CHAT_ID, f"🔍 AI విశ్లేషణ జరుగుతోంది (Normal RSS) - పేజీ: {page}/{total_pages}...")
    rss_data = "\n".join(sliced_news)
    
    prompt = f"""
You are an expert financial and stock market analyst.
Analyze the provided news items and organize them STRICTLY into these 4 premium sections.

For sections 1, 2, and 3, you MUST separate each news item clearly using bullet points and professional formatting. Do NOT combine multiple news items into a single paragraph.

Use this EXACT structure for formatting:

1. 🚀 Stock Market & Corporate Analysis
──────────────────────
• <b>[Company Name - English]</b>
  <b>వార్త:</b> [Explain the news item in simple, brief Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

• <b>[Next Company Name - English]</b>
  <b>వార్త:</b> [Explain the next news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

2. 🇮🇳 National Business & Policy News
──────────────────────
• <b>[Topic Name - English/Telugu]</b>
  <b>వార్త:</b> [Explain national/policy news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral for Market]

3. 🌍 International Market & Global Trends
──────────────────────
• <b>[Global Event Name - English]</b>
  <b>వార్త:</b> [Explain global news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral]

4. 📊 Indian Market Outlook & Strategy
──────────────────────
• <b>మార్కెట్ దిశ:</b> [Bullish / Bearish / Sideways]
• <b>ముఖ్యమైన కారణాలు:</b> [Write main reasons in simple Telugu points]
• <b>ఫోకస్ చేయాల్సిన సెక్టార్లు:</b> [Sector names]
• <b>వాచ్‌లిస్ట్ స్టాక్స్:</b> [Stocks to watch today]

CRITICAL RULES:
- Output MUST be fully in Telugu prose (except for company/topic names, impact words, and stock tickers).
- EVERY SINGLE NEWS ITEM MUST BE A SEPARATE BULLET POINT (•).
- Add a proper blank line between two news items so it looks clean.
- Do NOT use markdown stars (*). ONLY use <b> and <code> HTML tags for formatting.
- Remove duplicate or repetitive news.

NEWS DATA:
{rss_data}
"""
    try:
        # కమాండ్స్ అన్నీ మీ పాత Gemini తోనే రన్ అవుతాయి
        response_text = ask_gemini_raw(prompt)
        if response_text:
            report_header = f"📊 <b>AI విశ్లేషణ (Normal RSS) - పేజీ: {page}/{total_pages}</b>\n(మొత్తం {total_news} వార్తలలో {start_index + 1} నుండి {min(end_index, total_news)} వరకు)\n--------------------------------------\n\n"
            send_long_message(CHAT_ID, report_header + safe_html_text(response_text), parse_mode='HTML')
    except Exception as e: 
        log(f"❌ AI Error: {e}", "ERROR")
        
# =========================
# 📊 2. X RSS SUMMARY (Gemini వాడబడింది)
# =========================
@bot.message_handler(commands=['summarytime'])
def smart_summary(message):
    args = message.text.split()
    hour = 6
    try:
        if len(args) > 1: hour = int(args[1])
    except: pass

    now = datetime.now(IST)
    target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if hour > now.hour: target_time = target_time - timedelta(days=1)

    filtered_news = [
        f"Source: {n['source']} | Title: {n['title']}" 
        for n in rss_news_store 
        if isinstance(n, dict) and n.get('type') == "X" and n.get('source') != "Redbox X" and n.get('time') >= target_time
    ]

    if not filtered_news:
        bot.reply_to(message, f"⚠️ {hour}:00 నుండి విశ్లేషించడానికి ఎటువంటి X RSS (NDTV/ET) వార్తలు లేవు.")
        return

    bot.send_message(message.chat.id, f"🔍 {hour}:00 నుండి వచ్చిన X RSS (NDTV/ET) వార్తలను AI విశ్లేషిస్తోంది...")
    rss_data = "\n".join(filtered_news[-100:])
    prompt = f"""
You are an expert financial and stock market analyst.
Analyze the provided news items and organize them STRICTLY into these 4 premium sections.

For sections 1, 2, and 3, you MUST separate each news item clearly using bullet points and professional formatting. Do NOT combine multiple news items into a single paragraph.

Use this EXACT structure for formatting:

1. 🚀 Stock Market & Corporate Analysis
──────────────────────
• <b>[Company Name - English]</b>
  <b>వార్త:</b> [Explain the news item in simple, brief Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

• <b>[Next Company Name - English]</b>
  <b>వార్త:</b> [Explain the next news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

2. 🇮🇳 National Business & Policy News
──────────────────────
• <b>[Topic Name - English/Telugu]</b>
  <b>వార్త:</b> [Explain national/policy news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral for Market]

3. 🌍 International Market & Global Trends
──────────────────────
• <b>[Global Event Name - English]</b>
  <b>వార్త:</b> [Explain global news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral]

4. 📊 Indian Market Outlook & Strategy
──────────────────────
• <b>మార్కెట్ దిశ:</b> [Bullish / Bearish / Sideways]
• <b>ముఖ్యమైన కారణాలు:</b> [Write main reasons in simple Telugu points]
• <b>ఫోకస్ చేయాల్సిన సెక్టార్లు:</b> [Sector names]
• <b>వాచ్‌లిస్ట్ స్టాక్స్:</b> [Stocks to watch today]

CRITICAL RULES:
- Output MUST be fully in Telugu prose (except for company/topic names, impact words, and stock tickers).
- EVERY SINGLE NEWS ITEM MUST BE A SEPARATE BULLET POINT (•).
- Add a proper blank line between two news items so it looks clean.
- Do NOT use markdown stars (*). ONLY use <b> and <code> HTML tags for formatting.
- Remove duplicate or repetitive news.

NEWS DATA:
{rss_data}
"""
    try:
        response_text = ask_gemini_raw(prompt)
        if response_text:
            report_header = f"📊 <b>Smart AI Analysis (Only X RSS - NDTV & ET NOW)</b>\n⏰ సమయం: {target_time.strftime('%d %b, %H:%M')} నుండి\n--------------------------------------\n\n"
            send_long_message(message.chat.id, report_header + safe_html_text(response_text), parse_mode='HTML')
    except Exception as e: log(f"❌ AI Error: {e}", "ERROR")

# =========================
# 📊 3. REDBOX ONLY SUMMARY (Gemini వాడబడింది)
# =========================
@bot.message_handler(commands=['summaryred'])
def redbox_summary(message):
    args = message.text.split()
    hour = 6
    try:
        if len(args) > 1: hour = int(args[1])
    except: pass

    now = datetime.now(IST)
    target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if hour > now.hour: target_time = target_time - timedelta(days=1)

    filtered_news = [
        f"Title: {n['title']}" 
        for n in rss_news_store 
        if isinstance(n, dict) and n.get('source') == "Redbox X" and n.get('time') >= target_time
    ]

    if not filtered_news:
        bot.reply_to(message, f"⚠️ {hour}:00 నుండి విశ్లేషించడానికి ఎటువంటి Redbox వార్తలు లేవు.")
        return

    bot.send_message(message.chat.id, f"🚩 {hour}:00 నుండి వచ్చిన Redbox ఫ్లాష్ వార్తలను AI విశ్లేషిస్తోంది...")
    rss_data = "\n".join(filtered_news[-100:])
    prompt = f"""
You are an expert financial and stock market analyst.
Analyze the provided news items and organize them STRICTLY into these 4 premium sections.

For sections 1, 2, and 3, you MUST separate each news item clearly using bullet points and professional formatting. Do NOT combine multiple news items into a single paragraph.

Use this EXACT structure for formatting:

1. 🚀 Stock Market & Corporate Analysis
──────────────────────
• <b>[Company Name - English]</b>
  <b>వార్త:</b> [Explain the news item in simple, brief Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

• <b>[Next Company Name - English]</b>
  <b>వార్త:</b> [Explain the next news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Bullish / Bearish / Neutral]

2. 🇮🇳 National Business & Policy News
──────────────────────
• <b>[Topic Name - English/Telugu]</b>
  <b>వార్త:</b> [Explain national/policy news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral for Market]

3. 🌍 International Market & Global Trends
──────────────────────
• <b>[Global Event Name - English]</b>
  <b>వార్త:</b> [Explain global news briefly in Telugu]
  <b>ఇంపాక్ట్:</b> [Positive / Negative / Neutral]

4. 📊 Indian Market Outlook & Strategy
──────────────────────
• <b>మార్కెట్ దిశ:</b> [Bullish / Bearish / Sideways]
• <b>ముఖ్యమైన కారణాలు:</b> [Write main reasons in simple Telugu points]
• <b>ఫోకస్ చేయాల్సిన సెక్టార్లు:</b> [Sector names]
• <b>వాచ్‌లిస్ట్ స్టాక్స్:</b> [Stocks to watch today]

CRITICAL RULES:
- Output MUST be fully in Telugu prose (except for company/topic names, impact words, and stock tickers).
- EVERY SINGLE NEWS ITEM MUST BE A SEPARATE BULLET POINT (•).
- Add a proper blank line between two news items so it looks clean.
- Do NOT use markdown stars (*). ONLY use <b> and <code> HTML tags for formatting.
- Remove duplicate or repetitive news.

NEWS DATA:
{rss_data}
"""
    try:
        response_text = ask_gemini_raw(prompt)
        if response_text:
            report_header = f"🚩 <b>Smart AI Analysis (ONLY REDBOX)</b>\n⏰ సమయం: {target_time.strftime('%d %b, %H:%M')} నుండి\n--------------------------------------\n\n"
            send_long_message(message.chat.id, report_header + safe_html_text(response_text), parse_mode='HTML')
    except Exception as e: log(f"❌ AI Error: {e}", "ERROR")

# --- OTHER COMMANDS (/list, /get, /getred, /getx) ---
@bot.message_handler(commands=['list'])
def list_news(message):
    only_normal = [n for n in rss_news_store if isinstance(n, dict) and n.get('type') == "NORMAL"]
    if not only_normal:
        bot.reply_to(message, "❌ ప్రస్తుతం ఏ Normal RSS వార్తలు లేవు.")
        return
    args = message.text.split()
    page = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
    per_page = 50
    total_news = len(only_normal)
    total_pages = (total_news + per_page - 1) // per_page
    reversed_store = list(reversed(only_normal))
    start = (page - 1) * per_page
    page_news = reversed_store[start:start + per_page]
    response = f"📋 <b>ఇటీవలి వార్తలు (Normal RSS) - పేజీ {page}/{total_pages}</b>\n📊 <b>మొత్తం వార్తలు:</b> {total_news}\n\n"
    for i, news in enumerate(page_news, start + 1):
        g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={news['link']}"
        response += f'{i}. {safe_html_text(news["title"])} <a href="{safe_html_url(g_trans_url)}">[తెలుగు]</a> | <a href="{safe_html_url(news["link"])}">[Original]</a>\n\n'
    response += f"📌 తదుపరి పేజీ: /list {page + 1}\n"
    send_long_message(CHAT_ID, response, parse_mode='HTML')

@bot.message_handler(commands=['get'])
def get_normal_rss_by_time(message):
    args = message.text.split()
    if len(args) < 2: return
    try:
        hour = int(args[1])
        now = datetime.now(IST)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour > now.hour: target_time = target_time - timedelta(days=1)
        filtered_news = [n for n in rss_news_store if isinstance(n, dict) and n.get('type') == "NORMAL" and n.get('time') >= target_time]
        if not filtered_news: return
        report = f"🕒 <b>Normal RSS వార్తలు ({target_time.strftime('%d-%m %H:%M')} నుండి):</b>\n📊 <b>మొత్తం:</b> {len(filtered_news)}\n\n"
        for i, n in enumerate(filtered_news, 1):
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            report += f'{i}. [{n["time"].strftime("%H:%M")}] <b>{safe_html_text(n["title"])}</b>\n🌐 {safe_html_text(n["source"])} | <a href="{safe_html_url(g_trans_url)}">తెలుగు</a> | <a href="{safe_html_url(n["link"])}">Original</a>\n\n'
        send_long_message(CHAT_ID, report, parse_mode='HTML')
    except: pass

@bot.message_handler(commands=['getred'])
def get_redbox_by_time(message):
    args = message.text.split()
    if len(args) < 2: return
    try:
        hour = int(args[1])
        now = datetime.now(IST)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour > now.hour: target_time = target_time - timedelta(days=1)
        filtered_news = [n for n in rss_news_store if isinstance(n, dict) and n.get('source') == "Redbox X" and n.get('time') >= target_time]
        if not filtered_news: return
        report = f"🚩 <b>Redbox వార్తలు ({target_time.strftime('%d-%m %H:%M')} నుండి):</b>\n📊 <b>మొత్తం:</b> {len(filtered_news)}\n\n"
        for i, n in enumerate(filtered_news, 1):
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            report += f'{i}. [{n["time"].strftime("%H:%M")}] <b>{safe_html_text(n["title"])}</b>\n🔗 <a href="{safe_html_url(g_trans_url)}">తెలుగు</a> | <a href="{safe_html_url(n["link"])}">Original</a>\n\n'
        send_long_message(message.chat.id, report, parse_mode='HTML')
    except: pass

@bot.message_handler(commands=['getx'])
def get_xrss_by_time(message):
    args = message.text.split()
    if len(args) < 2: return
    try:
        hour = int(args[1])
        now = datetime.now(IST)
        target_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour > now.hour: target_time = target_time - timedelta(days=1)
        filtered_news = [n for n in rss_news_store if isinstance(n, dict) and n.get('type') == "X" and n.get('source') != "Redbox X" and n.get('time') >= target_time]
        if not filtered_news: return
        report = f"🐦 <b>X RSS వార్తలు ({target_time.strftime('%d-%m %H:%M')} నుండి):</b>\n📊 <b>మొత్తం:</b> {len(filtered_news)}\n\n"
        for i, n in enumerate(filtered_news, 1):
            g_trans_url = f"https://translate.google.com/translate?sl=en&tl=te&u={n['link']}"
            report += f'{i}. [{n["time"].strftime("%H:%M")}] <b>{safe_html_text(n["title"])}</b>\n🌐 {safe_html_text(n["source"])} | <a href="{safe_html_url(g_trans_url)}">తెలుగు</a> | <a href="{safe_html_url(n["link"])}">Original</a>\n\n'
        send_long_message(message.chat.id, report, parse_mode='HTML')
    except: pass

if __name__ == "__main__":
    threading.Thread(target=run_server).start()
    threading.Thread(target=fetch_normal_rss, daemon=True).start()
    threading.Thread(target=fetch_x_rss, daemon=True).start()
    threading.Thread(target=hourly_command_alerts_loop, daemon=True).start()
    
    # ఆటోమేటిక్ AI ఫిల్టర్ లూప్
    threading.Thread(target=half_hourly_market_pulse_loop, daemon=True).start()
    
    log("🚀 BOT RUNNING! LIVE ALERTS & 30-MIN AI PULSE ARE NOW ACTIVE!")
    while True:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except Exception as e:
            log(f"⚠️ Connection Lost: {e}", "WARNING")
            time.sleep(10)