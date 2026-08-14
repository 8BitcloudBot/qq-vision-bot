-- ============================================================
--  隔离功能：截图 -> QQ 机器人（通义千问 VL 分析）-> 手机 QQ
--  独立热键 Ctrl+Shift+Q，不改动原有「截图->CodeBuddy」那套。
-- ============================================================

local SERVER = "https://YOUR_DOMAIN"   -- ← 改成你的服务器地址，例如 https://example.com（不要带结尾斜杠）
local MAC_FORWARD_TOKEN = "YOUR_MAC_FORWARD_TOKEN"  -- ← 改成 config.json 里 mac_forward_token 的值
local SAVE_DIR = "/tmp"   -- 截图临时存放

local function captureAndForwardToQQ()
    local prev = hs.application.frontmostApplication()

    -- 1) 截图存文件（无声）
    local path = SAVE_DIR .. "/qq_shot_" .. os.date("%Y%m%d%H%M%S") .. ".png"
    hs.execute("screencapture -x " .. path)
    hs.timer.usleep(350000)

    -- 2) 读图并 base64 后直传服务器，由服务器分析并推送到手机 QQ
    local f = io.open(path, "rb")
    if not f then
        print("[qq_screenshot_forward] 截图文件读取失败: " .. path)
        if prev then prev:activate(true) end
        return
    end
    local img_data = f:read("*a")
    f:close()
    local b64 = hs.base64.encode(img_data)
    hs.http.asyncPost(SERVER .. "/forward_from_mac",
        hs.json.encode({ image_b64 = b64, token = MAC_FORWARD_TOKEN }), {},
        function(status, body, hdr)
            if status ~= 200 then
                print("[qq_screenshot_forward] 转发失败 HTTP " .. tostring(status))
            end
        end)

    -- 3) 焦点交还原来的应用
    if prev then prev:activate(true) end
end

hs.hotkey.bind({ "ctrl", "shift" }, "q", captureAndForwardToQQ)
