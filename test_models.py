#!/usr/bin/env python3
"""测试 DashScope 下各模型对图片的理解能力，并输出可用模型列表。"""
import json
import base64
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError

API_KEY = os.environ.get("DASHSCOPE_API_KEY", "YOUR_DASHSCOPE_API_KEY")  # 或在此填入你的 DashScope API Key
MODELS = [
    "qwen3.7-flash-2026-07-15",
    "qwen3.7-plus",
    "qwen3.7-max-2026-05-17",
    "qwen3.7-max-2026-06-08",
    "qwen3.7-max-preview",
    "qwen3.7-max",
]

# 放一张测试图片到工程目录下，文件名如下（或改成你的图片路径）
TEST_IMAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_image.jpg")
PROMPT = "请简要描述这张图片的内容，如果有文字请提取。"


def test_model(model: str, image_bytes: bytes) -> dict:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": model,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"image": f"data:image/jpeg;base64,{b64}"},
                        {"text": PROMPT},
                    ],
                }
            ]
        },
    }
    req = Request(
        "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
        out = data["output"]["choices"][0]["message"]["content"]
        texts = [item["text"] for item in out if isinstance(item, dict) and item.get("text")]
        return {"ok": True, "text": "\n".join(texts).strip()[:120]}
    except HTTPError as e:
        body = e.read().decode("utf-8", "ignore")[:300]
        return {"ok": False, "error": f"HTTP {e.code}: {body}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def main():
    if not os.path.exists(TEST_IMAGE):
        print(f"测试图片不存在: {TEST_IMAGE}")
        return
    with open(TEST_IMAGE, "rb") as f:
        img = f.read()
    print(f"测试图片大小: {len(img)} bytes\n")
    for model in MODELS:
        print(f"=== {model} ===")
        res = test_model(model, img)
        if res["ok"]:
            print(f"✅ 可用\n{res['text']}\n")
        else:
            print(f"❌ 失败: {res['error']}\n")


if __name__ == "__main__":
    main()
