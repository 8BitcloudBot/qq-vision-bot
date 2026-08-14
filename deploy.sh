#!/usr/bin/env bash
# 服务器端一键部署脚本（在轻量云服务器上执行）
# 前置：已通过 WinSCP/网页上传把 qq_vision_bot 目录放到 /opt/qq_vision_bot
set -e

APP_DIR="/opt/qq_vision_bot"
DOMAIN="your-domain.com"   # ← 改为你的服务器域名
PORT=8787

# 1. 安装 Python3（若无）
if ! command -v python3 &>/dev/null; then
    echo "[安装 Python3]"
    if command -v apt &>/dev/null; then
        apt update && apt install -y python3
    elif command -v yum &>/dev/null; then
        yum install -y python3
    fi
fi

# 2. 确保目录存在
mkdir -p "$APP_DIR"
cd "$APP_DIR"

# 3. 测试 Python 服务能否启动
python3 -m py_compile qq_vision_bot.py

# 4. 配置 Nginx（HTTP 模式，先跑通；HTTPS 后续再加）
NGINX_CONF="/etc/nginx/conf.d/qqbot.conf"
if [ -d /etc/nginx/conf.d ]; then
    echo "[配置 Nginx]"
    cat > "$NGINX_CONF" <<EOF
server {
    listen 80;
    server_name $DOMAIN;

    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF
    nginx -t && systemctl restart nginx
else
    echo "⚠️ 未找到 /etc/nginx/conf.d，跳过 Nginx 配置"
fi

# 5. systemd 常驻
SERVICE="/etc/systemd/system/qq-vision-bot.service"
cat > "$SERVICE" <<EOF
[Unit]
Description=QQ Vision Bot
After=network.target

[Service]
User=root
WorkingDirectory=$APP_DIR
ExecStart=/usr/bin/python3 -u $APP_DIR/qq_vision_bot.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable qq-vision-bot
systemctl restart qq-vision-bot
systemctl status qq-vision-bot --no-pager

echo ""
echo "✅ 部署完成。请访问 http://$DOMAIN/health 测试。"
echo "QQ 回调 URL 请填：http://$DOMAIN/qq/callback"
echo "若已配置 HTTPS，则填：https://$DOMAIN/qq/callback"
