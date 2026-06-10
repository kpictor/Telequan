import os
import json
import logging
import threading
import asyncio
import requests
import time
from dotenv import load_dotenv
from telethon import TelegramClient, events

import lark_oapi as lark
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1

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
    TARGET_CHANNEL = os.getenv('TARGET_CHANNEL', '@jin10light')
    TARGET_TAG = os.getenv('TARGET_TAG', '')
    RULES = [
        {
            "chat": TARGET_CHANNEL,
            "tags": [TARGET_TAG] if TARGET_TAG else [],
            "senders": []
        }
    ]

LISTEN_CHATS = list(set([rule['chat'] for rule in RULES]))

# 全局存储 Telethon 的事件循环
telethon_loop = None

# 全局存储最后一次发送飞书消息触发的时间戳
global_last_trigger_time = 0

def get_lark_tenant_access_token():
    url = "https://open.larksuite.com/open-apis/auth/v3/tenant_access_token/internal"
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

    url = "https://open.larksuite.com/open-apis/im/v1/messages?receive_id_type=chat_id"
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

# 初始化 Telethon 客户端
client = TelegramClient(SESSION_NAME, API_ID, API_HASH)

@client.on(events.NewMessage(chats=LISTEN_CHATS))
async def handler(event):
    message_text = event.message.message or ""
    
    chat = await event.get_chat()
    sender = await event.get_sender()
    
    chat_username = getattr(chat, 'username', None)
    chat_title = getattr(chat, 'title', None)
    chat_id = getattr(chat, 'id', None)
    
    sender_username = getattr(sender, 'username', None)
    
    matched = False
    for rule in RULES:
        r_chat = rule.get('chat')
        chat_matched = False
        if chat_username and (r_chat == chat_username or r_chat == f"@{chat_username}"):
            chat_matched = True
        elif chat_title and str(r_chat) == str(chat_title):
            chat_matched = True
        elif chat_id and (str(r_chat) == str(chat_id) or str(r_chat) == f"-100{chat_id}" or f"-100{r_chat}" == str(chat_id)):
            chat_matched = True
            
        if not chat_matched:
            continue
            
        r_tags = rule.get('tags', [])
        tag_matched = True
        if r_tags:
            tag_matched = any(tag in message_text for tag in r_tags)
            
        r_senders = rule.get('senders', [])
        sender_matched = True
        if r_senders:
            sender_matched = False
            if sender_username:
                s_usernames = [s.replace('@', '').lower() for s in r_senders]
                if sender_username.lower() in s_usernames:
                    sender_matched = True
                    
        if tag_matched and sender_matched:
            active_window_only = rule.get("active_window_only", False)
            if active_window_only:
                window_seconds = rule.get("window_seconds", 120)
                if time.time() - global_last_trigger_time > window_seconds:
                    logger.info(f"忽略消息：触发了限时监控规则，目前处于 2 分钟外静默期。")
                    continue
            matched = True
            break
            
    if matched:
        logger.info("检测到符合规则的 Telegram 消息，准备推送到飞书...")
        # 将同步的网络请求放入线程池，防止阻塞 Telegram 事件循环，导致消息严重延迟
        asyncio.get_running_loop().run_in_executor(None, send_to_lark_group, message_text)


# ================= 4. 飞书长连接监听配置 (Lark -> Telegram) =================
def on_lark_message(data: P2ImMessageReceiveV1):
    try:
        msg_type = data.event.message.message_type
        if msg_type != "text":
            return
        
        chat_type = data.event.message.chat_type
        # 1. 如果是私聊(p2p)，直接忽略
        if chat_type == "p2p":
            return
            
        # 2. 如果是群聊，但没有艾特任何人，也直接忽略
        mentions = data.event.message.mentions
        if not mentions:
            return
            
        # 飞书消息内容是 JSON 字符串，例如 '{"text":"@_user_1  你好"}'
        content_str = data.event.message.content
        content_json = json.loads(content_str)
        text = content_json.get("text", "")
        
        # 清理掉占位符如 @_user_1
        clean_text = text
        for m in mentions:
            if m.key:
                clean_text = clean_text.replace(m.key, "").strip()
        
        # 去掉前面的隐藏占位符或多余空格
        clean_text = clean_text.strip()
        
        if not clean_text:
            return
            
        logger.info(f"收到飞书消息: {clean_text}，准备转发到 Telegram...")
        
        # 追加 @Flick_Trade_Bot
        final_text = f"{clean_text} @Flick_Trade_Bot"
        
        global global_last_trigger_time
        global_last_trigger_time = time.time()
        
        if telethon_loop and not telethon_loop.is_closed():
            asyncio.run_coroutine_threadsafe(
                client.send_message(-1002504775610, final_text, reply_to=497612),
                telethon_loop
            )
        else:
            logger.error("Telethon Event Loop 不可用，无法发送消息。")
            
    except Exception as e:
        logger.error(f"处理飞书消息异常: {e}")

def start_lark_ws():
    logger.info("启动飞书 WebSocket 监听线程...")
    # 为当前新线程创建一个新的事件循环，避免占用主线程的循环
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # 动态修补 lark_oapi 的坑：它在模块级别全局缓存了主线程的 loop
    import lark_oapi.ws.client
    lark_oapi.ws.client.loop = loop
    
    event_handler = lark.EventDispatcherHandler.builder("", "") \
        .register_p2_im_message_receive_v1(on_lark_message) \
        .build()
        
    try:
        cli = lark.ws.Client(LARK_APP_ID, LARK_APP_SECRET, event_handler=event_handler, domain=lark.LARK_DOMAIN)
        cli.start()
    except Exception as e:
        logger.error(f"飞书 WebSocket 启动失败: {e}")
        logger.error("如果你看到 1000040351 Incorrect domain name 错误，这通常意味着你在后台没有选择正确的【长连接模式】！请确保你在“事件订阅”中将模式切换为 WebSocket。")


async def main():
    global telethon_loop
    telethon_loop = asyncio.get_running_loop()
    
    logger.info("正在启动 Telegram 监听客户端...")
    await client.start()
    
    logger.info("正在缓存对话列表(Dialogs)以便支持群组名称监听...")
    await client.get_dialogs()
    
    logger.info(f"成功连接！正在监听以下来源: {LISTEN_CHATS}")
    
    # 启动飞书长连接监听线程
    if LARK_APP_ID and LARK_APP_SECRET:
        lark_thread = threading.Thread(target=start_lark_ws, daemon=True)
        lark_thread.start()
    else:
        logger.warning("未配置 LARK_APP_ID 或 LARK_APP_SECRET，飞书消息监听不会启动。")
    
    # 保持运行直到断开连接
    await client.run_until_disconnected()

if __name__ == '__main__':
    client.loop.run_until_complete(main())
