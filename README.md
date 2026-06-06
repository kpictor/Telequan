# Telequan (Telegram to Lark Forwarder)

A simple Python script to listen to specific Telegram channels, filter messages by tags, and forward them to a Lark (Feishu) group chat.

## Prerequisites

1. Python 3.8+
2. A Telegram account and [API ID / API Hash](https://my.telegram.org/)
3. A Feishu (Lark) custom App with `im:chat:readonly` and `im:message:send_as_bot` permissions.

## Installation

1. Clone the repository
2. Install dependencies:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your credentials.
   ```bash
   cp .env.example .env
   ```

## Getting Lark Chat ID

If you don't know the `chat_id` of the Lark group, invite your bot to the group and run:
```bash
python get_chat_id.py
```

## Running the Bot

Run the main bot script:
```bash
python bot.py
```
On the first run, it will prompt you for your Telegram phone number and the OTP code. Subsequently, it will use the generated `.session` file to authenticate automatically.
