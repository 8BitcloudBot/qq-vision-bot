#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QQ 图片分析机器人（隔离功能，不依赖现有截图->CodeBuddy 方案）
------------------------------------------------------------
职责：
  1) 接收手机 QQ 发来的图片 -> 通义千问 VL 分析 -> 文字回复到 QQ（手机端）
  2) 接收 Mac 本地转发请求 /forward_from_mac（截图路径）-> 分析 -> 推送到手机 QQ
依赖：Python 3 标准库 + cryptography（Ed25519 验签）
运行：python3 qq_vision_bot.py   （需先在 config.json 填好密钥）
"""
import json
import os
import base64
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
OPENID_PATH = os.path.join(BASE_DIR, "qq_user_openid.txt")

DEFAULT_CONFIG = {
    "server_port": 8787,
    "qwen_api_key": "YOUR_DASHSCOPE_API_KEY",
    "qwen_models": [
        "qwen3.7-flash-2026-07-15",
        "qwen3.7-plus",
        "qwen3.7-max-2026-06-08"
    ],
    "qwen_prompt": "请详细描述这张图片的内容；如果图片里有文字、界面、文档或数据，请尽量提取并解读其含义。",
    "qq_app_id": "YOUR_QQ_BOT_APPID",
    "qq_client_secret": "YOUR_QQ_BOT_SECRET",
    "qq_callback_verify_token": "YOUR_VERIFY_TOKEN"
}

# ----------------------------- 配置 -----------------------------
def load_config():
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        print(f"[初始化] 已生成 config.json，请填入密钥后重新运行：{CONFIG_PATH}")
        raise SystemExit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

CFG = load_config()

# --------------------------- Ed25519 派生（按 QQ 官方：botSecret 重复拼接至 32 字节作 seed）---------------------------
def _derive_seed(secret: str) -> bytes:
    s = secret
    while len(s) < 32:
        s = s + s  # strings.Repeat(seed, 2)
    return s[:32].encode("utf-8")

_ED_KEY = None
def ed_private_key():
    global _ED_KEY
    if _ED_KEY is None:
        seed = _derive_seed(CFG["qq_client_secret"])
        _ED_KEY = Ed25519PrivateKey.from_private_bytes(seed)
    return _ED_KEY

# --------------------------- QQ 令牌缓存 ---------------------------
_token_cache = {"token": None, "expire": 0}
_token_lock = threading.Lock()

def get_qq_app_token():
    now = time.time()
    with _token_lock:
        if _token_cache["token"] and now < _token_cache["expire"] - 60:
            return _token_cache["token"]
    url = "https://bots.qq.com/app/getAppAccessToken"
    body = json.dumps({
        "appId": CFG["qq_app_id"],
        "clientSecret": CFG["qq_client_secret"]
    }).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        tok = data.get("access_token")
        exp = int(data.get("expires_in", 7200))
        with _token_lock:
            _token_cache["token"] = tok
            _token_cache["expire"] = time.time() + exp
        return tok
    except Exception as e:
        print(f"[QQ令牌] 获取失败: {e}")
        return None

# --------------------------- 通义千问 VL（多模型降级）---------------------------
def _call_qwen_single(model: str, image_bytes: bytes, prompt: str) -> str:
    api_key = CFG["qwen_api_key"]
    if not api_key or api_key.startswith("YOUR_"):
        raise RuntimeError("未配置 qwen_api_key")
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    payload = {
        "model": model,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"image": f"data:image/png;base64,{b64}"},
                        {"text": prompt}
                    ]
                }
            ]
        }
    }
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    )
    with urlopen(req, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8"))
    out = data["output"]["choices"][0]["message"]["content"]
    parts = [item["text"] for item in out if isinstance(item, dict) and item.get("text")]
    text = "\n".join(parts).strip()
    if not text:
        raise RuntimeError("模型返回空文本")
    return text


def parse_content(raw):
    """QQ C2C 文本 content 可能是 JSON 字符串 {"text":"..."} 或纯文本"""
    if not raw:
        return ""
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict) and obj.get("text"):
            return obj["text"]
    except Exception:
        pass
    return raw

def _call_qwen_text(model, text):
    api_key = CFG["qwen_api_key"]
    if not api_key or api_key.startswith("YOUR_"):
        raise RuntimeError("未配置 qwen_api_key")
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    payload = {"model": model, "input": {"messages": [{"role": "user", "content": [{"text": text}]}]}}
    req = Request(url, data=json.dumps(payload).encode("utf-8"),
                  headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    with urlopen(req, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8"))
    out = data["output"]["choices"][0]["message"]["content"]
    parts = [item["text"] for item in out if isinstance(item, dict) and item.get("text")]
    text = "\n".join(parts).strip()
    if not text:
        raise RuntimeError("模型返回空文本")
    return text

def ask_text(text):
    models = CFG.get("qwen_models", [])
    last = ""
    for m in models:
        try:
            print(f"[千问] 文本尝试: {m}")
            r = _call_qwen_text(m, text)
            print(f"[千问] 文本 {m} 成功")
            return r
        except Exception as e:
            last = f"{m}: {e}"
            print(f"[千问] 文本 {last}")
    return f"（文本模型调用失败：{last}）"

def analyze_image(image_bytes: bytes, prompt: str = None) -> str:
    prompt = prompt or CFG.get("qwen_prompt", "请描述这张图片。")
    models = CFG.get("qwen_models", [])
    if not models:
        return "（未配置 qwen_models）"
    last_error = ""
    for model in models:
        try:
            print(f"[千问] 尝试模型: {model}")
            result = _call_qwen_single(model, image_bytes, prompt)
            print(f"[千问] {model} 成功")
            return result
        except HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:200]
            last_error = f"{model} HTTP {e.code}: {body}"
            print(f"[千问] {last_error}")
        except Exception as e:
            last_error = f"{model}: {e}"
            print(f"[千问] {last_error}")
    return f"（所有模型都失败了，最后错误：{last_error}）"

# --------------------------- QQ 发送 ---------------------------
def send_c2c_text(openid: str, text: str) -> bool:
    token = get_qq_app_token()
    if not token or not openid:
        print("[QQ发送] 缺少 token 或 openid，无法推送。")
        return False
    url = f"https://api.sgroup.qq.com/v2/users/{openid}/messages"
    body = {
        "msg_type": 0,  # 0=文本
        "content": text
    }
    req = Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"QQBot {token}", "Content-Type": "application/json"}
    )
    try:
        with urlopen(req, timeout=15) as r:
            print(f"[QQ发送] 已推送到 {openid[:6]}... 状态 {r.status}")
        return True
    except Exception as e:
        print(f"[QQ发送] 失败: {e}")
        return False

def download_qq_image(url: str) -> bytes:
    token = get_qq_app_token()
    req = Request(url, headers={"Authorization": f"QQBot {token}"})
    try:
        with urlopen(req, timeout=30) as r:
            return r.read()
    except Exception as e:
        print(f"[QQ下载] 图片下载失败: {e}")
        return b""

# --------------------------- openid 绑定 ---------------------------
def load_openid() -> str:
    if os.path.exists(OPENID_PATH):
        with open(OPENID_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""

def save_openid(openid: str):
    with open(OPENID_PATH, "w", encoding="utf-8") as f:
        f.write(openid)
    print(f"[绑定] 已记录手机 QQ openid: {openid[:6]}...")

# --------------------------- QQ 回调（Ed25519）---------------------------

# 幂等去重：已处理事件 ID，避免 QQ 平台超时重发导致重复回复
SEEN_IDS = set()
SEEN_LOCK = threading.Lock()

def verify_event_signature(timestamp: str, sig_hex: str, raw_body: bytes) -> bool:
    """事件消息回调验签：Ed25519(公钥, timestamp + body) == sig_hex"""
    if not timestamp or not sig_hex:
        return False
    try:
        pub = ed_private_key().public_key()
        msg = timestamp.encode("utf-8") + raw_body
        pub.verify(bytes.fromhex(sig_hex), msg)
        return True
    except Exception:
        return False

# --------------------------- HTTP 服务 ---------------------------
class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"ok": True})
            return
        self._send(200, {"ok": True})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""

        # 1) Mac 本地转发：/forward_from_mac（需 token；支持 image_b64 或本地 path）
        if self.path.startswith("/forward_from_mac"):
            try:
                data = json.loads(body or b"{}")
                if data.get("token") != CFG.get("mac_forward_token"):
                    self._send(403, {"error": "forbidden"})
                    return
                img = b""
                if data.get("image_b64"):
                    img = base64.b64decode(data["image_b64"])
                else:
                    lp = data.get("path") or data.get("image_path")
                    if lp and os.path.exists(lp):
                        with open(lp, "rb") as f:
                            img = f.read()
                if not img:
                    self._send(400, {"error": "缺少有效图片或 path"})
                    return
                print(f"[转发] 收到 Mac 截图字节: {len(img)}")
                prompt = CFG.get("mac_prompt") or CFG.get("qwen_prompt", "请描述这张图片。")
                try:
                    result = analyze_image(img, prompt=prompt)
                except Exception as e:
                    print(f"[转发] 分析失败(不推送): {e}")
                    self._send(200, {"ok": False, "error": str(e)})
                    return
                ok = send_c2c_text(load_openid(), "\ud83d\udcf8 题目分析：\n" + result)
                self._send(200, {"ok": ok, "analysis": result[:500]})
            except Exception as e:
                self._send(500, {"error": str(e)})
            return
        # 2) QQ 回调：/qq/callback
        if self.path.startswith("/qq/callback"):
            try:
                evt = json.loads(body) if body else {}
                op = evt.get("op")
                d = evt.get("d", {})

                # 2a) URL 校验请求（op=13）：Ed25519 签名 plain_token 返回
                if op == 13 or "plain_token" in d:
                    event_ts = str(d.get("event_ts", ""))
                    plain = str(d.get("plain_token", ""))
                    msg = (event_ts + plain).encode("utf-8")
                    signature = ed_private_key().sign(msg).hex()
                    self._send(200, {"plain_token": plain, "signature": signature})
                    print("[回调] 已响应 URL 校验")
                    return

                # 2b) 事件消息：Ed25519 验签（X-Signature-Timestamp + X-Signature-Ed25519）
                ts = self.headers.get("X-Signature-Timestamp", "")
                sig = self.headers.get("X-Signature-Ed25519", "")
                if not verify_event_signature(ts, sig, body):
                    self._send(401, {"error": "signature invalid"})
                    return

                # 幂等：同一事件只处理一次（平台超时/未确认会重发同一事件）
                event_id = str(d.get("id") or d.get("msg_id") or d.get("event_id") or "")
                if event_id:
                    with SEEN_LOCK:
                        if event_id in SEEN_IDS:
                            self._send(200, {"ok": True})
                            return
                        SEEN_IDS.add(event_id)
                        if len(SEEN_IDS) > 2000:
                            SEEN_IDS.clear()

                # 立即回 200，避免平台因处理耗时过长而重发；分析/回复放后台线程
                self._send(200, {"ok": True})

                def _work():
                    try:
                        author = d.get("author", {})
                        openid = author.get("user_openid") or d.get("user_openid") or author.get("id")
                        content = parse_content(d.get("content", ""))
                        save_openid(openid)
                        if content.strip() in ("绑定", "bind", "绑定手机"):
                            send_c2c_text(openid, "✅ 已绑定，之后 Mac 截图会自动推送到此 QQ。直接发图片也能分析。")
                            return
                        attachments = d.get("attachments") or []
                        img = b""
                        for att in attachments:
                            u = att.get("url")
                            if u:
                                img = download_qq_image(u)
                                break
                        if img:
                            send_c2c_text(openid, "🖼️ 图片分析结果：\n" + analyze_image(img))
                        elif content.strip():
                            send_c2c_text(openid, "💬 " + ask_text(content))
                    except Exception as e:
                        print(f"[后台处理] 异常: {e}")
                threading.Thread(target=_work, daemon=True).start()
            except Exception as e:
                self._send(500, {"error": str(e)})
            return

        self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        print("[HTTP] " + fmt % args)

def main():
    port = int(CFG.get("server_port", 8787))
    srv = HTTPServer(("0.0.0.0", port), Handler)
    print(f"[启动] QQ 视觉分析机器人监听 http://0.0.0.0:{port}")
    print(f"[绑定] 当前手机 openid: {load_openid() or '（未绑定，先在 QQ 给机器人发条消息）'}")
    srv.serve_forever()

if __name__ == "__main__":
    main()
