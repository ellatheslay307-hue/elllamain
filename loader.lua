-- Ella Loader : -- /Ella Loader
local USERNAME = "your_username"
local KEY = "ELLA-YOUR-KEY-HERE"
local HWID = (gethwid and tostring(gethwid())) or tostring(game:GetService("RbxAnalyticsService"):GetClientId())
local HttpService = game:GetService("HttpService")

local ok, response = pcall(function()
    local request = request or (syn and syn.request) or (http and http.request) or (fluxus and fluxus.request) or http_request
    if not request then error("Executor does not support HTTP requests.") end
    return request({
        Url = "https://ayeshamainuii.onrender.com/",
        Method = "POST",
        Headers = { ["Content-Type"] = "application/json" },
        Body = HttpService:JSONEncode({ username = USERNAME, key = KEY, hwid = HWID, user_id = tostring(game:GetService("Players").LocalPlayer.UserId) })
    })
end)

if not ok then error("[snow.hub] Could not reach server: " .. tostring(response)) end

local data = HttpService:JSONDecode(response.Body)
if not data.success then
    if data.reason == "HWID mismatch" then
        game:GetService("Players").LocalPlayer:Kick("Wrong device detected. Reset your HWID in the panel.")
    end
    error("[snow.hub] " .. (data.reason or "Unknown error"))
end

loadstring(data.chunk)()
