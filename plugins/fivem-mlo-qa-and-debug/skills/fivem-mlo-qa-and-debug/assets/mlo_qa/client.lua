-- mlo_qa: MLOの動作確認を助ける、テストサーバー専用のリソース。
-- server.cfg に「setr mlo_qa true」があるときだけ動く。ゲームの状態は変更しない。
-- 画面とコンソールの文字は、文字化けを避けるため英数字だけにしている。
--
--   /mloqa          現在の部屋の表示を切り替える
--   /mloqa portals  Portalの枠と向きの表示を切り替える（矢印は Room From -> Room To）
--   /mloqa scan     今いるMLOの全部屋で、床の当たり判定を調べる
--   /mloqa mark 文  気づいたことを、今の場所と一緒に記録する（英数字）
--   /mloqa report   記録をF8コンソールに出す
--   /mloqa clear    記録を消す

if GetConvar('mlo_qa', 'false') ~= 'true' then return end

local GRID = 0.5            -- 床を調べる間隔（m）
local PROBES_PER_FRAME = 25
local MAX_LOG = 300

local hud, portals, scanning = false, false, false
local log, holes = {}, {}
local last = { interior = 0, room = -1 }
local home = nil            -- 最後にいたMLO（番号、部屋、座標の軸）

local function fmt(p) return ('%.2f, %.2f, %.2f'):format(p.x, p.y, p.z) end

local function record(level, text, p)
    p = p or GetEntityCoords(PlayerPedId())
    local line = ('[%s] %s @ %s'):format(level, text, fmt(p))
    if #log >= MAX_LOG then table.remove(log, 1) end
    log[#log + 1] = line
    print('[mlo_qa] ' .. line)
end

local function toWorld(interior, x, y, z)
    return GetOffsetFromInteriorInWorldCoords(interior, x + 0.0, y + 0.0, z + 0.0)
end

local function describe(interior)
    local info = { id = interior, rooms = {} }
    for i = 0, GetInteriorRoomCount(interior) - 1 do
        local x1, y1, z1, x2, y2, z2 = GetInteriorRoomExtents(interior, i)
        info.rooms[i] = { name = GetInteriorRoomName(interior, i), min = { x1, y1, z1 }, max = { x2, y2, z2 } }
    end
    -- ワールド座標をMLOのローカル座標へ戻すための軸
    local o, x, y, z = toWorld(interior, 0, 0, 0), toWorld(interior, 1, 0, 0), toWorld(interior, 0, 1, 0), toWorld(interior, 0, 0, 1)
    info.origin = o
    info.axes = { { x.x - o.x, x.y - o.y, x.z - o.z }, { y.x - o.x, y.y - o.y, y.z - o.z }, { z.x - o.x, z.y - o.y, z.z - o.z } }
    return info
end

-- 座標がどの部屋のBoundsに入っているか（limboの0番は除く）。なければ nil
local function roomByBounds(info, p, margin)
    local d = { p.x - info.origin.x, p.y - info.origin.y, p.z - info.origin.z }
    local l = {}
    for i, a in ipairs(info.axes) do l[i] = d[1] * a[1] + d[2] * a[2] + d[3] * a[3] end
    for i, r in pairs(info.rooms) do
        if i ~= 0 then
            local inside = true
            for k = 1, 3 do
                if l[k] < r.min[k] + margin or l[k] > r.max[k] - margin then inside = false end
            end
            if inside then return i end
        end
    end
    return nil
end

local function current()
    local ped = PlayerPedId()
    local interior = GetInteriorFromEntity(ped)
    if interior == 0 then return 0, -1 end
    return interior, GetInteriorRoomIndexByHash(interior, GetRoomKeyFromEntity(ped))
end

local function roomLabel(info, i)
    if i == nil or i < 0 or not info then return 'OUTSIDE' end
    return ('%d:%s'):format(i, info.rooms[i] and info.rooms[i].name or '?')
end

-- 部屋の変化を見張る
CreateThread(function()
    while true do
        Wait(100)
        local interior, room = current()
        local p = GetEntityCoords(PlayerPedId())
        if interior ~= 0 and (not home or home.id ~= interior) then
            home = describe(interior)
        end
        if interior ~= last.interior or room ~= last.room then
            record('ROOM', ('%s -> %s'):format(last.label or 'OUTSIDE', roomLabel(interior ~= 0 and home or nil, room)), p)
            local bounds = home and roomByBounds(home, p, 0.3)
            if bounds and (interior == 0 or room <= 0) then
                -- 部屋の中にいるのに屋外・limbo扱い。床のRoom IDか、床までの高さを疑う
                record('BAD', ('inside bounds of %s but game says %s'):format(roomLabel(home, bounds), interior == 0 and 'OUTSIDE' or 'limbo'), p)
            end
            last = { interior = interior, room = room, label = roomLabel(interior ~= 0 and home or nil, room) }
        end
    end
end)

local function text(x, y, s, r, g, b)
    SetTextFont(4)
    SetTextScale(0.0, 0.42)
    SetTextColour(r, g, b, 255)
    SetTextOutline()
    BeginTextCommandDisplayText('STRING')
    AddTextComponentSubstringPlayerName(s)
    EndTextCommandDisplayText(x, y)
end

local function drawPortals(interior)
    for i = 0, GetInteriorPortalCount(interior) - 1 do
        local c, mid = {}, { x = 0.0, y = 0.0, z = 0.0 }
        for k = 0, 3 do
            local x, y, z = GetInteriorPortalCornerPosition(interior, i, k)
            c[k + 1] = toWorld(interior, x, y, z)
            mid.x, mid.y, mid.z = mid.x + c[k + 1].x / 4, mid.y + c[k + 1].y / 4, mid.z + c[k + 1].z / 4
        end
        local to = GetInteriorPortalRoomTo(interior, i)
        local r, g, b = 60, 160, 255
        if to == 0 then r, g, b = 80, 255, 120 end   -- limboへ出るPortalは緑
        for k = 1, 4 do
            local a, e = c[k], c[k % 4 + 1]
            DrawLine(a.x, a.y, a.z, e.x, e.y, e.z, r, g, b, 255)
        end
        -- Sollumzの矢印と同じ向き: -(c3 - c1) x (c2 - c1)
        local u = { c[3].x - c[1].x, c[3].y - c[1].y, c[3].z - c[1].z }
        local v = { c[2].x - c[1].x, c[2].y - c[1].y, c[2].z - c[1].z }
        local n = { -(u[2] * v[3] - u[3] * v[2]), -(u[3] * v[1] - u[1] * v[3]), -(u[1] * v[2] - u[2] * v[1]) }
        local len = math.sqrt(n[1] ^ 2 + n[2] ^ 2 + n[3] ^ 2)
        if len > 0.0001 then
            local tip = { x = mid.x + n[1] / len, y = mid.y + n[2] / len, z = mid.z + n[3] / len }
            DrawLine(mid.x, mid.y, mid.z, tip.x, tip.y, tip.z, 255, 220, 0, 255)
            DrawMarker(28, tip.x, tip.y, tip.z, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.06, 0.06, 0.06, 255, 220, 0, 255, false, false, 2, false, nil, nil, false)
        end
        local ok, sx, sy = GetScreenCoordFromWorldCoord(mid.x, mid.y, mid.z)
        if ok then
            text(sx, sy, ('P%d  %d -> %d'):format(i, GetInteriorPortalRoomFrom(interior, i), to), r, g, b)
        end
    end
end

CreateThread(function()
    while true do
        if hud or portals then
            Wait(0)
            local interior, room = current()
            if hud then
                local bad = home and (interior == 0 or room <= 0) and roomByBounds(home, GetEntityCoords(PlayerPedId()), 0.3)
                local label = 'ROOM ' .. roomLabel(interior ~= 0 and home or nil, room)
                if bad then label = label .. '  (should be ' .. roomLabel(home, bad) .. ')' end
                text(0.02, 0.02, label, 255, bad and 70 or 255, bad and 70 or 255)
                text(0.02, 0.05, ('INTERIOR %d   FPS %d   POS %s'):format(interior, math.floor(1.0 / math.max(GetFrameTime(), 0.001) + 0.5),
                    fmt(GetEntityCoords(PlayerPedId()))), 200, 200, 200)
            end
            if portals and interior ~= 0 then drawPortals(interior) end
            for _, h in ipairs(holes) do
                DrawLine(h.x, h.y, h.z - 1.0, h.x, h.y, h.z + 1.0, 255, 0, 0, 255)
            end
        else
            Wait(250)
        end
    end
end)

-- 部屋のBoundsの中を格子で調べ、床の当たり判定がない場所を探す
local function scan()
    local interior = current()
    if interior == 0 then print('[mlo_qa] stand inside the MLO first') return end
    scanning, holes = true, {}
    local info = describe(interior)
    local count = 0
    for i, r in pairs(info.rooms) do
        if i ~= 0 then
            local miss, total, first = 0, 0, nil
            local nx = math.max(1, math.floor((r.max[1] - r.min[1]) / GRID))
            local ny = math.max(1, math.floor((r.max[2] - r.min[2]) / GRID))
            for gx = 0, nx - 1 do
                for gy = 0, ny - 1 do
                    local x = r.min[1] + (gx + 0.5) * (r.max[1] - r.min[1]) / nx
                    local y = r.min[2] + (gy + 0.5) * (r.max[2] - r.min[2]) / ny
                    local a = toWorld(interior, x, y, r.min[3] + 1.0)
                    local b = toWorld(interior, x, y, r.min[3] - 0.5)
                    -- 1 = マップの当たり判定だけ
                    local handle = StartExpensiveSynchronousShapeTestLosProbe(a.x, a.y, a.z, b.x, b.y, b.z, 1, PlayerPedId(), 4)
                    local _, hit = GetShapeTestResult(handle)
                    total = total + 1
                    if hit ~= 1 and hit ~= true then
                        miss = miss + 1
                        first = first or b
                        if #holes < 200 then holes[#holes + 1] = b end
                    end
                    count = count + 1
                    if count % PROBES_PER_FRAME == 0 then Wait(0) end
                end
            end
            record(miss > 0 and 'HOLE' or 'OK', ('scan %s: %d of %d points have no floor'):format(roomLabel(info, i), miss, total), first)
        end
    end
    scanning = false
end

RegisterCommand('mloqa', function(_, args)
    local sub = args[1]
    if not sub then
        hud = not hud
    elseif sub == 'portals' then
        portals = not portals
    elseif sub == 'scan' then
        if not scanning then CreateThread(scan) end
    elseif sub == 'mark' then
        record('MARK', table.concat(args, ' ', 2))
    elseif sub == 'report' then
        print(('[mlo_qa] ---- report: %d lines ----'):format(#log))
        for _, line in ipairs(log) do print(line) end
        print('[mlo_qa] ---- end ----')
    elseif sub == 'clear' then
        log, holes = {}, {}
        print('[mlo_qa] cleared')
    else
        print('[mlo_qa] usage: mloqa [portals|scan|mark <text>|report|clear]')
    end
end, false)

print('[mlo_qa] ready. Type /mloqa')
