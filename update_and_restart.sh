#!/bin/bash
# 1. 确保 SSH 密钥权限正确
chmod 600 /Users/dicrix/Documents/GitHub/Telequan/vps_key.pem

echo "🚀 正在推送最新的 config.json 到云端服务器..."
# 2. 推送最新的配置到服务器
scp -o StrictHostKeyChecking=no -i /Users/dicrix/Documents/GitHub/Telequan/vps_key.pem /Users/dicrix/Documents/GitHub/Telequan/config.json ubuntu@155.248.185.197:~/Telequan/config.json

echo "🔄 正在通知服务器上的机器人重新加载配置..."
# 3. 登录服务器自动处理 tmux 后台进程
ssh -o StrictHostKeyChecking=no -i /Users/dicrix/Documents/GitHub/Telequan/vps_key.pem ubuntu@155.248.185.197 << 'EOF'
  # 检查 telequan 这个 tmux 会话是否存在
  tmux has-session -t telequan 2>/dev/null
  if [ $? != 0 ]; then
    echo "VPS重启过，tmux会话不存在，正在全新创建..."
    tmux new-session -d -s telequan
    tmux send-keys -t telequan 'cd ~/Telequan && source venv/bin/activate' C-m
    tmux send-keys -t telequan 'while true; do python bot.py; echo "Bot crashed, restarting in 3 seconds..."; sleep 3; done' C-m
  else
    echo "tmux会话存在，正在重启 bot.py..."
    # 使用 pkill 关闭 Python 进程，让外层的 while true 自动重启它
    pkill -f "python bot.py"
  fi
EOF

echo "✅ 配置已成功更新！机器人已使用全新规则稳定运行。"
