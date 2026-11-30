# -*- coding: utf-8 -*-
"""
OmniGame – Gamifizierte Tagesroutine im Mittelerde-Fantasy-Stil (Streamlit App)
Start lokal: streamlit run app.py
"""

import copy
from datetime import datetime, timedelta
import hmac
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

# ---------------------------------------------------------------------------
# Seitenkonfiguration (alles auf einer einzigen Hauptseite)
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="OmniGame – Chronik von Mittelerde",
    page_icon="💍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

SAVE_FILE = Path("omnigame_save.json")


def get_now() -> datetime:
    """Aktuelle Uhrzeit in deutscher Zeitzone (Europe/Berlin) für exakten 00:00-Uhr-Reset."""
    try:
        return datetime.now(ZoneInfo("Europe/Berlin"))
    except Exception:
        return datetime.now()


def get_today_str() -> str:
    return get_now().strftime("%Y-%m-%d")


def get_time_until_midnight() -> str:
    now = get_now()
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    delta = tomorrow - now
    total_minutes = max(0, int(delta.total_seconds() // 60))
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}h {minutes:02d}m"


def clean_html(raw_html: str) -> str:
    """Entfernt führende Einrückungen pro Zeile, damit Markdown HTML nie als Codeblock rendert."""
    return "\n".join(line.lstrip() for line in raw_html.splitlines() if line.strip())


# ---------------------------------------------------------------------------
# Spieldaten: Rollen, Aufgaben & Belohnungen
# ---------------------------------------------------------------------------
ROLES = [
    {
        "key": "kaufmann",
        "title": "Drachenzähmender Kaufmann",
        "subtitle": "Turm aus dunklem Obsidian & Drachenfeuer",
        "icon": "🐉",
        "theme": "fire",
        "quests": [
            {"id": "k_termin", "name": "Einen Termin legen", "xp": 5, "repeatable": True},
            {"id": "k_kunde", "name": "Kunden abschließen", "xp": 15, "repeatable": True},
            {"id": "k_training", "name": "Training abhalten", "xp": 5, "repeatable": True},
            {"id": "k_omnitask", "name": "OmniTask Aufgabe abschließen", "xp": 5, "repeatable": True},
            {"id": "k_lernzyklus", "name": "Lernzyklus finalisieren", "xp": 5, "repeatable": False},
        ],
    },
    {
        "key": "ritter",
        "title": "Goldener Ritter",
        "subtitle": "Turm aus strahlendem Königsgold",
        "icon": "⚔️",
        "theme": "gold",
        "quests": [
            {"id": "r_privat", "name": "Private Erledigungen", "xp": 5, "repeatable": True},
            {"id": "r_haushalt", "name": "Zwei Aufgaben im Haushalt", "xp": 5, "repeatable": False},
            {"id": "r_sophie", "name": "Sophie Kompliment machen", "xp": 5, "repeatable": False},
            {"id": "r_mahlzeit", "name": "Gemeinsame Mahlzeit", "xp": 5, "repeatable": False},
            {"id": "r_mutti", "name": "Mutti anrufen", "xp": 5, "repeatable": False},
        ],
    },
    {
        "key": "gelehrter",
        "title": "Redegewandter Gelehrter",
        "subtitle": "Turm aus edlem Elfenbein",
        "icon": "📜",
        "theme": "ivory",
        "quests": [
            {"id": "g_lernkarten", "name": "30 Lernkarten oder Neues Thema", "xp": 5, "repeatable": False},
            {"id": "g_upload", "name": "Neues Thema hochladen", "xp": 5, "repeatable": False},
            {"id": "g_wort", "name": "Wort des Tages verwenden", "xp": 5, "repeatable": False},
            {"id": "g_englisch", "name": "Kurzdialog auf Englisch", "xp": 5, "repeatable": False},
        ],
    },
    {
        "key": "alchemist",
        "title": "Bronzener Alchemist",
        "subtitle": "Turm aus geschmiedeter Bronze",
        "icon": "⚗️",
        "theme": "bronze",
        "quests": [
            {"id": "a_aufstehen", "name": "7.00Uhr Aufstehen", "xp": 10, "repeatable": False},
            {"id": "a_schritte", "name": "10000 Schritte", "xp": 5, "repeatable": False},
            {"id": "a_training", "name": "Ein Training", "xp": 5, "repeatable": False},
            {"id": "a_ernaehrung", "name": "Ernährung einhalten", "xp": 5, "repeatable": False},
            {"id": "a_schlafen", "name": "23.50Uhr Schlafen", "xp": 5, "repeatable": False},
        ],
    },
]

REWARDS = [
    {
        "id": "gaming_1h",
        "title": "1h Gaming",
        "price_text": "3 Gold oder 30 Silber",
        "cost_silver": 30,
        "icon": "🎮",
    },
    {
        "id": "gaming_5h",
        "title": "5h Gaming",
        "price_text": "12 Gold oder 120 Silber",
        "cost_silver": 120,
        "icon": "🕹️",
    },
    {
        "id": "free_day",
        "title": "Ein freier Tag",
        "price_text": "25 Gold",
        "cost_silver": 250,
        "icon": "👑",
    },
]


# ---------------------------------------------------------------------------
# Mathematische Spielregeln
# ---------------------------------------------------------------------------
def domain_xp_needed(floor_level: int) -> int:
    """
    Level 1 = 15 XP, Level 2 = 20 XP, Level 3 = 25 XP ...
    Formel für Etage k (k >= 1): 10 + 5 * k XP.
    """
    return 10 + 5 * max(1, int(floor_level))


def default_state() -> dict:
    return {
        "overall_level": 0,
        "overall_xp": 0,
        "silver_total": 0,  # 10 Silber = 1 Gold
        "last_reset_date": get_today_str(),
        "completed_today": {},  # quest_id -> Anzahl heute abgeschlossen
        "domains": {
            role["key"]: {"level": 0, "xp": 0}
            for role in ROLES
        },
        "redeemed_log": [],
    }


def normalize_state(data: dict) -> dict:
    base = default_state()
    if not isinstance(data, dict):
        return base
    base["overall_level"] = int(data.get("overall_level", 0))
    base["overall_xp"] = int(data.get("overall_xp", 0))
    base["silver_total"] = max(0, int(data.get("silver_total", 0)))
    base["last_reset_date"] = str(data.get("last_reset_date", get_today_str()))
    if isinstance(data.get("completed_today"), dict):
        base["completed_today"] = {
            str(k): int(v) for k, v in data["completed_today"].items() if int(v) > 0
        }
    if isinstance(data.get("domains"), dict):
        for role in ROLES:
            rk = role["key"]
            if isinstance(data["domains"].get(rk), dict):
                base["domains"][rk]["level"] = max(0, int(data["domains"][rk].get("level", 0)))
                base["domains"][rk]["xp"] = max(0, int(data["domains"][rk].get("xp", 0)))
    if isinstance(data.get("redeemed_log"), list):
        base["redeemed_log"] = data["redeemed_log"][-20:]
    return base


def load_state() -> dict:
    if SAVE_FILE.exists():
        try:
            raw = json.loads(SAVE_FILE.read_text(encoding="utf-8"))
            return normalize_state(raw)
        except Exception:
            pass
    return default_state()


def save_state(state: dict) -> None:
    try:
        tmp_file = SAVE_FILE.with_suffix(".tmp")
        tmp_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_file.replace(SAVE_FILE)
    except Exception:
        pass


def check_daily_reset(state: dict) -> bool:
    """Setzt einmalige und tägliche Zähler um 00:00 Uhr automatisch zurück."""
    today = get_today_str()
    if state.get("last_reset_date") != today:
        state["completed_today"] = {}
        state["last_reset_date"] = today
        save_state(state)
        return True
    return False


def complete_quest(state: dict, role_key: str, quest: dict) -> list[str]:
    """Verarbeitet den Abschluss einer Aufgabe inklusive Level-Ups, Münzen & Boni."""
    qid = quest["id"]
    count_today = int(state["completed_today"].get(qid, 0))
    if not quest["repeatable"] and count_today >= 1:
        return []

    xp_gain = int(quest["xp"])
    notifications = []

    # Tageszähler erhöhen
    state["completed_today"][qid] = count_today + 1

    # 1 XP = 1 Silber in der Schatztruhe
    state["silver_total"] += xp_gain

    # Gesamtlevel-Fortschritt (stets 100 XP pro Level; alle 5 Gesamtlevel +5 Gold = +50 Silber)
    state["overall_xp"] += xp_gain
    while state["overall_xp"] >= 100:
        state["overall_xp"] -= 100
        state["overall_level"] += 1
        notifications.append(f"🔥 Gesamtlevel {state['overall_level']} erreicht!")
        if state["overall_level"] % 5 == 0:
            state["silver_total"] += 50  # 5 Gold = 50 Silber
            notifications.append(
                f"👑 Meilenstein Gesamtlevel {state['overall_level']}: +5 Gold Bonus in die Schatztruhe!"
            )

    # Bereichs-/Turm-Fortschritt (Level k benötigt 10 + 5*k XP; alle 5 Level +30 Bonus-XP)
    role_title = next(r["title"] for r in ROLES if r["key"] == role_key)
    dom = state["domains"][role_key]
    dom["xp"] += xp_gain

    while True:
        target_floor = dom["level"] + 1
        needed = domain_xp_needed(target_floor)
        if dom["xp"] >= needed:
            dom["xp"] -= needed
            dom["level"] += 1
            notifications.append(f"🏰 {role_title}: Etage {dom['level']} erklommen!")
            if dom["level"] % 5 == 0:
                dom["xp"] += 30
                state["silver_total"] += 30
                notifications.append(
                    f"✨ Prunk-Etage {dom['level']} ({role_title}): +30 Bonus-XP & +30 Silber!"
                )
        else:
            break

    notifications.insert(0, f"⚔️ +{xp_gain} XP & +{xp_gain} Silber für „{quest['name']}“")
    save_state(state)
    return notifications


def redeem_reward(state: dict, reward: dict) -> tuple[bool, str]:
    """Zieht den Preis einer Belohnung aus der Schatztruhe ab."""
    cost = int(reward["cost_silver"])
    if state["silver_total"] < cost:
        return False, "Nicht genügend Gold und Silber in der Schatztruhe!"

    state["silver_total"] -= cost
    timestamp = get_now().strftime("%d.%m.%Y %H:%M")
    state["redeemed_log"].append(
        {"title": reward["title"], "price": reward["price_text"], "time": timestamp}
    )
    state["redeemed_log"] = state["redeemed_log"][-20:]
    save_state(state)
    return True, f"{reward['icon']} Belohnung eingelöst: „{reward['title']}“ ({reward['price_text']})"


# ---------------------------------------------------------------------------
# Optionaler Passwortschutz (über Streamlit Secrets: APP_PASSWORD = "...")
# ---------------------------------------------------------------------------
def get_configured_password() -> str | None:
    env_pw = os.environ.get("APP_PASSWORD")
    if env_pw:
        return str(env_pw)
    try:
        if "APP_PASSWORD" in st.secrets:
            return str(st.secrets["APP_PASSWORD"])
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Herr-der-Ringe CSS Design & Visuelle Komponenten (Stein & weißes Ithildin-Licht)
# ---------------------------------------------------------------------------
def inject_lotr_css() -> None:
    css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700;900&family=Crimson+Text:ital,wght@0,400;0,600;0,700;1,400&display=swap');

    :root {
        --stone-deep: #0b0d11;
        --stone-panel: #151921;
        --stone-carved: #1d222d;
        --ithildin-white: #f4f8ff;
        --ithildin-silver: #cbd8e8;
        --ithildin-dim: #7b8ba1;
        --text-stone-light: #eef3f9;
        --text-stone-muted: #a7b5c6;
    }

    .stApp {
        background:
            radial-gradient(circle at 50% 0%, rgba(226, 240, 255, 0.13) 0%, transparent 48%),
            radial-gradient(circle at 18% 35%, rgba(203, 216, 232, 0.07) 0%, transparent 42%),
            radial-gradient(circle at 82% 65%, rgba(226, 240, 255, 0.06) 0%, transparent 42%),
            linear-gradient(180deg, #0a0c10 0%, #131720 50%, #090b0f 100%);
        color: var(--text-stone-light);
        font-family: 'Crimson Text', Georgia, serif;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
    }

    .block-container {
        padding-top: 1.4rem !important;
        padding-bottom: 3rem !important;
        max-width: 1420px !important;
    }

    h1, h2, h3, h4, .lotr-font {
        font-family: 'Cinzel', Georgia, serif !important;
        letter-spacing: 0.04em;
    }

    /* Kopfbereich im Stil des Tors von Moria (gemeißelter Stein & weißes Ithildin-Licht) */
    .omni-hero {
        background:
            radial-gradient(circle at 50% 0%, rgba(235, 245, 255, 0.12) 0%, transparent 65%),
            linear-gradient(180deg, rgba(31, 36, 46, 0.96) 0%, rgba(17, 20, 27, 0.98) 100%);
        border: 2px solid rgba(226, 238, 252, 0.68);
        border-radius: 14px;
        padding: 18px 24px 22px 24px;
        box-shadow: 0 0 28px rgba(215, 234, 255, 0.22), inset 0 0 24px rgba(0, 0, 0, 0.8);
        margin-bottom: 22px;
        position: relative;
    }

    .omni-title-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 10px;
        margin-bottom: 12px;
    }

    .omni-brand-group {
        display: flex;
        align-items: center;
        gap: 12px;
    }

    .omni-main-title {
        font-family: 'Cinzel', serif;
        font-size: 1.95rem;
        font-weight: 900;
        background: linear-gradient(180deg, #ffffff 0%, #e4eef9 58%, #9fb1c6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        filter: drop-shadow(0 0 10px rgba(226, 240, 255, 0.45));
        margin: 0;
        line-height: 1.15;
    }

    .omni-reset-pill {
        font-family: 'Cinzel', serif;
        font-size: 0.82rem;
        color: #edf4fc;
        background: rgba(226, 240, 255, 0.08);
        border: 1px solid rgba(226, 240, 255, 0.48);
        box-shadow: 0 0 12px rgba(226, 240, 255, 0.14);
        padding: 5px 12px;
        border-radius: 999px;
    }

    .overall-meta-row {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 8px;
        margin-bottom: 8px;
    }

    .overall-lvl-badge {
        font-family: 'Cinzel', serif;
        font-size: 1.25rem;
        font-weight: 800;
        color: #ffae42;
        text-shadow: 0 0 12px rgba(255, 136, 0, 0.75);
    }

    .overall-xp-info {
        font-size: 1.02rem;
        color: #d7e2ef;
        font-weight: 600;
    }

    .orange-bar-track {
        width: 100%;
        height: 28px;
        background: #0d0907;
        border-radius: 999px;
        border: 1.5px solid #ff8c1a;
        box-shadow: 0 0 18px rgba(255, 115, 0, 0.55), inset 0 2px 8px rgba(0, 0, 0, 0.95);
        overflow: hidden;
        position: relative;
    }

    .orange-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #b83700 0%, #ff6a00 45%, #ff9d00 80%, #ffd269 100%);
        box-shadow: 0 0 22px rgba(255, 123, 0, 0.95), 0 0 40px rgba(255, 90, 0, 0.65);
        border-radius: 999px;
        transition: width 0.4s ease;
    }

    .orange-bar-label {
        position: absolute;
        inset: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: 'Cinzel', serif;
        font-size: 0.86rem;
        font-weight: 700;
        color: #fffaf0;
        text-shadow: 0 1px 4px #000, 0 0 8px #000;
        letter-spacing: 0.06em;
    }

    /* Pompöse platinfarbene Schatztruhe in gemeißelter Steinkammer */
    .treasury-box {
        background: radial-gradient(circle at 26% 35%, rgba(224, 242, 255, 0.16), rgba(18, 22, 29, 0.98) 72%);
        border: 2px solid rgba(226, 238, 252, 0.72);
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 0 28px rgba(215, 234, 255, 0.22), inset 0 0 22px rgba(0, 0, 0, 0.85);
        display: flex;
        align-items: center;
        gap: 20px;
        min-height: 196px;
    }

    .chest-svg-wrap {
        flex: 0 0 138px;
        display: flex;
        align-items: center;
        justify-content: center;
        filter: drop-shadow(0 0 16px rgba(215, 238, 255, 0.58));
    }

    .treasury-coins {
        flex: 1;
    }

    .treasury-heading {
        font-family: 'Cinzel', serif;
        font-size: 1.18rem;
        font-weight: 800;
        color: #f4f8ff;
        text-shadow: 0 0 10px rgba(226, 240, 255, 0.35);
        margin-bottom: 8px;
        letter-spacing: 0.05em;
    }

    .coin-grid {
        display: flex;
        gap: 14px;
        flex-wrap: wrap;
        margin-bottom: 8px;
    }

    .coin-pill-gold {
        background: linear-gradient(145deg, rgba(46, 40, 24, 0.92), rgba(22, 24, 30, 0.96));
        border: 1.5px solid #ffd700;
        border-radius: 10px;
        padding: 8px 14px;
        min-width: 118px;
        box-shadow: 0 0 14px rgba(255, 215, 0, 0.24);
    }

    .coin-pill-silver {
        background: linear-gradient(145deg, rgba(36, 42, 52, 0.92), rgba(20, 24, 31, 0.96));
        border: 1.5px solid #dbe6f4;
        border-radius: 10px;
        padding: 8px 14px;
        min-width: 118px;
        box-shadow: 0 0 14px rgba(219, 230, 244, 0.22);
    }

    .coin-val-gold {
        font-family: 'Cinzel', serif;
        font-size: 1.5rem;
        font-weight: 900;
        color: #ffd700;
        text-shadow: 0 0 12px rgba(255, 215, 0, 0.5);
        display: flex;
        align-items: center;
        gap: 8px;
        line-height: 1.1;
        margin-bottom: 3px;
    }

    .coin-val-silver {
        font-family: 'Cinzel', serif;
        font-size: 1.5rem;
        font-weight: 900;
        color: #f0f6fc;
        text-shadow: 0 0 10px rgba(240, 246, 252, 0.4);
        display: flex;
        align-items: center;
        gap: 8px;
        line-height: 1.1;
        margin-bottom: 3px;
    }

    .coin-lbl {
        font-size: 0.85rem;
        color: #b4c2d3;
        text-transform: uppercase;
        letter-spacing: 0.06em;
    }

    /* Händler-Karten aus gemeißeltem Stein & Sternenlicht */
    .shop-header {
        font-family: 'Cinzel', serif;
        font-size: 1.08rem;
        font-weight: 800;
        color: #f2f7ff;
        text-shadow: 0 0 10px rgba(226, 240, 255, 0.3);
        margin-bottom: 8px;
        letter-spacing: 0.04em;
    }

    .reward-card {
        background: linear-gradient(180deg, rgba(29, 34, 43, 0.96), rgba(17, 20, 27, 0.98));
        border: 1px solid rgba(210, 226, 245, 0.45);
        border-radius: 10px;
        padding: 10px 12px 6px 12px;
        text-align: center;
        margin-bottom: 6px;
        box-shadow: inset 0 0 14px rgba(0, 0, 0, 0.72), 0 0 12px rgba(215, 234, 255, 0.08);
    }

    .reward-title {
        font-family: 'Cinzel', serif;
        font-weight: 700;
        font-size: 0.95rem;
        color: #f5f9ff;
        margin-top: 2px;
    }

    .reward-cost {
        font-size: 0.88rem;
        color: #cfe0f5;
        font-weight: 600;
        margin-bottom: 4px;
    }

    /* Sektions-Trenner im Ithildin-Licht */
    .section-banner {
        font-family: 'Cinzel', serif;
        font-size: 1.35rem;
        font-weight: 800;
        text-align: center;
        color: #f5f9ff;
        margin: 26px 0 14px 0;
        padding-bottom: 8px;
        border-bottom: 1px solid rgba(226, 240, 255, 0.42);
        letter-spacing: 0.08em;
        text-shadow: 0 0 14px rgba(220, 238, 255, 0.45), 0 2px 10px rgba(0, 0, 0, 0.95);
    }

    /* Rollen-Kopfzeilen aus behauenem Stein mit dezentem Pfad-Akzent */
    .role-card-head {
        border-radius: 11px;
        padding: 12px 16px;
        margin-bottom: 8px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        background: linear-gradient(90deg, #1b2029 0%, #262d3a 100%);
        color: #f3f7fc !important;
    }

    .role-head-fire {
        border: 1.5px solid rgba(255, 138, 92, 0.68);
        box-shadow: 0 0 14px rgba(255, 110, 64, 0.18), inset 0 0 12px rgba(0, 0, 0, 0.5);
    }

    .role-head-gold {
        border: 1.5px solid rgba(255, 224, 102, 0.68);
        box-shadow: 0 0 14px rgba(255, 215, 0, 0.16), inset 0 0 12px rgba(0, 0, 0, 0.5);
    }

    .role-head-ivory {
        border: 1.5px solid rgba(248, 251, 255, 0.82);
        box-shadow: 0 0 16px rgba(235, 245, 255, 0.25), inset 0 0 12px rgba(0, 0, 0, 0.5);
    }

    .role-head-bronze {
        border: 1.5px solid rgba(224, 154, 92, 0.68);
        box-shadow: 0 0 14px rgba(205, 127, 50, 0.18), inset 0 0 12px rgba(0, 0, 0, 0.5);
    }

    .role-head-title {
        font-family: 'Cinzel', serif;
        font-size: 1.08rem;
        font-weight: 800;
        color: #f6faff !important;
    }

    .role-head-lvl {
        font-family: 'Cinzel', serif;
        font-size: 0.86rem;
        font-weight: 700;
        color: #d6e3f2 !important;
    }

    /* Streamlit Buttons als gemeißelte Stein-Tafeln mit weißem Ithildin-Leuchten */
    div[data-testid="stButton"], div.stButton,
    div[data-testid="stDownloadButton"], div.stDownloadButton {
        width: 100% !important;
    }

    div[data-testid="stButton"] > button,
    div.stButton > button,
    div[data-testid="stDownloadButton"] > button {
        width: 100% !important;
        background: linear-gradient(180deg, #222733 0%, #151921 100%) !important;
        color: #edf3fa !important;
        border: 1px solid rgba(196, 213, 232, 0.36) !important;
        border-radius: 8px !important;
        padding: 0.5rem 0.9rem !important;
        font-family: 'Crimson Text', Georgia, serif !important;
        font-size: 1.04rem !important;
        font-weight: 600 !important;
        justify-content: flex-start !important;
        text-align: left !important;
        transition: all 0.18s ease !important;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.7), inset 0 1px 0 rgba(255, 255, 255, 0.06) !important;
    }

    /* Weiß leuchtende Stein-Buttons für Belohnungen & das Tor von Moria (type="primary") */
    div[data-testid="stButton"] > button[kind="primary"],
    div.stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #323b4b 0%, #1d232e 100%) !important;
        border: 1.5px solid #e6f0fa !important;
        color: #ffffff !important;
        font-family: 'Cinzel', Georgia, serif !important;
        font-size: 0.88rem !important;
        font-weight: 700 !important;
        justify-content: center !important;
        text-align: center !important;
        box-shadow: 0 0 14px rgba(226, 240, 255, 0.25) !important;
    }

    div[data-testid="stButton"] > button:hover:not(:disabled),
    div.stButton > button:hover:not(:disabled),
    div[data-testid="stDownloadButton"] > button:hover:not(:disabled) {
        border-color: #ffffff !important;
        color: #ffffff !important;
        background: linear-gradient(180deg, #2b3240 0%, #1a1f29 100%) !important;
        box-shadow: 0 0 16px rgba(226, 242, 255, 0.48) !important;
        transform: translateY(-1px);
    }

    div[data-testid="stButton"] > button:disabled,
    div.stButton > button:disabled {
        background: linear-gradient(180deg, #161b22 0%, #10141a 100%) !important;
        color: #8899ad !important;
        border-color: rgba(148, 168, 190, 0.24) !important;
        opacity: 0.82 !important;
    }

    /* ---------------------------------------------------------------
       DIE VIER TÜRME DER MEISTERSCHAFT (25 ETAGEN)
       --------------------------------------------------------------- */
    .tower-wrapper {
        border-radius: 14px;
        padding: 14px 12px 16px 12px;
        background: rgba(16, 20, 27, 0.94);
        border: 1px solid rgba(196, 213, 232, 0.35);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: space-between;
        height: 100%;
        box-sizing: border-box;
        box-shadow: inset 0 0 24px rgba(0, 0, 0, 0.85);
    }

    .tower-header {
        width: 100%;
        min-height: 88px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        margin-bottom: 8px;
    }

    .tower-title {
        font-family: 'Cinzel', serif;
        font-size: 0.98rem;
        font-weight: 800;
        text-align: center;
        line-height: 1.25;
        margin-bottom: 4px;
    }

    .tower-sub {
        font-size: 0.84rem;
        color: #aebdce;
        text-align: center;
        line-height: 1.25;
    }

    .tower-battlements {
        display: flex;
        justify-content: space-between;
        width: 82%;
        margin-bottom: 3px;
        gap: 5px;
    }

    .merlon {
        flex: 1;
        height: 11px;
        border-radius: 3px 3px 0 0;
    }

    .tower-shaft {
        width: 88%;
        display: flex;
        flex-direction: column;
        gap: 3px;
        align-items: center;
    }

    .tower-floor {
        width: 92%;
        height: 20px;
        border-radius: 3px;
        position: relative;
        overflow: hidden;
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0 8px;
        font-family: 'Cinzel', serif;
        font-size: 0.68rem;
        font-weight: 700;
        box-sizing: border-box;
    }

    /* Alle 5 Level eine optisch auffälligere Prunk-Etage */
    .tower-floor.milestone-floor {
        width: 100%;
        height: 26px;
        border-width: 2px !important;
        border-radius: 5px;
        font-size: 0.74rem;
        font-weight: 900;
        margin: 2px 0;
    }

    .floor-progress-fill {
        position: absolute;
        left: 0;
        top: 0;
        bottom: 0;
        z-index: 1;
        transition: width 0.35s ease;
    }

    .floor-text-left, .floor-text-right {
        position: relative;
        z-index: 2;
    }

    .floor-active .floor-text-left,
    .floor-active .floor-text-right {
        color: #fffdf7 !important;
        text-shadow: 0 1px 3px #000, 0 0 6px #000 !important;
    }

    .tower-pedestal {
        width: 96%;
        min-height: 66px;
        margin-top: 8px;
        padding: 8px 10px;
        border-radius: 6px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        font-family: 'Cinzel', serif;
        font-size: 0.8rem;
        box-sizing: border-box;
    }

    /* 1. Turm: Dunkel mit Feuerelementen (Kaufmann) */
    .tower-fire {
        border-color: #8c2d12;
        box-shadow: 0 0 22px rgba(255, 69, 0, 0.18), inset 0 0 24px rgba(0, 0, 0, 0.9);
    }
    .tower-fire .tower-title { color: #ff7733; }
    .tower-fire .merlon { background: #261412; border: 1px solid #b33c14; }
    .tower-fire .floor-locked {
        background: #161012;
        border: 1px solid #331d1a;
        color: #6e524c;
    }
    .tower-fire .floor-done {
        background: linear-gradient(90deg, #2b110c 0%, #7a1f08 55%, #d94e14 100%);
        border: 1px solid #ff7b29;
        color: #ffe8d6;
        box-shadow: 0 0 11px rgba(255, 87, 34, 0.75);
    }
    .tower-fire .floor-done.milestone-floor {
        background: linear-gradient(90deg, #421208 0%, #b82906 50%, #ff7700 100%);
        border-color: #ffbe55;
        box-shadow: 0 0 18px rgba(255, 102, 0, 0.95);
    }
    .tower-fire .floor-active {
        background: #1b1110;
        border: 1.5px solid #ff6a00;
        color: #fff0e0;
        box-shadow: 0 0 15px rgba(255, 94, 0, 0.88);
    }
    .tower-fire .floor-progress-fill {
        background: linear-gradient(90deg, #8c1d04, #ff5500, #ff9900);
        box-shadow: 0 0 12px rgba(255, 102, 0, 0.9);
    }
    .tower-fire .tower-pedestal {
        background: #1c100e;
        border: 1px solid #9e3514;
        color: #ffb088;
    }

    /* 2. Turm: Golden (Ritter) */
    .tower-gold {
        border-color: #b89225;
        box-shadow: 0 0 22px rgba(255, 215, 0, 0.18), inset 0 0 24px rgba(0, 0, 0, 0.88);
    }
    .tower-gold .tower-title { color: #ffe066; }
    .tower-gold .merlon { background: #6e5411; border: 1px solid #ffd700; }
    .tower-gold .floor-locked {
        background: #1f190b;
        border: 1px solid #4a3b18;
        color: #827043;
    }
    .tower-gold .floor-done {
        background: linear-gradient(90deg, #735610 0%, #cfa023 55%, #ffe57f 100%);
        border: 1px solid #fff099;
        color: #241902;
        box-shadow: 0 0 11px rgba(255, 215, 0, 0.72);
    }
    .tower-gold .floor-done.milestone-floor {
        background: linear-gradient(90deg, #9c7616 0%, #f0c432 50%, #fff3b0 100%);
        border-color: #ffffff;
        box-shadow: 0 0 18px rgba(255, 223, 70, 0.95);
    }
    .tower-gold .floor-active {
        background: #241c09;
        border: 1.5px solid #ffd700;
        color: #fff8d6;
        box-shadow: 0 0 15px rgba(255, 215, 0, 0.85);
    }
    .tower-gold .floor-progress-fill {
        background: linear-gradient(90deg, #8f6b14, #e6b822, #ffea85);
        box-shadow: 0 0 12px rgba(255, 215, 0, 0.9);
    }
    .tower-gold .tower-pedestal {
        background: #241c09;
        border: 1px solid #caa22c;
        color: #ffe680;
    }

    /* 3. Turm: Elfenbein (Gelehrter) */
    .tower-ivory {
        border-color: #dcd1b8;
        box-shadow: 0 0 22px rgba(255, 250, 230, 0.18), inset 0 0 24px rgba(0, 0, 0, 0.82);
    }
    .tower-ivory .tower-title { color: #fbf5e6; }
    .tower-ivory .merlon { background: #cfc3a8; border: 1px solid #fffdf9; }
    .tower-ivory .floor-locked {
        background: #26231d;
        border: 1px solid #4d463b;
        color: #8f8575;
    }
    .tower-ivory .floor-done {
        background: linear-gradient(90deg, #d8ccb4 0%, #efe6d2 55%, #fffdf8 100%);
        border: 1px solid #ffffff;
        color: #261e14;
        box-shadow: 0 0 11px rgba(255, 249, 224, 0.72);
    }
    .tower-ivory .floor-done.milestone-floor {
        background: linear-gradient(90deg, #e5dac3 0%, #faf4e6 50%, #ffffff 100%);
        border-color: #ffe999;
        box-shadow: 0 0 18px rgba(255, 252, 235, 0.96);
    }
    .tower-ivory .floor-active {
        background: #2b2720;
        border: 1.5px solid #fff6db;
        color: #2b2113;
        box-shadow: 0 0 15px rgba(255, 248, 220, 0.88);
    }
    .tower-ivory .floor-active .floor-text-left,
    .tower-ivory .floor-active .floor-text-right {
        color: #fffdf7;
        text-shadow: 0 1px 3px #000, 0 0 6px #000;
    }
    .tower-ivory .floor-progress-fill {
        background: linear-gradient(90deg, #bfb297, #ede3cd, #fffdf7);
        box-shadow: 0 0 12px rgba(255, 250, 230, 0.9);
    }
    .tower-ivory .tower-pedestal {
        background: #29251e;
        border: 1px solid #dfd4bc;
        color: #faf3e3;
    }

    /* 4. Turm: Bronze (Alchemist) */
    .tower-bronze {
        border-color: #b86f2c;
        box-shadow: 0 0 22px rgba(205, 127, 50, 0.2), inset 0 0 24px rgba(0, 0, 0, 0.88);
    }
    .tower-bronze .tower-title { color: #eba05c; }
    .tower-bronze .merlon { background: #593318; border: 1px solid #cd7f32; }
    .tower-bronze .floor-locked {
        background: #1c130d;
        border: 1px solid #422a1b;
        color: #7d5b44;
    }
    .tower-bronze .floor-done {
        background: linear-gradient(90deg, #5e3418 0%, #ad6427 55%, #e39a56 100%);
        border: 1px solid #f2b479;
        color: #1f1006;
        box-shadow: 0 0 11px rgba(217, 135, 58, 0.72);
    }
    .tower-bronze .floor-done.milestone-floor {
        background: linear-gradient(90deg, #78421d 0%, #cc772e 50%, #f7ba7e 100%);
        border-color: #ffe0bd;
        box-shadow: 0 0 18px rgba(235, 150, 70, 0.95);
    }
    .tower-bronze .floor-active {
        background: #24160e;
        border: 1.5px solid #e08d41;
        color: #ffead6;
        box-shadow: 0 0 15px rgba(224, 141, 65, 0.88);
    }
    .tower-bronze .floor-progress-fill {
        background: linear-gradient(90deg, #6e3c19, #c9752c, #f0a865);
        box-shadow: 0 0 12px rgba(224, 141, 65, 0.9);
    }
    .tower-bronze .tower-pedestal {
        background: #21140c;
        border: 1px solid #c77930;
        color: #f0ab6c;
    }
    </style>
    """
    st.markdown(clean_html(css), unsafe_allow_html=True)


def render_moria_gate_emblem_svg(size: int = 44) -> str:
    """Kleines graviertes Emblem im Stil des Tors von Moria (Stein & weißes Ithildin-Licht)."""
    return f"""
    <svg width="{size}" height="{size}" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <linearGradient id="moriaStone" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#2a313d"/>
                <stop offset="100%" stop-color="#141820"/>
            </linearGradient>
        </defs>
        <!-- Steinbogen des Tors von Moria -->
        <path d="M10 58 L10 30 A22 22 0 0 1 54 30 L54 58 Z" fill="url(#moriaStone)" stroke="#eef6ff" stroke-width="2.4"/>
        <path d="M15 58 L15 30 A17 17 0 0 1 49 30 L49 58" fill="none" stroke="#cbe0f5" stroke-width="1" stroke-dasharray="3 2"/>
        <!-- Stern von Fëanor im weißen Ithildin-Licht -->
        <polygon points="32,15 34.2,22.2 41.5,20 36.8,26 43,29 36.8,32 41.5,38 34.2,35.8 32,43 29.8,35.8 22.5,38 27.2,32 21,29 27.2,26 22.5,20 29.8,22.2" fill="#ffffff"/>
        <!-- Zwei Bäume / Säulen am Tor -->
        <line x1="22" y1="42" x2="22" y2="57" stroke="#e2eefb" stroke-width="1.6"/>
        <line x1="42" y1="42" x2="42" y2="57" stroke="#e2eefb" stroke-width="1.6"/>
        <line x1="32" y1="44" x2="32" y2="58" stroke="#9fb3c8" stroke-width="1.2"/>
    </svg>
    """


def render_gold_coin_svg() -> str:
    """Leuchtend goldene Münze als scharfes Vektor-Icon."""
    return """
    <svg width="26" height="26" viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="pureGoldCoin" cx="35%" cy="30%" r="70%">
                <stop offset="0%" stop-color="#fff9c4"/>
                <stop offset="35%" stop-color="#ffd700"/>
                <stop offset="78%" stop-color="#e09f00"/>
                <stop offset="100%" stop-color="#996500"/>
            </radialGradient>
            <linearGradient id="goldCoinRim" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#fff4a3"/>
                <stop offset="100%" stop-color="#b87d00"/>
            </linearGradient>
        </defs>
        <circle cx="16" cy="16" r="14.5" fill="url(#pureGoldCoin)" stroke="url(#goldCoinRim)" stroke-width="1.8"/>
        <circle cx="16" cy="16" r="10.8" fill="none" stroke="#fff2a6" stroke-width="1" stroke-opacity="0.75"/>
        <polygon points="16,7.5 18.2,13.2 24.2,13.5 19.5,17.2 21.1,23 16,19.6 10.9,23 12.5,17.2 7.8,13.5 13.8,13.2" fill="#fff6b8" stroke="#b37700" stroke-width="0.7"/>
    </svg>
    """


def render_silver_coin_svg() -> str:
    """Glänzende Silbermünze als passendes Vektor-Icon."""
    return """
    <svg width="26" height="26" viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <radialGradient id="pureSilverCoin" cx="35%" cy="30%" r="70%">
                <stop offset="0%" stop-color="#ffffff"/>
                <stop offset="40%" stop-color="#dce4ee"/>
                <stop offset="80%" stop-color="#9aa8ba"/>
                <stop offset="100%" stop-color="#5d6a7a"/>
            </radialGradient>
        </defs>
        <circle cx="16" cy="16" r="14.5" fill="url(#pureSilverCoin)" stroke="#f1f5f9" stroke-width="1.6"/>
        <circle cx="16" cy="16" r="10.8" fill="none" stroke="#ffffff" stroke-width="1" stroke-opacity="0.7"/>
        <polygon points="16,8 18.4,13.6 24,16 18.4,18.4 16,24 13.6,18.4 8,16 13.6,13.6" fill="#ffffff" stroke="#64748b" stroke-width="0.7"/>
    </svg>
    """


def render_knightly_chest_svg() -> str:
    """Pompöse platinfarbene ritterliche Schatztruhe besetzt mit funkelnden Diamanten."""
    return """
    <svg width="134" height="122" viewBox="0 0 144 130" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <linearGradient id="platinumBody" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#e2e8f0"/>
                <stop offset="35%" stop-color="#b8c4d4"/>
                <stop offset="72%" stop-color="#7c8b9e"/>
                <stop offset="100%" stop-color="#475569"/>
            </linearGradient>
            <linearGradient id="platinumLid" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#f8fafc"/>
                <stop offset="48%" stop-color="#cbd5e1"/>
                <stop offset="100%" stop-color="#64748b"/>
            </linearGradient>
            <linearGradient id="platinumTrim" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#ffffff"/>
                <stop offset="45%" stop-color="#e2e8f0"/>
                <stop offset="80%" stop-color="#94a3b8"/>
                <stop offset="100%" stop-color="#475569"/>
            </linearGradient>
            <linearGradient id="diamondGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#ffffff"/>
                <stop offset="45%" stop-color="#bae6fd"/>
                <stop offset="80%" stop-color="#38bdf8"/>
                <stop offset="100%" stop-color="#0284c7"/>
            </linearGradient>
            <radialGradient id="diamondAura" cx="50%" cy="48%" r="52%">
                <stop offset="0%" stop-color="#e0f2fe" stop-opacity="0.9"/>
                <stop offset="55%" stop-color="#7dd3fc" stop-opacity="0.28"/>
                <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
            </radialGradient>
        </defs>

        <!-- Kühler Diamant- & Platinglanz im Hintergrund -->
        <ellipse cx="72" cy="56" rx="64" ry="32" fill="url(#diamondAura)"/>

        <!-- Gewölbter Platin-Truhendeckel -->
        <path d="M16 50 C16 17, 128 17, 128 50 Z" fill="url(#platinumLid)" stroke="url(#platinumTrim)" stroke-width="3.8"/>
        <!-- Platin-Beschläge auf dem Deckel -->
        <rect x="37" y="23" width="11" height="27" fill="url(#platinumTrim)" stroke="#475569" stroke-width="1" rx="2"/>
        <rect x="96" y="23" width="11" height="27" fill="url(#platinumTrim)" stroke="#475569" stroke-width="1" rx="2"/>
        <rect x="65" y="19" width="14" height="31" fill="url(#platinumTrim)" stroke="#475569" stroke-width="1" rx="2"/>

        <!-- Funkelnde Schätze im Truhenspalt -->
        <circle cx="48" cy="51" r="6" fill="#ffd700"/>
        <circle cx="60" cy="49" r="7" fill="#fff099"/>
        <circle cx="72" cy="49" r="7" fill="#ffd700"/>
        <circle cx="84" cy="50" r="6" fill="#e0f2fe"/>
        <circle cx="96" cy="51" r="6" fill="#ffd700"/>

        <!-- Unterteil der Platin-Schatztruhe -->
        <rect x="14" y="52" width="116" height="64" rx="7" fill="url(#platinumBody)" stroke="url(#platinumTrim)" stroke-width="3.8"/>
        <!-- Platin-Bänder & Zierleisten -->
        <rect x="37" y="52" width="11" height="64" fill="url(#platinumTrim)" stroke="#475569" stroke-width="0.9"/>
        <rect x="96" y="52" width="11" height="64" fill="url(#platinumTrim)" stroke="#475569" stroke-width="0.9"/>
        <rect x="14" y="79" width="116" height="7" fill="url(#platinumTrim)" stroke="#475569" stroke-width="0.9"/>

        <!-- Diamanten auf dem gewölbten Deckel -->
        <!-- Großer Kron-Diamant oben mittig -->
        <polygon points="72,18 81,27 72,38 63,27" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.3"/>
        <polygon points="72,18 77,27 72,38 67,27" fill="#ffffff" fill-opacity="0.55"/>
        <!-- Linker Deckel-Diamant -->
        <polygon points="42.5,27 48.5,33.5 42.5,41 36.5,33.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>
        <!-- Rechter Deckel-Diamant -->
        <polygon points="101.5,27 107.5,33.5 101.5,41 95.5,33.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>

        <!-- Diamanten auf den vorderen Platinbändern -->
        <polygon points="42.5,61 48.5,67.5 42.5,74 36.5,67.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>
        <polygon points="101.5,61 107.5,67.5 101.5,74 95.5,67.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>
        <polygon points="42.5,91 48.5,97.5 42.5,104 36.5,97.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>
        <polygon points="101.5,91 107.5,97.5 101.5,104 95.5,97.5" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.1"/>

        <!-- Ritterliches Platin-Wappenschloss mit zentralem Herz-Diamanten -->
        <path d="M58 64 L86 64 L86 88 L72 102 L58 88 Z" fill="url(#platinumTrim)" stroke="#1e293b" stroke-width="2"/>
        <polygon points="72,70 80,79 72,90 64,79" fill="url(#diamondGrad)" stroke="#0f172a" stroke-width="1.3"/>
        <polygon points="72,70 76,79 72,90 68,79" fill="#ffffff" fill-opacity="0.6"/>

        <!-- Funkelnde Lichtsterne auf Platin & Diamanten -->
        <polygon points="72,9 73.5,14 78.5,15.5 73.5,17 72,22 70.5,17 65.5,15.5 70.5,14" fill="#ffffff"/>
        <polygon points="27,31 28,34 31,35 28,36 27,39 26,36 23,35 26,34" fill="#e0f2fe"/>
        <polygon points="117,31 118,34 121,35 118,36 117,39 116,36 113,35 116,34" fill="#e0f2fe"/>
    </svg>
    """


def render_tower_html(role: dict, dom_state: dict) -> str:
    """Erzeugt den 25-stöckigen (dynamisch mitwachsenden) Turm inkl. farblichem Fortschritts-Leuchten."""
    current_level = int(dom_state["level"])
    current_xp = int(dom_state["xp"])
    active_floor = current_level + 1
    needed_xp = domain_xp_needed(active_floor)
    pct = min(100, int(round((current_xp / max(1, needed_xp)) * 100)))

    total_floors = max(25, ((current_level // 5) + 1) * 5) if current_level >= 25 else 25

    floors_html = []
    for f in range(total_floors, 0, -1):
        is_milestone = (f % 5 == 0)
        ms_class = " milestone-floor" if is_milestone else ""

        if f <= current_level:
            state_class = "floor-done"
            left_lbl = f"★ ETAGE {f}" if is_milestone else f"Etage {f}"
            right_lbl = "MEISTER" if is_milestone else "✓"
            fill_div = ""
        elif f == active_floor:
            state_class = "floor-active"
            left_lbl = f"★ ETAGE {f}" if is_milestone else f"Etage {f}"
            right_lbl = f"{current_xp}/{needed_xp} XP"
            fill_div = f'<div class="floor-progress-fill" style="width: {pct}%;"></div>'
        else:
            state_class = "floor-locked"
            left_lbl = f"✦ ETAGE {f} (+30 XP)" if is_milestone else f"Etage {f}"
            right_lbl = f"{domain_xp_needed(f)} XP"
            fill_div = ""

        floors_html.append(
            f'<div class="tower-floor {state_class}{ms_class}">'
            f"{fill_div}"
            f'<span class="floor-text-left">{left_lbl}</span>'
            f'<span class="floor-text-right">{right_lbl}</span>'
            f"</div>"
        )

    merlons = "".join('<div class="merlon"></div>' for _ in range(5))
    next_bonus_lvl = ((current_level // 5) + 1) * 5

    raw = f"""
    <div class="tower-wrapper tower-{role['theme']}">
        <div class="tower-header">
            <div class="tower-title">{role['icon']} {role['title']}</div>
            <div class="tower-sub">{role['subtitle']}</div>
        </div>
        <div class="tower-battlements">{merlons}</div>
        <div class="tower-shaft">
            {''.join(floors_html)}
        </div>
        <div class="tower-pedestal">
            <div><strong>Turmstufe {current_level} / {total_floors}</strong></div>
            <div style="font-size:0.75rem; opacity:0.9;">
                Etage {active_floor}: {current_xp} / {needed_xp} XP ({pct}%) · +30 XP bei Stufe {next_bonus_lvl}
            </div>
        </div>
    </div>
    """
    return clean_html(raw)


# ---------------------------------------------------------------------------
# Passwort-Sperrbildschirm (falls APP_PASSWORD in Secrets hinterlegt ist)
# ---------------------------------------------------------------------------
def enforce_password_if_configured() -> None:
    secret_pw = get_configured_password()
    if not secret_pw:
        return
    if st.session_state.get("omnigame_authenticated"):
        return

    st.markdown(
        clean_html(
            f"""
            <div class="omni-hero" style="max-width: 520px; margin: 70px auto 20px auto; text-align: center;">
                <div style="margin-bottom: 8px;">{render_moria_gate_emblem_svg(68)}</div>
                <div class="omni-main-title">Tor von Moria</div>
                <p style="color: #d8e4f2; font-size: 1.08rem; margin-top: 8px;">
                    <em>„Sprich, Freund, und tritt ein.“</em>
                </p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )
    col_l, col_m, col_r = st.columns([1, 1.3, 1])
    with col_m:
        entered = st.text_input("Geheimes Losungswort", type="password")
        if st.button("Tor öffnen", key="unlock_gate", type="primary"):
            if hmac.compare_digest(entered, secret_pw):
                st.session_state["omnigame_authenticated"] = True
                st.rerun()
            else:
                st.error("Das Tor bleibt verschlossen – falsches Losungswort.")
    st.stop()


# ---------------------------------------------------------------------------
# Hauptanwendung
# ---------------------------------------------------------------------------
def main() -> None:
    inject_lotr_css()
    enforce_password_if_configured()

    if "game_state" not in st.session_state:
        st.session_state["game_state"] = load_state()
    if "undo_snapshot" not in st.session_state:
        st.session_state["undo_snapshot"] = None

    state = st.session_state["game_state"]

    # Täglicher 00:00-Uhr-Reset
    if check_daily_reset(state):
        st.toast("🌅 Ein neuer Tag bricht an! Alle täglichen Aufgaben wurden um 00:00 Uhr zurückgesetzt.")

    # Gespeicherte Benachrichtigungen nach einem Rerun anzeigen
    for msg in st.session_state.pop("pending_toasts", []):
        st.toast(msg)

    # -----------------------------------------------------------------------
    # 1. GANZ OBEN: ORANGE LEUCHTENDER FORTSCHRITTSBALKEN FÜR DAS GESAMTLEVEL
    # -----------------------------------------------------------------------
    overall_lvl = state["overall_level"]
    overall_xp = state["overall_xp"]
    next_gold_bonus = ((overall_lvl // 5) + 1) * 5
    reset_countdown = get_time_until_midnight()

    hero_html = f"""
    <div class="omni-hero">
        <div class="omni-title-row">
            <div class="omni-brand-group">
                {render_moria_gate_emblem_svg(44)}
                <h1 class="omni-main-title">OMNIGAME</h1>
            </div>
            <div class="omni-reset-pill">⏳ Tages-Reset (00:00 Uhr) in {reset_countdown}</div>
        </div>
        <div class="overall-meta-row">
            <div class="overall-lvl-badge">🔥 GESAMTLEVEL {overall_lvl}</div>
            <div class="overall-xp-info">
                Aufstieg zu Level {overall_lvl + 1} · +5 Gold Bonus bei Gesamtlevel {next_gold_bonus}
            </div>
        </div>
        <div class="orange-bar-track">
            <div class="orange-bar-fill" style="width: {overall_xp}%;"></div>
            <div class="orange-bar-label">{overall_xp} / 100 XP</div>
        </div>
    </div>
    """
    st.markdown(clean_html(hero_html), unsafe_allow_html=True)

    # -----------------------------------------------------------------------
    # 2. POMPÖSE RITTERLICHE SCHATZTRUHE & EINLÖSE-OPTIONEN
    # -----------------------------------------------------------------------
    silver_total = state["silver_total"]
    gold_coins = silver_total // 10
    silver_coins = silver_total % 10

    col_chest, col_shop = st.columns([1.08, 1.32], gap="large")

    with col_chest:
        chest_html = f"""
        <div class="treasury-box">
            <div class="chest-svg-wrap">
                {render_knightly_chest_svg()}
            </div>
            <div class="treasury-coins">
                <div class="treasury-heading">🛡️ Ritterliche Schatztruhe</div>
                <div class="coin-grid">
                    <div class="coin-pill-gold">
                        <div class="coin-val-gold">{render_gold_coin_svg()} <span>{gold_coins}</span></div>
                        <div class="coin-lbl">Goldmünzen</div>
                    </div>
                    <div class="coin-pill-silver">
                        <div class="coin-val-silver">{render_silver_coin_svg()} <span>{silver_coins}</span></div>
                        <div class="coin-lbl">Silbermünzen</div>
                    </div>
                </div>
                <div style="font-size: 0.9rem; color: #b6c5d6;">
                    Gesamtvermögen im Gegenwert von <strong>{silver_total} Silber</strong> (10 Silber = 1 Gold)
                </div>
            </div>
        </div>
        """
        st.markdown(clean_html(chest_html), unsafe_allow_html=True)

    with col_shop:
        st.markdown('<div class="shop-header">⚖️ Belohnungen der Tafelrunde einlösen</div>', unsafe_allow_html=True)
        r_cols = st.columns(3, gap="small")
        for idx, reward in enumerate(REWARDS):
            affordable = silver_total >= reward["cost_silver"]
            with r_cols[idx]:
                card_html = f"""
                <div class="reward-card">
                    <div style="font-size: 1.55rem;">{reward['icon']}</div>
                    <div class="reward-title">{reward['title']}</div>
                    <div class="reward-cost">{reward['price_text']}</div>
                </div>
                """
                st.markdown(clean_html(card_html), unsafe_allow_html=True)
                btn_label = "Einlösen" if affordable else f"Noch {reward['cost_silver'] - silver_total} S nötig"
                if st.button(btn_label, key=f"buy_{reward['id']}", disabled=not affordable, type="primary"):
                    st.session_state["undo_snapshot"] = copy.deepcopy(state)
                    ok, msg = redeem_reward(state, reward)
                    st.session_state["pending_toasts"] = [msg]
                    st.rerun()

    # -----------------------------------------------------------------------
    # 3. DIE VIER ROLLEN & TÄGLICHEN AUFGABEN
    # -----------------------------------------------------------------------
    st.markdown('<div class="section-banner">⚔️ TÄGLICHE QUESTS DER VIER PFADE ⚔️</div>', unsafe_allow_html=True)

    for row_start in (0, 2):
        q_cols = st.columns(2, gap="large")
        for offset in range(2):
            role = ROLES[row_start + offset]
            rk = role["key"]
            dom = state["domains"][rk]
            needed_now = domain_xp_needed(dom["level"] + 1)

            with q_cols[offset]:
                head_html = f"""
                <div class="role-card-head role-head-{role['theme']}">
                    <div class="role-head-title">{role['icon']} {role['title']}</div>
                    <div class="role-head-lvl">
                        Stufe {dom['level']} · {dom['xp']}/{needed_now} XP
                    </div>
                </div>
                """
                st.markdown(clean_html(head_html), unsafe_allow_html=True)

                for quest in role["quests"]:
                    qid = quest["id"]
                    done_count = int(state["completed_today"].get(qid, 0))
                    is_rep = quest["repeatable"]

                    if is_rep:
                        plus_tag = " +"
                        count_badge = f"  ·  [Heute: {done_count}×]" if done_count > 0 else ""
                        label = f"➕ {quest['name']} — {quest['xp']} XP{plus_tag}{count_badge}"
                        disabled = False
                    else:
                        if done_count >= 1:
                            label = f"✅ {quest['name']} — {quest['xp']} XP (Heute erfüllt)"
                            disabled = True
                        else:
                            label = f"☐ {quest['name']} — {quest['xp']} XP"
                            disabled = False

                    if st.button(label, key=f"quest_{qid}", disabled=disabled):
                        st.session_state["undo_snapshot"] = copy.deepcopy(state)
                        msgs = complete_quest(state, rk, quest)
                        st.session_state["pending_toasts"] = msgs
                        st.rerun()

    # -----------------------------------------------------------------------
    # 4. DIE VIER TÜRME DER MEISTERSCHAFT (JE 25 ETAGEN)
    # -----------------------------------------------------------------------
    st.markdown('<div class="section-banner">🏰 DIE VIER TÜRME DER MEISTERSCHAFT 🏰</div>', unsafe_allow_html=True)

    tower_cols = st.columns(4, gap="medium")
    for idx, role in enumerate(ROLES):
        with tower_cols[idx]:
            st.markdown(
                render_tower_html(role, state["domains"][role["key"]]),
                unsafe_allow_html=True,
            )

    # -----------------------------------------------------------------------
    # 5. CHRONIK-VERWALTUNG (RÜCKGÄNGIG & BACKUP)
    # -----------------------------------------------------------------------
    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
    with st.expander("📖 Chronik-Verwaltung (Aktion rückgängig machen, Backup & Historie)"):
        u_col1, u_col2, u_col3 = st.columns(3)

        with u_col1:
            can_undo = st.session_state.get("undo_snapshot") is not None
            if st.button("↩️ Letzte Aktion rückgängig", disabled=not can_undo):
                st.session_state["game_state"] = st.session_state["undo_snapshot"]
                st.session_state["undo_snapshot"] = None
                save_state(st.session_state["game_state"])
                st.session_state["pending_toasts"] = ["↩️ Letzte Aktion wurde rückgängig gemacht."]
                st.rerun()

        with u_col2:
            st.download_button(
                label="💾 Spielstand sichern (.json)",
                data=json.dumps(state, ensure_ascii=False, indent=2),
                file_name=f"omnigame_backup_{get_today_str()}.json",
                mime="application/json",
            )

        with u_col3:
            uploaded = st.file_uploader("📂 Spielstand laden (.json)", type=["json"], label_visibility="collapsed")
            if uploaded is not None:
                try:
                    loaded_data = json.loads(uploaded.read().decode("utf-8"))
                    st.session_state["game_state"] = normalize_state(loaded_data)
                    save_state(st.session_state["game_state"])
                    st.session_state["pending_toasts"] = ["📜 Spielstand erfolgreich wiederhergestellt!"]
                    st.rerun()
                except Exception:
                    st.error("Ungültige Sicherungsdatei.")

        if state["redeemed_log"]:
            st.markdown("**Zuletzt eingelöste Belohnungen:**")
            for entry in reversed(state["redeemed_log"][-5:]):
                st.markdown(f"- **{entry['title']}** ({entry['price']}) – *{entry['time']}*")


if __name__ == "__main__":
    main()
