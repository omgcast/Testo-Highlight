local packet = {72513941,62948173,35719247,0,0,0,0,0,0,91372651}
TestoHighlightPacket = packet
local bars = {"Action","MultiBarBottomLeft","MultiBarBottomRight","MultiBarRight",
              "MultiBarLeft","MultiBar5","MultiBar6","MultiBar7"}
local buttons = {}
for bar,prefix in ipairs(bars) do
    local command = bar == 1 and "ACTIONBUTTON" or ("MULTIACTIONBAR"..(bar-1).."BUTTON")
    for i=1,12 do
        buttons[#buttons+1] = {name=prefix.."Button"..i,command=command..i}
    end
end

local function encode(s)
    if type(s) ~= "string" then return end
    s=s:upper()
    if s:match("^[A-Z0-9%-=]$") then return s:byte() end
    local f = s:match("^F(%d+)$")
    if f and tonumber(f)>=1 and tonumber(f)<=12 then return 100+tonumber(f) end
end

local function binding(entry,button)
    local a,b = GetBindingKey(entry.command)
    local code = encode(a) or encode(b)
    if code then return code end
    local x,y = GetBindingKey("CLICK "..entry.name..":LeftButton")
    return encode(x) or encode(y) or 0
end

local function actionOf(button)
    return button.action or button:GetAttribute("action")
end

local function inspect(entry,spell,slots)
    local b = _G[entry.name]
    if not b then return end
    if not b:IsVisible() then
        if next(slots) and slots[actionOf(b)] then return -1 end
        return
    end
    local action = actionOf(b)
    if not action then return end
    local glow = b.AssistedCombatHighlightFrame
    if glow and glow:IsShown() then return 3,binding(entry,b) end
    if slots[action] then return 2,binding(entry,b) end
    local kind,id = GetActionInfo(action)
    if kind=="macro" and GetMacroSpell then id=GetMacroSpell(id)
    elseif kind~="spell" then return end
    if not id then return end
    if id==spell or (C_Spell and C_Spell.GetOverrideSpell and
            C_Spell.GetOverrideSpell(id)==spell) then
        return 1,binding(entry,b)
    end
end

local function recommend()
    if not C_AssistedCombat or not C_AssistedCombat.GetNextCastSpell then return 7 end
    local spell=C_AssistedCombat.GetNextCastSpell(true)
    if issecretvalue and issecretvalue(spell) then return 9 end
    if not spell or spell==0 then return 3 end
    local slots={}
    if C_ActionBar and C_ActionBar.FindSpellActionButtons then
        local ok,ids=pcall(C_ActionBar.FindSpellActionButtons,spell)
        if ok and type(ids)=="table" then
            for _,id in ipairs(ids) do slots[id]=true end
        end
    end
    local best,slot,key,unbound,failed,hidden=0
    for index,entry in ipairs(buttons) do
        local ok,priority,code=pcall(inspect,entry,spell,slots)
        if not ok then failed=true
        elseif priority==-1 then hidden=index
        elseif priority then
            if code==0 then unbound=index
            elseif priority>best then
                best,slot,key=priority,index,code
                if best==3 then break end
            end
        end
    end
    if key then return 6,slot,key,spell end
    if unbound then return 5,unbound,1001,spell end
    if hidden then return 4,hidden,1002,spell end
    if failed then return 9,0,1003,spell end
    return 4,0,1004,spell
end

local serial, sequence, active, locked = 0, 0, false, nil
local castAgeMS, castRemainingMS, currentName
local castSerials, castKeys = {}, {}
local function resetCast()
    active,locked,currentName=false,nil,nil
    castAgeMS,castRemainingMS=nil,nil
end
local function nextSerial()
    sequence=sequence%1000000+1
    return sequence
end
local function secret(v)
    return issecretvalue and issecretvalue(v)
end
local function identifyCast(name,startMS,channel)
    if not secret(startMS) and type(startMS)=="number" then
        -- A public start timestamp and name identify a cast through a brief
        -- observation gap. When the client hides target identity, two casts
        -- with identical names/timestamps share a serial conservatively.
        local key=(channel and "channel:" or "cast:")..tostring(startMS)..":"..name
        serial=castSerials[key]
        if not serial then
            serial=nextSerial()
            castSerials[key]=serial
            castKeys[#castKeys+1]=key
            if #castKeys>256 then castSerials[table.remove(castKeys,1)]=nil end
        end
    elseif not active or currentName~=name then
        -- Diagnostic identity only. Without public timestamps the Python
        -- controller never dispatches, even in immediate mode.
        serial=nextSerial()
    end
    currentName=name
end
local function probe()
    castAgeMS,castRemainingMS=nil,nil
    local name,_,_,startMS,endMS,_,_,flag=UnitCastingInfo("target")
    local channel=false
    if not secret(name) and not name then
        local channelName,_,_,channelStart,channelEnd,_,channelFlag=UnitChannelInfo("target")
        name,flag,startMS,endMS=channelName,channelFlag,channelStart,channelEnd
        channel=true
    end
    -- Event notification or hidden name alone is not proof of a currently
    -- visible target cast. Do not retain the last active state.
    if secret(name) or type(name)~="string" or name=="" then return false end
    if not secret(startMS) and not secret(endMS)
            and type(startMS)=="number" and type(endMS)=="number" and GetTime then
        local now=GetTime()*1000
        local age,remaining=now-startMS,endMS-now
        if age<0 or age>120000 or remaining<=0 or remaining>120000
                or endMS-startMS>120000 then return false end
        castAgeMS=math.floor(age)
        castRemainingMS=math.floor(remaining)
    end
    identifyCast(name,startMS,channel)
    active=true
    -- Unknown interruptibility is represented as unknown, not as a
    -- previous cast's cached public flag.
    locked=nil
    if not secret(flag) and type(flag)=="boolean" then locked=flag end
    return true
end
if CreateFrame then
    local listener=CreateFrame("Frame")
    listener:RegisterEvent("PLAYER_TARGET_CHANGED")
    listener:RegisterEvent("PLAYER_ENTERING_WORLD")
    for _,suffix in ipairs({"START","CHANNEL_START","EMPOWER_START","STOP",
        "CHANNEL_STOP","EMPOWER_STOP","FAILED","INTERRUPTED","INTERRUPTIBLE","NOT_INTERRUPTIBLE"}) do
        listener:RegisterUnitEvent("UNIT_SPELLCAST_"..suffix,"target")
    end
    listener:SetScript("OnEvent",function()
        -- A fresh query on the next update is authoritative. Events alone
        -- never create a cast or keep one active after the API goes quiet.
        resetCast()
    end)
end
local function targetCast()
    local ok,seen=pcall(probe)
    if not ok or not seen then
        resetCast()
        return 0
    end
    return serial*4+(locked==nil and 3 or (locked and 2 or 1))
end

local function eligibility()
    if GetCurrentKeyBoardFocus() then return 8,1010 end
    if GameMenuFrame:IsShown() then return 8,1011 end
    if UnitIsDeadOrGhost("player") then return 8,1012 end
    if IsMounted() then return 8,1013 end
    if UnitOnTaxi("player") then return 8,1014 end
    if not UnitAffectingCombat("player") then return 1 end
    if not UnitCanAttack("player","target") or UnitIsDeadOrGhost("target") then return 2 end
    if UnitCastingInfo("player") or UnitChannelInfo("player") then return 10 end
end

local recent,sequence={},0
local function outcome(frame,event,unit,guid,spell)
    if unit~="player" or secret(spell) or type(spell)~="number" then return end
    sequence=sequence%1000000+1
    local ok=event=="UNIT_SPELLCAST_SUCCEEDED"
    recent[spell]=sequence*2+(ok and 1 or 0)

end
if CreateFrame then
    local feedback=CreateFrame("Frame")
    feedback:RegisterUnitEvent("UNIT_SPELLCAST_SUCCEEDED","player")
    feedback:RegisterUnitEvent("UNIT_SPELLCAST_FAILED","player")

    feedback:SetScript("OnEvent",outcome)
end

local function keyCode(binding)
    if not binding then return 0 end
    local mods=0
    while true do
        local prefix,rest=binding:match("^(%a+)%-(.+)$")
        if not prefix then break end
        if prefix=="SHIFT" then mods=mods+1
        elseif prefix=="CTRL" then mods=mods+2
        elseif prefix=="ALT" then mods=mods+4
        else return 0 end
        binding=rest
    end
    local code=encode(binding)
    return code and code+mods*128 or 0
end

local function public(v)
    if not secret(v) then return v end
end
local function query(fn,...)
    if not fn then return end
    local ok,value=pcall(fn,...)
    if ok then return public(value) end
end
local function cooldown(cd)
    if not cd then return end
    if public(cd.isEnabled)==false then return 2 end
    if public(cd.isOnGCD)==true then return 3 end
    local active=public(cd.isActive)
    if active==true then return 2 end
    if active==false then return 1 end
    local d,start=public(cd.duration),public(cd.startTime)
    if d==0 then return 1 end
    if d and d>0 and start then
        local rate=public(cd.modRate) or 1
        if rate>0 and GetTime and start+d/rate<=GetTime() then return 1 end
        return d<=1.6 and 3 or 2
    end
end
local function available(action,id)
    local spell,bar=C_Spell or {},C_ActionBar or {}
    local inRange=query(IsActionInRange or bar.IsActionInRange,action,"target")
    local range=(inRange==false or inRange==0) and 4 or 0
    local usable=query(spell.IsSpellUsable,id)
    local actionUsable=query(IsUsableAction or bar.IsUsableAction,action)
    if usable==false or actionUsable==false then return range end
    local ch=query(spell.GetSpellCharges,id)
    if ch and public(ch.currentCharges)==0 then return range+2 end
    local cd=query(spell.GetSpellCooldown,id)
    local state=cooldown(cd)
    if not state then state=cooldown(query(bar.GetActionCooldown,action)) end
    if not state and GetActionCooldown then
        local start,d,enabled,rate=GetActionCooldown(action)
        state=cooldown({startTime=start,duration=d,isEnabled=public(enabled)~=0,modRate=rate})
    end
    return range+(state or 0),usable==true or actionUsable==true
end

local function feedbackRow(e)
    local b=_G[e.name]
    if not b or not b:IsVisible() then return 0 end
    local action=actionOf(b)
    if not action then return 0 end
    local kind,id=GetActionInfo(action)
    if kind=="macro" and GetMacroSpell then id=GetMacroSpell(id)
    elseif kind~="spell" then return 0 end
    if secret(id) or not id then return 0 end
    local first,second=GetBindingKey(e.command)
    if not first and not second then first,second=GetBindingKey("CLICK "..e.name..":LeftButton") end
    local a,bkey=keyCode(first),keyCode(second)
    if a+bkey==0 then return 0 end
    local base=id
    if C_Spell and C_Spell.GetOverrideSpell then
        local ok,other=pcall(C_Spell.GetOverrideSpell,id)
        if ok and not secret(other) and other and other>0 then id=other end
    end
    local event=math.max(recent[base] or 0,recent[id] or 0)
    local ok,flags,usable=pcall(available,action,id)
    local extra=0
    if ok and usable then
        extra=1
        local overlay=C_SpellActivationOverlay and C_SpellActivationOverlay.IsSpellOverlayed
        if query(overlay,id)==true or (base~=id and query(overlay,base)==true) then
            extra=3
        end
    end
    return a+bkey*1024+((ok and flags or 0)+event*8)*1048576+extra*17592186044416
end

packet[11]=290031
for i=1,#buttons do packet[11+i]=0 end
for i=108,199 do packet[i]=0 end
-- Append-only, optional data; the original packet remains compatible.
for i=200,270 do packet[i]=0 end
local stopSequence=0
local function resources()
    local mana,max=query(UnitPower,"player",0),query(UnitPowerMax,"player",0)
    local holy=query(UnitPower,"player",9)
    if mana and max and max>0 then packet[108]=1+math.floor(100*mana/max) end
    if holy then packet[109]=1+holy end
end

local watched={}
-- A preserved user Buffs.lua may contain a legacy scalar instead of a list.
local configuredBuffIDs = type(TestoHighlightBuffIDs)=="table" and TestoHighlightBuffIDs or {}
for _,id in ipairs(configuredBuffIDs) do
    if type(id)=="number" and id>0 and id<=2147483647 and id==math.floor(id) then
        watched[id]=true
    end
end
local function directAura(api,id)
    local aura=query(api.GetPlayerAuraBySpellID,id) or query(api.GetUnitAuraBySpellID,"player",id)
    if type(aura)~="table" then return end
    local actual=public(aura.spellId)
    if actual and actual~=id then return end
    if public(aura.isHelpful)==false or public(aura.isHarmful)==true then return end
    return id,aura
end

local function packSlots(...)
    return {count=select("#",...),...}
end
local nameCache={}
local function lowerRussian(pair)
    local a,b=pair:byte(1,2)
    if a==208 then
        if b==129 then return string.char(209,145) end
        if b>=144 and b<=159 then return string.char(208,b+32) end
        if b>=160 and b<=175 then return string.char(209,b-32) end
    end
    return pair
end
local function nameToken(name)
    if type(name)~="string" or name=="" then return end
    if nameCache[name] then return nameCache[name] end
    local text=name:gsub("\194\160"," "):gsub("%s+"," "):gsub("^ ",""):gsub(" $","")
    text=text:gsub("[A-Z]",function(c) return string.char(c:byte()+32) end):gsub("[\208\209][\128-\191]",lowerRussian)
    local token=1
    for i=1,#text do token=(token*251+text:byte(i))%17592186044399 end
    token=17592186044416+token
    nameCache[name]=token
    return token
end
local visibleNames={}
local function helpful()
    local api=C_UnitAuras
    if not api then return end
    local seen,n={},109
    local names,byID={},{}
    local function remember(aura,id)
        local name=public(aura.name)
        if not name and id then
            name=byID[id] or query(C_Spell and C_Spell.GetSpellName,id)
        end
        if name and id then byID[id]=name end
        local token=nameToken(name)
        if token then names[token]=name end
        return token
    end
    local function finish(idsComplete,namesComplete)
        visibleNames=names
        for token in pairs(names) do
            if n>=173 then return idsComplete,false end
            n=n+1
            packet[n]=token
        end
        return idsComplete,namesComplete
    end
    local function add(id)
        if type(id)=="number" and id>0 and id<=2147483647 and not seen[id] and n<173 then
            seen[id]=true
            n=n+1
            packet[n]=id
        end
    end
    for id in pairs(watched) do
        local ok,value,aura=pcall(directAura,api,id)
        if ok and value then add(value) remember(aura,value) end
    end
    if api.GetAuraSlots and api.GetAuraDataBySlot then
        local slots=packSlots(pcall(api.GetAuraSlots,"player","HELPFUL",128))
        if slots[1] then
            for i=3,slots.count do
                local aura=query(api.GetAuraDataBySlot,"player",slots[i])
                if aura then
                    local id=public(aura.spellId)
                    add(id)
                    remember(aura,id)
                end
            end
        end
    end
    if not api.GetAuraDataByIndex then return finish(false,false) end
    local complete,namesComplete=true,true
    for i=1,128 do
        if n==173 then return false end
        local ok,aura=pcall(api.GetAuraDataByIndex,"player",i,"HELPFUL")
        if ok and not secret(aura) then
            if not aura then return finish(complete,namesComplete) end
            local id=public(aura.spellId)
            if not remember(aura,id) then namesComplete=false end
            if not id or id<=0 then complete=false else add(id) end
        else
            complete,namesComplete=false,false
        end
    end
    return finish(false,false)
end
local function harmful()
    local api=C_UnitAuras
    if not api or not api.GetAuraDataByIndex then return false,false,{} end
    local idsComplete,namesComplete=true,true
    local tokens,seen={},{}
    local function add(token)
        if seen[token] then return true end
        if #tokens>=64 then return false end
        seen[token]=true
        tokens[#tokens+1]=token
        return true
    end
    for i=1,128 do
        local ok,aura=pcall(api.GetAuraDataByIndex,"player",i,"HARMFUL")
        if not ok or secret(aura) then
            idsComplete,namesComplete=false,false
        elseif not aura then
            return idsComplete,namesComplete,tokens
        elseif type(aura)~="table" or public(aura.isHarmful)==false or public(aura.isHelpful)==true then
            idsComplete,namesComplete=false,false
        else
            local id=public(aura.spellId)
            if type(id)~="number" or id<=0 or id>2147483647 or id~=math.floor(id) then
                id=nil
                idsComplete=false
            elseif not add(8796093022208+id) then
                idsComplete=false
            end
            local name=public(aura.name)
            if not name and id then name=query(C_Spell and C_Spell.GetSpellName,id) end
            local token=nameToken(name)
            if not token or not add(17592186044416+token) then namesComplete=false end
        end
    end
    -- A non-terminating or truncated enumeration cannot prove absence.
    return false,false,tokens
end

local function networkLatency()
    if not GetNetStats then return 0 end
    local ok,_,_,_,world=pcall(GetNetStats)
    if not ok or secret(world) or type(world)~="number" or world<0 or world>60000 then return 0 end
    return 1+math.floor(world)
end

local function publishExtension(tick,cast)
    packet[270]=0
    packet[200]=96420117
    packet[201]=(cast~=0 and castAgeMS~=nil) and (castAgeMS+1) or 0
    packet[202]=(cast~=0 and castRemainingMS~=nil) and (castRemainingMS+1) or 0
    packet[203]=networkLatency()
    packet[204]=stopSequence
    packet[205]=0
    for i=206,269 do packet[i]=0 end
    local ok,idsComplete,namesComplete,tokens=pcall(harmful)
    if ok then
        packet[205]=(idsComplete and 1 or 0)+(namesComplete and 2 or 0)
        for i,token in ipairs(tokens) do packet[205+i]=token end
    end
    packet[270]=tick
end

local function publishFeedback(tick)
    for i,entry in ipairs(buttons) do
        local ok,value=pcall(feedbackRow,entry)
        packet[11+i]=ok and value or 0
    end
    for i=108,173 do packet[i]=0 end
    pcall(resources)
    visibleNames={}
    local ok,complete,namesComplete=pcall(helpful)
    local stagger=query(UnitStagger,"player")
    if type(stagger)~="number" or stagger<0 or stagger>1000000000 then stagger=-1 end
    packet[11]=(ok and namesComplete and 300032 or 300031)+1000000*(2*(math.floor(stagger)+1)+(ok and complete and 1 or 0))
    packet[174]=tick
end

local lastIssue
local issues={"No supported binding","Hidden bar","Button read failed","No match on visible bars"}
local function diagnostic(tick,code,slot,spell)
    local name=query(C_Spell and C_Spell.GetSpellName,spell)
    if type(name)~="string" then name="" end
    for i=1,96,4 do
        local a,b,c,d=name:byte(i,i+3)
        packet[175+math.floor(i/4)]=(a or 0)+256*(b or 0)+65536*(c or 0)+16777216*(d or 0)
    end
    packet[199]=tick
    lastIssue=string.format("tick %d | %s ID %d | %s",tick,name,spell,issues[code-1000])
    if slot>0 then lastIssue=lastIssue..string.format(" | bar %d slot %d",math.floor((slot-1)/12)+1,(slot-1)%12+1) end
end

local function update()
    local ok,state,key=pcall(eligibility)
    local slot,spell
    local cast=0
    if not ok then state,key=8,1015 end
    if not state then
        cast=targetCast()
        ok,state,slot,key,spell=pcall(recommend)
        if not ok then state,slot,key,spell=9,0,0,0 end
        state=state+16*cast
    elseif state~=10 then
        resetCast()
    end
    local n=packet[4]+1
    packet[4]=n
    if key and key>=1001 and key<=1004 then pcall(diagnostic,n,key,slot,spell) end
    publishFeedback(n)
    publishExtension(n,cast)
    packet[5],packet[6],packet[7],packet[8]=state,slot or 0,key or 0,spell or 0
    packet[9]=n
end
C_Timer.NewTicker(0.05,update)
SLASH_TESTOHIGHLIGHT1="/thp"
SLASH_TESTOHIGHLIGHTSTOP1="/thstop"
local function requestStop()
    stopSequence=stopSequence%2147483647+1
    print("Testo Highlight: stop requested")
end
SlashCmdList.TESTOHIGHLIGHTSTOP=requestStop
SlashCmdList.TESTOHIGHLIGHT=function(msg)
    if type(msg)=="string" and msg:match("^%s*(.-)%s*$"):lower()=="stop" then
        requestStop()
        return
    end
    local id=tonumber(msg or "")
    if id and id>=1 and id<=2147483647 and id==math.floor(id) then
        watched[id]=true
        print("Watching buff",id,"until reload")
    end
    local metadata=(C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
    local version=query(metadata,"TestoHighlight","Version")
    print("Testo Highlight "..(type(version)=="string" and version or "?").." | tick",packet[4],"slot",packet[6],"spell",packet[8])
    if lastIssue then print("Last DPS issue:",lastIssue) end
    local buffs={}
    for i=110,173 do
        if packet[i]>0 and packet[i]<=2147483647 then
            local id=packet[i]
            local name=query(C_Spell and C_Spell.GetSpellName,id)
            buffs[#buffs+1]=(name or "?").." ("..id..")"
        end
    end
    local function displayedResource(value)
        return value > 0 and (value-1) or "unavailable"
    end
    print("Mana %",displayedResource(packet[108]),"Holy Power",displayedResource(packet[109]))
    print("Buffs",table.concat(buffs,", "))
    local labels={}
    for _,name in pairs(visibleNames) do labels[#labels+1]=name end
    table.sort(labels)
    print("Buff names",table.concat(labels,", "))
    local ids={}
    for id in pairs(watched) do ids[#ids+1]=id end
    table.sort(ids)
    print("Watching",table.concat(ids,", "))
    print("Target cast",serial,"active",tostring(active),"locked",tostring(locked))
    for i=1,#bars do
        local line={}
        for j=1,12 do
            local e=buttons[(i-1)*12+j]
            local b=_G[e.name]
            if b and b:IsVisible() then
                local code=binding(e,b)
                local label=code==0 and "." or (code>100 and "F"..(code-100) or string.char(code))
                line[#line+1]=label
            end
        end
        if #line>0 then print("Bar "..i.."   "..table.concat(line,"  ")) end
    end
end
