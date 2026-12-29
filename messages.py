"""Runtime messages from the game adapter, controls and action history."""
import re

EN = {
    "Начался КД":"Cooldown started","приоритет контроля":"control takes priority",
    "модификатор или клавиша уже нажаты":"modifier or key held","фокус потерян или End":"focus lost or End",
    "HP изменилось или недоступно":"HP changed or unavailable","каст изменился":"cast changed",
    "приоритет изменился":"priority changed",
    "Default · Сохранить как…":"Default · use Save as to keep changes",
    "Не удалось открыть журнал":"Could not open log",
    "Пропуск":"Skipped","нет привязки":"unbound","недоступно или скрыто":"unavailable or hidden",
    "жду подтверждения":"waiting for confirmation","защита от повтора":"retry delay",
    "мана скрыта":"mana hidden","сила Света скрыта":"Holy Power hidden",
    "доступность не подтверждена":"usability unknown","пошатывание скрыто":"stagger hidden",
    "неполные данные":"incomplete data","занятая клавиша":"reserved key","очередь DPS":"alternating with DPS",
    "Список бафов обновлён · /reload и подключись заново":"Buff list updated · /reload and reconnect",
    "Не удалось обновить Buffs.lua · проверь папку аддона":"Could not update Buffs.lua · check addon folder",
    "Имя профиля уже занято":"Profile name already exists",
    "Обнови Testo Highlight и введи /reload":"Update Testo Highlight and type /reload",
    "оценка":"estimate",
    "Баф активен":"Buff active",
    "Баф не виден аддону":"Buff missing or hidden",
    "Ожидание готовности или условий":"Waiting for readiness or conditions",
    "Защита":"Defense",
    "Проверь клавиши контроля":"Check control bindings for conflicts",
    "Проверь клавишу, HP, ману, силу Света и ID бафа":"Check binding, HP, mana, Holy Power and buff ID",
    "Применение подтверждено":"Ability used",
    "Клиент отклонил":"Cast failed",
    "Нет подтверждения":"No confirmation",
    "вне радиуса":"out of range",
    "Нет данных контроля · проверь /thp":"Control data missing · check /thp",
    "Нужен Testo Highlight 3.0 · /reload и подключись заново":"Testo Highlight 3.0 required · /reload and reconnect",
    "Сначала загрузи или сохрани выбранный профиль":"Load or save the selected profile first",
    "Проверь папку profiles":"Check the profiles folder",
    "Недопустимое имя профиля":"Invalid profile name (1–40 letters, digits, spaces, dots, brackets, _ or -)",
    "Можно прервать":"Interruptible",
    "Только стан":"Uninterruptible",
    "Тип каста скрыт":"Cast type unknown",
    "приоритет лечения или занятая клавиша":"healing priority or reserved key",
    "Прерывание":"Interrupt","Стан":"Stun",
    "Имя профиля от 1 до 40 символов":"Enter a profile name (1–40 characters)",
    "Открой Firestorm и войди персонажем в мир":"Launch Firestorm and enter the world",
    "Проверь максимальное HP":"Check maximum HP",
    "Слишком много совпадений HP":"Too many HP matches",
    "Подключение отменено":"Connection cancelled",
    "HP меняется. Повтори подключение через секунду.":"HP is changing. Try again in a second.",
    "HP недоступно. Повтори поиск":"HP unavailable. Reconnect.",
    "Данные HP расходятся. Повтори поиск":"Inconsistent HP readings. Reconnect.",
    "Проверь правило. Insert и End зарезервированы":"Check the rule. Insert and End are reserved",
    "Остановлено":"Stopped",
    "Сначала нажми «Подключить»":"Click Connect first",
    "Нет аддона · проверь /thp и подключись заново":"Addon missing · check /thp and reconnect",
    "Без отправки клавиш":"Test · no keys sent",
    "Ввод включён":"Input enabled",
    "DPS · ожидание подключения":"DPS · waiting for connection",
    "Поиск HP и аддона… Не меняй экипировку.":"Looking for HP and addon… Keep your gear equipped.",
    "Testo Highlight подключён":"Testo Highlight connected",
    "HP найдено. Сверь с игрой":"HP found. Compare it with the game",
    "Стоп по End":"Stopped with End",
    "Пауза · проверяю показания HP":"Paused · checking HP readings",
    "Наблюдение за HP. Нажатия выключены":"Monitoring HP. Key presses are off",
    "Конфликт клавиши DPS и лечения":"DPS and healing share a key",
    "Ввод пропущен · проверь фокус, модификаторы и HP":"Skipped · check focus, modifiers and HP",
    "Настройки не сохранены. Проверь права на папку.":"Settings not saved. Check folder permissions.",
    "Восстанови полное здоровье и нажми «Подключить».":"Restore full health and click Connect.",
    "Профиль не найден":"Profile not found",
    "Профиль повреждён":"Invalid profile",
    "Ожидание аддона":"Waiting for addon",
    "Обновлён максимум HP":"New maximum HP",
    "Профиль сохранён":"Profile saved",
    "Профиль загружен":"Profile loaded",
    "нет связи, проверь /thp":"offline, check /thp",
    "ТЕСТ без нажатий":"DRY RUN",
    "ВВОД включён":"LIVE",
    "пауза до возврата в Firestorm":"paused until Firestorm has focus",
    "пауза":"paused","нет здоровья":"no HP","общий КД":"global cooldown",
    "жду КД лечения":"waiting for heal cooldown",
    "Панель":"Bar","слот":"slot","DPS выключен":"DPS off",
    "Тест":"Test","Отправлено":"Sent","Хил":"Heal","КД":"CD",
    "Загрузка":"Loading","Вне боя":"Out of combat","Нет враждебной цели":"No hostile target",
    "Нет подсказки":"No recommendation","Нет способности на видимых панелях":"Not on visible bars",
    "Привязка не поддерживается":"Unsupported binding","Готово":"Ready","Нет API":"Missing API",
    "Ввод заблокирован":"Input blocked","Данные недоступны":"Unavailable",
    "Нужна клавиша без модификаторов":"Bind a key without modifiers",
    "Панель скрыта":"Hidden bar","Ошибка чтения кнопки":"Button read failed",
    "Проверь стандартные панели и макросы":"Check standard bars and macros",
    "Активно поле ввода или чат":"Chat or text field focused","Открыто меню":"Menu open",
    "Персонаж мёртв":"Player dead","Персонаж на транспорте":"Mounted",
    "Полёт на такси":"On taxi","Ошибка проверки состояния игрока":"Player state check failed",
    "Идёт каст":"Casting","Жду аддон":"Waiting for addon","Нет связи с аддоном":"Addon offline",
    "запусти от администратора":"check application permissions"
}
WORDS = re.compile("|".join(map(re.escape,sorted(EN,key=len,reverse=True))))


def translate(text,lang):
    if lang != "en":
        return text
    if text in EN:
        return EN[text]
    if text.startswith("Групп HP найдено"):
        return "HP matches: "+text.split()[3].rstrip(".")+". Check maximum HP and retry at full health."
    for prefix in ("Профиль сохранён · ", "Профиль загружен · "):
        if prefix in text:
            before,name=text.split(prefix,1)
            return before+EN[prefix[:-3]]+" · "+name
    return re.sub(r"(?<=\d) с$", " s", WORDS.sub(lambda m:EN[m[0]], text))
