-- ============================================================
--  截图 -> 自动放进 CodeBuddy 聊天 -> 发送  (Hammerspoon)
--  全程无需手动点击 CodeBuddy 窗口，脚本自动切换焦点。
--
--  快捷键：
--    Ctrl + Shift + Space : 全屏截图 -> 自动聚焦 CodeBuddy -> 粘贴到聊天框
--                           -> 焦点交还你原来的应用（如浏览器），你继续浏览
--    Ctrl + Shift + Enter : 自动聚焦 CodeBuddy -> 发送 -> 留在 CodeBuddy 看回复
--
--  依赖：CodeBuddy 的 keybindings.json 里需把 interactiveSession.focusInput
--        绑定到 Cmd+Shift+0（本脚本已自动写入）。
-- ============================================================

------------------ 配置区（一般无需改动）-------------------

-- CodeBuddy 在 macOS 里的应用名（会自动尝试列表里的每个名字）
local CODEBUDDY_NAMES = { "CodeBuddy CN", "CodeBuddy", "CodeBuddy AI" }

-- 聚焦聊天输入框的快捷键（必须与 CodeBuddy keybindings.json 一致）
local CHAT_FOCUS_MODS = { "cmd", "shift" }
local CHAT_FOCUS_KEY  = "0"   -- 即 Cmd+Shift+0

-- 发送用的键：默认 Enter 提交。
-- 若你 CodeBuddy 设置里是“⌘回车”发送，改成下面两行：
--   local SEND_MODS = { "cmd" }
--   local SEND_KEY  = "return"
local SEND_MODS = {}
local SEND_KEY  = "return"

-- 截图后是否把焦点交还到你原来的应用（浏览器等）。
-- true=交还（你继续浏览）；false=留在 CodeBuddy
local RETURN_FOCUS_AFTER_PASTE = true

-------------------------------------------------------------

local prevApp = nil

local function findCodeBuddy()
    for _, name in ipairs(CODEBUDDY_NAMES) do
        local app = hs.application.get(name)
        if app then return app end
    end
    return nil
end

local function focusChat()
    hs.eventtap.keyStroke(CHAT_FOCUS_MODS, CHAT_FOCUS_KEY)
    hs.timer.usleep(150000)
end

local function captureAndPaste()
    prevApp = hs.application.frontmostApplication()

    -- 1) 截图到剪贴板（无声、整屏）
    hs.execute("screencapture -c -x")
    hs.timer.usleep(250000)

    -- 2) 找到并聚焦 CodeBuddy
    local app = findCodeBuddy()
    if not app then
        hs.alert.show("⚠️ 没找到 CodeBuddy，请确认它已打开")
        return
    end
    app:activate(true)
    hs.timer.usleep(300000)

    -- 3) 聚焦聊天输入框并粘贴
    focusChat()
    hs.eventtap.keyStroke({ "cmd" }, "v")
    hs.timer.usleep(150000)

    -- 4) 把焦点交还你原来的应用（继续浏览）
    if RETURN_FOCUS_AFTER_PASTE and prevApp then
        prevApp:activate(true)
    end
end

local function sendInChat()
    prevApp = hs.application.frontmostApplication()

    local app = findCodeBuddy()
    if not app then
        hs.alert.show("⚠️ 没找到 CodeBuddy，请确认它已打开")
        return
    end
    app:activate(true)
    hs.timer.usleep(300000)

    focusChat()  -- 确保聊天输入框有焦点，回车才会发送
    hs.eventtap.keyStroke(SEND_MODS, SEND_KEY)

    -- 发送后留在 CodeBuddy 看回复。
    -- 若你想发送后自动交还浏览器，取消下一行注释：
    -- if prevApp then prevApp:activate(true) end
end

hs.hotkey.bind({ "ctrl", "shift" }, "space",  captureAndPaste)
hs.hotkey.bind({ "ctrl", "shift" }, "return", sendInChat)
