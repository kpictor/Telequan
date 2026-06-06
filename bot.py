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

# 监听的频道用户名
TARGET_CHANNEL = os.getenv('TARGET_CHANNEL', '@Financial_Express')
# 需要监听的关键词/标签 (留空则监听所有内容)
TARGET_TAG = os.getenv('TARGET_TAG', '')

# ================= 2. 飞书 (Lark) 配置 =================
LARK_APP_ID = os.getenv('LARK_APP_ID', '')
LARK_APP_SECRET = os.getenv('LARK_APP_SECRET', '')
# 飞书群聊的 chat_id
LARK_CHAT_ID = os.getenv('LARK_CHAT_ID', '')

def get_lark_tenant_access_token():
    """获取飞书的 tenant_access_token"""
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    headers = {
        "Content-Type": "application/json; charset=utf-8"
    }
    payload = {
        "app_id": LARK_APP_ID,
        "app_secret": LARK_APP_SECRET
    }
    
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
    """发送消息到飞书群聊"""
    token = get_lark_tenant_access_token()
    if not token:
        logger.error("无法获取飞书Token，消息发送取消。")
        return

    url = "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8"
    }
    
    # 构造飞书文本消息体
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

@client.on(events.NewMessage(chats=TARGET_CHANNEL))
async def handler(event):
    message_text = event.message.message or ""
    if not TARGET_TAG or TARGET_TAG in message_text:
        logger.info(f"检测到新消息，准备推送...")
        
        # 提取消息内容
        push_content = f"【Telegram 推送】\n来源: {TARGET_CHANNEL}\n\n{message_text}"
        
        # 发送到飞书群
        send_to_lark_group(push_content)

async def main():
    logger.info("正在启动 Telegram 监听客户端...")
    # 这一步会提示你输入手机号和验证码来进行登录验证
    await client.start()
    logger.info(f"成功连接！正在监听 {TARGET_CHANNEL} 的消息...")
    
    # 保持运行直到断开连接
    await client.run_until_disconnected()

if __name__ == '__main__':
    client.loop.run_until_complete(main())
