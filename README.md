# Summer 2027 Family Flight Deal Agent

An automated AI flight price tracker built with **Google Gemini (`gemini-3.8-flash`)** and **SerpApi's Google Flights API**. Designed specifically for a family of 4 (**2 adults + 2 children, ages 5 and 7**) flying:

1. **Open-Jaw Multi-City:** Seoul (`ICN`) -> Boston (`BOS`) in mid-June 2027, returning Denver (`DEN`) -> Seoul (`ICN`) in early August 2027.
2. **Domestic Nonstop:** Boston (`BOS`) -> Denver (`DEN`) after July 4, 2027.

---

## Package Contents

- `flight_agent.py` — Main AI agent with automatic tool calling, family-friendly layover filtering, deterministic price-drop detection, and Telegram/Gmail alerts.
- `requirements.txt` — Python dependencies (`google-genai`, `requests`).
- `.github/workflows/check_flights.yml` — GitHub Actions workflow to run the agent automatically twice per day at zero server cost.
- `.env.example` — Environment variable template for local testing.

---

## Step 1: Get Your Free API Keys

1. **Google Gemini API Key:**
   - Go to [Google AI Studio](https://aistudio.google.com/) and click **Get API key**.
2. **SerpApi Key:**
   - Sign up at [SerpApi](https://serpapi.com/) and copy your API key from the dashboard.
   - *Tip:* Free accounts include monthly searches, and identical queries cached within 1 hour do not count against your quota.
3. **Telegram Bot (Optional, Recommended for Instant Phone Alerts):**
   - Open Telegram and message `@BotFather` with `/newbot` to receive your `TELEGRAM_BOT_TOKEN`.
   - Send a message to your new bot, then message `@userinfobot` to copy your numeric `TELEGRAM_CHAT_ID`.
4. **Gmail Alerts (Optional Alternative to Telegram):**
   - Enable 2-Step Verification on your Google Account, generate a 16-character **App Password**, and set `GMAIL_USER`, `GMAIL_APP_PASSWORD`, and `ALERT_EMAIL_TO`.

---

## Step 2: Test Locally on Your Computer

1. Extract this ZIP archive and open a terminal inside the folder.
2. Install Python 3.10+ dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set your environment variables (macOS/Linux example):
   ```bash
   export SERPAPI_API_KEY="your_serpapi_key"
   export GEMINI_API_KEY="your_gemini_key"
   export TELEGRAM_BOT_TOKEN="your_bot_token"
   export TELEGRAM_CHAT_ID="your_chat_id"
   ```
4. Run the agent:
   ```bash
   python flight_agent.py
   ```
   On the first run, it will create `price_history.json`, print the best kid-friendly routings for all 4 passengers, and send an initial baseline alert.

---

## Step 3: Automate 24/7 with GitHub Actions (Free)

1. Create a **private** repository on GitHub (e.g., `family-flight-agent`).
2. Upload all files from this ZIP archive, preserving the `.github/workflows/check_flights.yml` folder path.
3. Add your secrets in GitHub:
   - Go to **Settings -> Secrets and variables -> Actions -> New repository secret**.
   - Add `SERPAPI_API_KEY` and `GEMINI_API_KEY` (required).
   - Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (and/or Gmail secrets).
4. Enable workflow write permissions so the bot can update `price_history.json`:
   - Go to **Settings -> Actions -> General -> Workflow permissions**.
   - Select **Read and write permissions** and click **Save**.
5. Test immediately:
   - Go to the **Actions** tab, select **Family Flight Deal Agent**, and click **Run workflow**.

---

## Step 4: Customizing Dates & Price Targets

Edit the top of `flight_agent.py` (or set repository variables) to adjust:
- `OPEN_JAW_CANDIDATES`: Default `[("2027-06-15", "2027-08-03"), ("2027-06-16", "2027-08-04")]`
- `DOMESTIC_CANDIDATE_DATES`: Default `["2027-07-07", "2027-07-08"]`
- `TARGET_OPEN_JAW_USD`: Default `6800` (total USD for 2 adults + 2 kids)
- `TARGET_DOMESTIC_USD`: Default `700` (total USD for 4 nonstop tickets)
