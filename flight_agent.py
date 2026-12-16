"""
Summer 2027 Family Flight Deal Agent (Seoul ICN -> Boston BOS -> Denver DEN -> Seoul ICN)
Monitors live Google Flights fares for 2 adults + 2 children (ages 5 & 7) via SerpApi
and uses Gemini (gemini-3.8-flash) to evaluate kid-friendly routings and alert on price drops.
"""

import json
import os
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
import requests
from google import genai
from google.genai import types

# --- CONFIGURATION FOR YOUR FAMILY OF 4 (2 ADULTS + AGES 5 & 7) ---
SERPAPI_KEY = os.environ["SERPAPI_API_KEY"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

# Optional Telegram alert credentials
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Optional Gmail SMTP alert credentials
GMAIL_USER = os.getenv("GMAIL_USER")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO")

# Candidate mid-week date pairs (YYYY-MM-DD)
OPEN_JAW_CANDIDATES = [
    ("2027-06-15", "2027-08-03"),
    ("2027-06-16", "2027-08-04"),
]
DOMESTIC_CANDIDATE_DATES = [
    "2027-07-07",
    "2027-07-08",
]

# Target alert thresholds (Total USD for all 4 passengers)
TARGET_OPEN_JAW_USD = int(os.getenv("TARGET_OPEN_JAW_USD", "6800"))   # ICN->BOS + DEN->ICN
TARGET_DOMESTIC_USD = int(os.getenv("TARGET_DOMESTIC_USD", "700"))    # BOS->DEN nonstop

HISTORY_FILE = Path("price_history.json")
LATEST_PRICES = {
    "open_jaw_min_usd": None,
    "domestic_min_usd": None,
}


def search_transpacific_open_jaw(outbound_date: str, return_date: str) -> str:
    """Searches Google Flights for a 4-passenger (2 adults, 2 kids) multi-city
    open-jaw ticket: ICN -> BOS and DEN -> ICN.

    Args:
        outbound_date: Date for ICN -> BOS in YYYY-MM-DD format (e.g. '2027-06-15').
        return_date: Date for DEN -> ICN in YYYY-MM-DD format (e.g. '2027-08-03').
    """
    multi_city = [
        {"departure_id": "ICN", "arrival_id": "BOS", "date": outbound_date},
        {"departure_id": "DEN", "arrival_id": "ICN", "date": return_date},
    ]
    params = {
        "engine": "google_flights",
        "type": "3",  # Multi-city
        "multi_city_json": json.dumps(multi_city),
        "adults": "2",
        "children": "2",
        "currency": "USD",
        "hl": "en",
        "sort_by": "2",  # Sort by lowest price
        "deep_search": "true",
        "api_key": SERPAPI_KEY,
    }
    resp = requests.get("https://serpapi.com/search", params=params, timeout=45)
    resp.raise_for_status()
    data = resp.json()

    flights = data.get("best_flights", []) + data.get("other_flights", [])
    trimmed = []
    for f in flights[:6]:
        price = f.get("price")
        if isinstance(price, (int, float)):
            cur_min = LATEST_PRICES["open_jaw_min_usd"]
            if cur_min is None or price < cur_min:
                LATEST_PRICES["open_jaw_min_usd"] = int(price)

        legs = [
            f"{seg.get('airline')} {seg.get('flight_number')} "
            f"({seg['departure_airport']['id']}->{seg['arrival_airport']['id']}, "
            f"{seg.get('duration')}m)"
            for seg in f.get("flights", [])
        ]
        layovers = [
            f"{lay.get('id')} ({lay.get('duration')}m)"
            for lay in f.get("layovers", [])
        ]
        trimmed.append({
            "route": f"ICN->BOS ({outbound_date}) / DEN->ICN ({return_date})",
            "total_price_4_pax_usd": price,
            "total_duration_min": f.get("total_duration"),
            "segments": legs,
            "layovers": layovers,
        })
    return json.dumps(trimmed)


def search_bos_den_nonstop(flight_date: str) -> str:
    """Searches Google Flights for a 4-passenger (2 adults, 2 kids) nonstop
    one-way flight from Boston (BOS) to Denver (DEN).

    Args:
        flight_date: Date in YYYY-MM-DD format (e.g. '2027-07-07').
    """
    params = {
        "engine": "google_flights",
        "type": "2",  # One-way
        "departure_id": "BOS",
        "arrival_id": "DEN",
        "outbound_date": flight_date,
        "stops": "1",  # Nonstop only
        "adults": "2",
        "children": "2",
        "currency": "USD",
        "hl": "en",
        "sort_by": "2",
        "deep_search": "true",
        "api_key": SERPAPI_KEY,
    }
    resp = requests.get("https://serpapi.com/search", params=params, timeout=45)
    resp.raise_for_status()
    data = resp.json()

    flights = data.get("best_flights", []) + data.get("other_flights", [])
    trimmed = []
    for f in flights[:6]:
        price = f.get("price")
        if isinstance(price, (int, float)):
            cur_min = LATEST_PRICES["domestic_min_usd"]
            if cur_min is None or price < cur_min:
                LATEST_PRICES["domestic_min_usd"] = int(price)

        segs = f.get("flights", [])
        trimmed.append({
            "route": f"BOS->DEN Nonstop ({flight_date})",
            "total_price_4_pax_usd": price,
            "airline": segs[0].get("airline") if segs else "Unknown",
            "flight_number": segs[0].get("flight_number") if segs else "",
            "departs": segs[0]["departure_airport"].get("time") if segs else "",
            "arrives": segs[0]["arrival_airport"].get("time") if segs else "",
        })
    return json.dumps(trimmed)


def load_history() -> dict:
    if HISTORY_FILE.exists():
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    return {
        "lowest_open_jaw_usd": None,
        "lowest_domestic_usd": None,
        "runs": [],
    }


def save_history(history: dict) -> None:
    HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")


def send_telegram_alert(message: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    resp = requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
        timeout=15,
    )
    resp.raise_for_status()


def send_email_alert(subject: str, body: str) -> None:
    if not (GMAIL_USER and GMAIL_APP_PASSWORD and ALERT_EMAIL_TO):
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = GMAIL_USER
    msg["To"] = ALERT_EMAIL_TO
    msg.set_content(body)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
        smtp.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        smtp.send_message(msg)


def run_agent() -> None:
    history = load_history()
    prev_open_jaw = history.get("lowest_open_jaw_usd")
    prev_domestic = history.get("lowest_domestic_usd")

    client = genai.Client(api_key=GEMINI_API_KEY)

    system_instruction = (
        "You are an expert family travel flight-deal analyst for a family of 4 "
        "(2 adults + children ages 5 and 7). Use the provided flight search tools "
        "to check all candidate mid-week dates. Evaluate itineraries strictly for "
        "kid-friendliness: prefer nonstop ICN->BOS (Korean Air/Delta), avoid return "
        "layovers shorter than 120 minutes or longer than 240 minutes on DEN->ICN, "
        "and highlight total USD prices for all 4 travelers."
    )

    open_jaw_lines = "\n".join(
        f"       - Outbound {out_d} & Return {ret_d}"
        for out_d, ret_d in OPEN_JAW_CANDIDATES
    )
    domestic_lines = "\n".join(
        f"       - {dom_d}" for dom_d in DOMESTIC_CANDIDATE_DATES
    )

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prompt = f"""
    Run a flight price check today ({today_str}):
    1. Check open-jaw multi-city fares (ICN->BOS + DEN->ICN) for:
{open_jaw_lines}
    2. Check nonstop BOS->DEN one-way fares for:
{domestic_lines}

    Previous lowest recorded prices (USD for all 4 travelers):
    - Open-Jaw (ICN-BOS / DEN-ICN): {prev_open_jaw}
    - Domestic Nonstop (BOS-DEN): {prev_domestic}
    Target thresholds: Open-Jaw <= ${TARGET_OPEN_JAW_USD}, Domestic <= ${TARGET_DOMESTIC_USD}.

    Return a concise, scannable report with:
    - Best Open-Jaw option (dates, airline, layover airport/minutes, total USD for 4)
    - Best BOS->DEN nonstop option (date, airline, departure time, total USD for 4)
    - Brief booking recommendation for ages 5 and 7.
    """

    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[search_transpacific_open_jaw, search_bos_den_nonstop],
            temperature=0.2,
        ),
    )

    report = response.text or "No report generated."
    cur_open_jaw = LATEST_PRICES["open_jaw_min_usd"]
    cur_domestic = LATEST_PRICES["domestic_min_usd"]

    alerts_triggered = []
    if cur_open_jaw is not None:
        if prev_open_jaw is None or cur_open_jaw < prev_open_jaw:
            history["lowest_open_jaw_usd"] = cur_open_jaw
            alerts_triggered.append(f"New Open-Jaw Low: ${cur_open_jaw:,}")
        if cur_open_jaw <= TARGET_OPEN_JAW_USD:
            alerts_triggered.append(
                f"Open-Jaw hit target <= ${TARGET_OPEN_JAW_USD:,} (${cur_open_jaw:,})"
            )

    if cur_domestic is not None:
        if prev_domestic is None or cur_domestic < prev_domestic:
            history["lowest_domestic_usd"] = cur_domestic
            alerts_triggered.append(f"New BOS->DEN Nonstop Low: ${cur_domestic:,}")
        if cur_domestic <= TARGET_DOMESTIC_USD:
            alerts_triggered.append(
                f"BOS->DEN hit target <= ${TARGET_DOMESTIC_USD:,} (${cur_domestic:,})"
            )

    history["runs"].append({
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "open_jaw_min_usd": cur_open_jaw,
        "domestic_min_usd": cur_domestic,
        "alerts": alerts_triggered,
        "summary": report[:600],
    })
    history["runs"] = history["runs"][-60:]
    save_history(history)

    header = f"Summer 2027 Family Flight Watch ({today_str})"
    status_line = (
        "ALERTS: " + " | ".join(alerts_triggered)
        if alerts_triggered
        else f"Status: Tracking (Best Open-Jaw: ${cur_open_jaw}, Best BOS-DEN: ${cur_domestic})"
    )
    full_message = f"{header}\n{status_line}\n\n{report}"
    print(full_message)

    if alerts_triggered:
        send_telegram_alert(full_message)
        send_email_alert(f"Flight Alert: {alerts_triggered[0]}", full_message)


if __name__ == "__main__":
    run_agent()
