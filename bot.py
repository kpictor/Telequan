import os
import json
import logging
import requests
from dotenv import load_dotenv
from telethon import TelegramClient, events

# 加载 .env 环境变量
load_dotenv()

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ================= 1. Telegram 配置 =================
API_ID = int(os.getenv('TELEGRAM_API_ID', '0'))
API_HASH = os.getenv('TELEGRAM_API_HASH', '')
SESSION_NAME = 'tg_to_lark_session'

# ================= 2. 飞书 (Lark) 配置 =================
LARK_APP_ID = os.getenv('LARK_APP_ID', '')
LARK_APP_SECRET = os.getenv('LARK_APP_SECRET', '')
LARK_CHAT_ID = os.getenv('LARK_CHAT_ID', '')

# ================= 3. 监听规则 =================
if os.path.exists('config.json'):
    with open('config.json', 'r', encoding='utf-8') as f:
        RULES = json.load(f).get('rules', [])
else:
    # 兼容单频道逻辑
    TARGET_CHANNEL = os.getenv('TARGET_CHANNEL', '@jin10light')
    TARGET_TAG = os.getenv('TARGET_TAG', '')
    RULES = [
        {
            "chat": TARGET_CHANNEL,
            "tags": [TARGET_TAG] if TARGET_TAG else [],
            "senders": []
        }
    ]

# 提取所有的聊天对象 (去重)
LISTEN_CHATS = list(set([rule['chat'] for rule in RULES]))

def get_lark_tenant_access_token():
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    payload = {"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        if data.get("code") == 0:
            return data.get("tenant_access_token")
        else:
            logger.error(f"获取飞书Token失败: {data}")
            return None
    except Exception as e:
        logger.error(f"请求飞书Token异常: {e}")
        return None

def send_to_lark_group(text_content):
    token = get_lark_tenant_access_token()
    if not token:
        return

    url = "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8"
    }
    payload = {
        "receive_id": LARK_CHAT_ID,
        "msg_type": "text",
        "content": json.dumps({"text": text_content}, ensure_ascii=False)
    }
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        if data.get("code") == 0:
            logger.info("成功推送消息到飞书群聊！")
        else:
            logger.error(f"推送飞书消息失败: {data}")
    except Exception as e:
        logger.error(f"推送飞书消息异常: {e}")

client = TelegramClient(SESSION_NAME, API_ID, API_HASH)

@client.on(events.NewMessage(chats=LISTEN_CHATS))
async def handler(event):
    message_text = event.message.message or ""
    
    # 获取对话和发送者信息
    chat = await event.get_chat()
    sender = await event.get_sender()
    
    chat_username = getattr(chat, 'username', None)
    chat_title = getattr(chat, 'title', None)
    
    sender_username = getattr(sender, 'username', None)
    
    matched = False
    for rule in RULES:
        r_chat = rule.get('chat')
        # 判断聊天来源是否匹配
        chat_matched = False
        if chat_username and (r_chat == chat_username or r_chat == f"@{chat_username}"):
            chat_matched = True
        elif chat_title and r_chat == chat_title:
            chat_matched = True
            
        if not chat_matched:
            continue
            
        # 判断 tags
        r_tags = rule.get('tags', [])
        tag_matched = True
        if r_tags:
            tag_matched = any(tag in message_text for tag in r_tags)
            
        # 判断 senders
        r_senders = rule.get('senders', [])
        sender_matched = True
        if r_senders:
            sender_matched = False
            if sender_username:
                s_usernames = [s.replace('@', '').lower() for s in r_senders]
                if sender_username.lower() in s_usernames:
                    sender_matched = True
                    
        if tag_matched and sender_matched:
            matched = True
            break
            
    if matched:
        logger.info("检测到符合规则的新消息，准备推送...")
        send_to_lark_group(message_text)

async def main():
    logger.info("正在启动 Telegram 监听客户端...")
    await client.start()
    
    # 缓存所有对话实体，这样就能通过群名(title)来监听没有 username 的私有群
    logger.info("正在缓存对话列表(Dialogs)以便支持群组名称监听...")
    await client.get_dialogs()
    
    logger.info(f"成功连接！正在监听以下来源: {LISTEN_CHATS}")
    await client.run_until_disconnected()

if __name__ == '__main__':
    client.loop.run_until_complete(main())
