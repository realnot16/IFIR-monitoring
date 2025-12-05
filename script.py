import requests
from bs4 import BeautifulSoup
import re
import smtplib
import json
import time
import logging
from logging.handlers import RotatingFileHandler


# --- CONFIGURAZIONE LOG ---
logger = logging.getLogger("seminari")
logger.setLevel(logging.INFO)

handler = RotatingFileHandler(
    "seminari.log",
    maxBytes=500_000,
    backupCount=3,
    encoding="utf-8"
)
formatter = logging.Formatter(
    "%(asctime)s %(levelname)s %(message)s",
    "%Y-%m-%d %H:%M:%S"
)
handler.setFormatter(formatter)
logger.addHandler(handler)

# --- CONFIGURAZIONE PARAMETRI GLOBALI ---
with open("config.json", "r", encoding="utf-8") as f:
    CONF = json.load(f)

URL_PAGINA = CONF["url_pagina"]
INTESTAZIONE_SEMINARI = CONF["intestazione_seminari"]
SEPARATORE_FINE_SEMINARIO = CONF["separatore_fine"]
TOKEN_TELEGRAM = CONF["telegram_token"]
CHAT_ID = CONF["channel_id"]
ADMIN_CHAT_ID = CONF["admin_chat_id"]
USER_AGENT = CONF["user_agent"]


#--- DOWNLOAD HTML E PARAMETRIZZAZIONE TESTO ---
def get_html_content(url):
        headers = {
            'User-Agent': USER_AGENT
        }

        r = http_get_with_retry(url, headers)
        if r is None:
            return None



        try:
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            logger.error(f"Errore parsing HTML: {e}")
            send_admin_alert(f"Errore parsing HTML: {e}")
            return None


        body = soup.body
        if body is None:
            return None

        try:
            text = body.get_text("\n", strip=False)
        except Exception:
            logger.error(f"Errore estrazione testo: {e}")
            send_admin_alert(f"Errore estrazione testo: {e}")
            return None

        text = text.replace("\u00A0", " ")
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text

#--- ESTRAZIONE PRIMO SEMINARIO DISPONIBILE---
def estrai_ultimo_seminario(testo_della_pagina):
    if not testo_della_pagina:
        logger.error("Il testo della pagina è vuoto.")
        return None
        
    pattern = re.compile(
        rf"{re.escape(INTESTAZIONE_SEMINARI)}\s*(.*?)\s*{re.escape(SEPARATORE_FINE_SEMINARIO)}", 
        re.DOTALL
    )
    
    match = pattern.search(testo_della_pagina)
    
    if match:
        logger.debug("Seminario estratto.")
        seminario_trovato = match.group(1).strip()
        seminario_trovato = re.sub(r'\n\s*\n', '\n\n', seminario_trovato).strip()
        return seminario_trovato
    else:
        logger.info("Nessun seminario trovato con il pattern specificato.")
        return None

#--- OTTIENI INFO SEMINARIO ---
def get_seminario():
    html_text = get_html_content(URL_PAGINA)

    if html_text:
        text = estrai_ultimo_seminario(html_text)

        if text:
            righe = [r.strip() for r in text.splitlines() if r.strip()]
            seminario = {}
            seminario["data"] = righe[0]
            seminario["aula"] = righe[1]
            seminario["titolo"] = righe[2]
            m = re.match(r"(.*?)\s*-\s*ore\s*(.*)", seminario["aula"], re.I)
            if m:
                seminario["aula"] = m.group(1).strip()
                seminario["ora"] = m.group(2).strip()
            else:
                seminario["aula"] = seminario["aula"].strip()
                seminario["ora"] = "N/D"
                logger.warning(f"Formato aula/orario non riconosciuto: {seminario["aula"]}")
            logger.info(f"Seminario rilevato: {seminario}")

            return seminario

        else:
            logger.info("Non è stato possibile estrarre il seminario dalla pagina.")
    else:
        logger.info(" Impossibile procedere: contenuto HTML non trovato.")

#--- GESTIONE RICHIESTE HTTP CON RETRY ---
def http_get_with_retry(url, headers, attempts=3, timeout=10, pause=2):
    for i in range(attempts):
        try:
            r = requests.get(url, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception as e:
            logger.warning(f"Tentativo {i+1}/{attempts} fallito: {e}")
            time.sleep(pause)

    logger.error(f"Richiesta download fallita dopo {attempts} tentativi")
    send_admin_alert("Errore rete persistente nel bot")
    return None

#--- CREAZIONE FILE SEMINARIO JSON ---
def crea_seminario():
    last_seminario = get_seminario()
    if last_seminario:
        with open("seminario.json", "w", encoding="utf-8") as f:
            json.dump(last_seminario, f, ensure_ascii=False, indent=2)
        logger.info("File seminario.json creato con successo.")
    else:
        logger.error("Impossibile creare seminario.json: nessun seminario trovato.")
        send_admin_alert("Errore: impossibile creare seminario.json, nessun seminario trovato.")

#--- VERIFICA SE SEMINARIO NUOVO ED INVIA NOTIFICA ---
def check_notifica(last_seminario):
    try:
        with open("seminario.json", "r", encoding="utf-8") as f:
            seminario_salvato = json.load(f)
    except FileNotFoundError:
        logger.error("File seminario.json non trovato. Esecuzione di crea_seminario.")
        send_admin_alert("Errore: file seminario.json non trovato.")
        crea_seminario()
        return

    if seminario_salvato != last_seminario:
        logger.info("Nuovo seminario rilevato! Invio notifica")
        return True
    else:
        return False

#--- INVIO NOTIFICA TELEGRAM GENERICA---
def telegram_send(chat_id, text):
    url = f"https://api.telegram.org/bot{TOKEN_TELEGRAM}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}

    try:
        r = requests.post(url, json=payload, timeout=5)
    except Exception as e:
        logger.error(f"Errore rete durante invio Telegram: {e}")
        return False

    if r.status_code != 200:
        logger.error(f"Telegram HTTP {r.status_code}: {r.text}")
        return False

    try:
        data = r.json()
    except Exception as e:
        logger.error(f"Risposta non valida da Telegram: {e}")
        return False

    if not data.get("ok", False):
        logger.error(f"Errore API Telegram: {data}")
        return False

    return True

#--- INVIO NOTIFICA SEMINARIO ---
def send_notification(payload):
    messaggio = (
        f"{payload['data']} – {payload['ora']}\n"
        f"{payload['aula']}\n"
        f"{payload['titolo']}"
    )
    esito = telegram_send(CHAT_ID, messaggio)
    if not esito:
        logger.error("Invio notifica fallito")
        send_admin_alert("Errore: impossibile inviare notifica al canale")

#--- INVIO ALERT ADMIN ---
def send_admin_alert(text):
    telegram_send(ADMIN_CHAT_ID, text)

#--- LOOP PRINCIPALE ---
def loop():
    while True:
        try:
            last = get_seminario()
            if last:
                if check_notifica(last):
                    with open("seminario.json","w",encoding="utf-8") as f:
                        json.dump(last,f,ensure_ascii=False,indent=2)
                    send_notification(last)
        except Exception as e:
            print("Errore nel ciclo principale:", e)
        time.sleep(1800)



if __name__ == "__main__":
    loop()