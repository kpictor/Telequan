import os
import requests
from dotenv import load_dotenv

load_dotenv()

LARK_APP_ID = os.getenv('LARK_APP_ID', '')
LARK_APP_SECRET = os.getenv('LARK_APP_SECRET', '')

def get_lark_tenant_access_token():
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}
    res = requests.post(url, json=payload).json()
    return res.get("tenant_access_token")

def list_bot_groups():
    token = get_lark_tenant_access_token()
    if not token:
        print("无法获取Token")
        return
        
    url = "https://open.feishu.cn/open-apis/im/v1/chats"
    headers = {"Authorization": f"Bearer {token}"}
    res = requests.get(url, headers=headers).json()
    
    if res.get("code") == 0:
        items = res.get("data", {}).get("items", [])
        if not items:
            print("机器人还没有加入任何群聊。请先在飞书中将该机器人拉入你需要推送的群聊，然后再运行此脚本。")
        else:
            print("========== 找到以下群聊 ==========")
            for item in items:
                print(f"群名称: {item.get('name')}\nChat ID: {item.get('chat_id')}\n")
            print("请复制目标群聊的 Chat ID 并填入 bot.py 中的 LARK_CHAT_ID。")
    else:
        print(f"获取群聊列表失败: {res}\n(提示: 请确保在飞书开发者后台开启了 '获取群组信息' 或相应权限)")

if __name__ == '__main__':
    list_bot_groups()
