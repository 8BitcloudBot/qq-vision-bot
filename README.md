# QQ 图片分析机器人（手机端自动看图）

> 隔离功能：完全不改动现有「截图 → CodeBuddy」那套。本功能用**独立热键**把截图转发到手机 QQ，并由通义千问 VL 自动分析后推回手机。

## 工作原理
- **Mac 端**：按 `Ctrl+Shift+Q` 截图 → 本地服务分析 → 推送到你绑定的手机 QQ。
- **手机端**：在 QQ 里直接给机器人发图片 → 机器人自动分析并回复文字。
- 后端 `qq_vision_bot.py` 纯 Python 标准库，零第三方依赖。

## 你需要填写的配置
1. 复制模板：`cp config.example.json config.json`
2. 在 `config.json` 填入：
   - `qwen_api_key`：DashScope API Key（通义千问，从 dashscope.aliyun.com 获取）
   - `qq_app_id` / `qq_client_secret`：QQ 机器人后台（q.qq.com）获取
   - `qwen_models`：可用视觉模型列表（带顺序降级，靠前的优先）
3. 可选：`mac_forward_token` 与 `mac_prompt`（Mac 截图转发专用，见下方 Hammerspoon 段）

> ⚠️ `config.json` 已被 `.gitignore` 忽略，不会提交到仓库，请妥善保存本地副本。

## QQ 机器人后台设置（关键）
1. 进入 https://q.qq.com 你的机器人 `codebuddy2QQbot` → 开发设置。
2. **把「事件订阅与回调地址」从 WebSocket 切换为 HTTP**。
3. 回调 URL 填：
   - HTTP 测试：`http://your-domain.com/qq/callback`
   - 生产建议：`https://your-domain.com/qq/callback`
4. 在「开发体验号码设置」里添加你自己的 QQ 号为体验用户。
5. 手机 QQ 搜索并打开你的机器人，发送「绑定」，完成 openid 绑定。

## 服务器部署步骤
1. 把本地 `qq_vision_bot/` 整个目录上传到服务器 `/opt/qq_vision_bot`。
2. 在服务器网页终端执行：
   ```bash
   chmod +x /opt/qq_vision_bot/deploy.sh
   /opt/qq_vision_bot/deploy.sh
   ```
3. 浏览器访问 `http://your-domain.com/health`，返回 `{"ok":true}` 即成功。

## 可选：开启 HTTPS
若 QQ 后台要求回调 URL 必须是 HTTPS：
1. 在阿里云「数字证书管理服务」申请免费 DV 证书（个人测试证书免费版）。
2. 下载 Nginx 格式证书（通常得到 `.pem` 和 `.key`）。
3. 上传到服务器，例如 `/etc/nginx/ssl/your-domain.com.pem` 和 `.key`。
4. 编辑 `/etc/nginx/conf.d/qqbot.conf`，改成：
   ```nginx
   server {
       listen 443 ssl;
       server_name your-domain.com;

       ssl_certificate /etc/nginx/ssl/your-domain.com.pem;
       ssl_certificate_key /etc/nginx/ssl/your-domain.com.key;

       location / {
           proxy_pass http://127.0.0.1:8787;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }

   server {
       listen 80;
       server_name your-domain.com;
       return 301 https://$host$request_uri;
   }
   ```
5. `nginx -t && systemctl restart nginx`
6. QQ 后台回调 URL 改为 `https://your-domain.com/qq/callback`

## 本地 Hammerspoon
`~/.hammerspoon/init.lua` 已追加加载 `qq_screenshot_forward.lua`。
Reload Config 后：
- 原 `Ctrl+Shift+Space` / `Ctrl+Shift+Enter` → 截图到 CodeBuddy（**不变**）
- 新增 `Ctrl+Shift+Q` → 截图并推到手机 QQ（经通义千问分析）

## 调试
- 服务日志：`journalctl -u qq-vision-bot -f`
- Nginx 日志：`/var/log/nginx/error.log`
- 若 Mac 端转发无反应，确认服务在运行且已绑定 openid。

## 备注
- QQ 回调签名/接口字段如与官方文档有出入，以 https://bot.q.qq.com/wiki/ 为准微调 `qq_vision_bot.py`。
