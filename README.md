# IFIR-monitoring
Automated monitor for Sapienza seminar updates.
Fetches the latest seminar entry from the official course webpage, detects changes, sends notifications to a Telegram channel, and reports
internal failures to a private admin chat.

## Requirements

- Python 3.9+
- Packages:
    - requests
    - beautifulsoup4

## Configuration

Create a config.json file:
```sh
    {
      "url_pagina": "https://corsidilaurea.uniroma1.it/it/course/33446/attendance",
      "intestazione_seminari": "SEMINARI IFIR E ALTRE ATTIVITÀ INTEGRATIVE A.A.  2025/2026",
      "separatore_fine": "----------------------------------------------------",
      "telegram_token": "YOUR_BOT_TOKEN",
      "channel_id": "-100XXXXXXXXXX",
      "admin_chat_id": "XXXXXXXXX",
      "user_agent": "Mozilla/5.0"
    }
```

## Usage

Start the script:

```sh
    python script.py
```

The bot will:

1.  Download the page
2.  Extract the latest seminar
3.  Notify the channel if a new seminar is detected
4.  Log all events to seminari.log
5.  Alert the admin on recurring failures

## License

MIT License
