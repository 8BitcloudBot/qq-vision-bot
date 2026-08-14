import io

p = "/etc/nginx/conf.d/YOUR_DOMAIN.conf"  # 改为你服务器上对应的 nginx 配置文件名
s = open(p, encoding="utf-8").read()

block = r'''    # ===== QQ 视觉分析机器人（隔离功能）=====
    location = /health {
        proxy_pass http://127.0.0.1:8787/health;
        proxy_set_header Host $host;
    }
    location /qq/ {
        proxy_pass http://127.0.0.1:8787;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    location /forward_from_mac {
        proxy_pass http://127.0.0.1:8787/forward_from_mac;
        proxy_set_header Host $host;
    }

'''

idx = s.find("    location / {")
if idx == -1:
    raise SystemExit("location / not found")
s = s[:idx] + block + s[idx:]
open(p, "w", encoding="utf-8").write(s)
print("INSERTED_OK")
