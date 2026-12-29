MIDNIGHT 3.0.1   /   Firestorm 12.0.7   /   Windows x64
Testo Highlight 2.9

Быстрый старт

1. Распакуй ZIP в папку с правом записи. Скопируй TestoHighlight в Interface\AddOns игры. Включи аддон и проверь версию командой /thp. После замены файлов введи /reload и подключись заново.
2. Запусти Midnight.exe. Python не нужен. В Default нет правил. Укажи точный максимум HP (C → Выносливость), восстанови здоровье и нажми «Подключить».
3. Поставь способность на видимую стандартную панель. Назначь клавишу в игре. Для защиты проверь, что при выбранном враге заклинание применяется к тебе.
4. Нажми «+ Правило», укажи клавишу и порог. Через ▾ выбери условие и нажми «Применить». Для паладина попробуй одну строку F · 80 · Подсветка способности. Нужны HP не выше 80%, готовая кнопка и подсветка срабатывания. Это не гарантия бесплатного каста.
5. Нажми «Сохранить как…» и задай имя. Default остаётся пустым. Именованный профиль сохраняется при запуске. Старые настройки Default перенесены в Default backup. Профили находятся в profiles рядом с EXE.
6. Сначала выбери тест без нажатий и вернись в игру. Insert в игре переключает отправку, End останавливает. Перед чатом, сменой персонажа и выходом нажми End. Автоматизация может нарушать правила сервера.

Как выбирать условия

Только HP — проверь порог и готовность способности.
Подсветка способности (PROC) — нужна подсветка срабатывания. Подсказки DPS отдельные.
Баф активен — введи ID эффекта на игроке. /thp показывает доступные эффекты. После обновления списка ID введи /reload и подключись снова.
Баф отсутствует — для блока или поглощения укажи ID бафа. Неполный список блокирует правило. Скрытые данные могут помешать проверке.
Пошатывание — отложенный урон в процентах максимального HP. Например, 20 означает минимум 20%. Вариант с подсветкой требует ещё и PROC отвара.
Мана и сила Света необязательны. Число задаёт минимум. <3 требует 0–2 силы Света и подтверждение доступности. Скидка также может удовлетворять этому условию.
Внутри строки действуют все условия вместе. Отдельные строки с одной клавишей — альтернативы. ↑ и ↓ меняют приоритет. × удаляет строку.

Контроль и DPS

Прерывания и станы добавляются через +. Приоритет по номерам. Для непрерываемого каста возможен стан. Иммунитет не проверяется. До двух разных попыток на каст. DPS следует Assisted Highlight. Клавиши защиты и контроля зарезервированы. Вне боя и при потере фокуса ввод приостановлен.

Журнал

Зелёная точка показывает готовность кнопки. Наведи курсор для деталей. Двойной щелчок открывает запись полностью.
Пропуск — причина, по которой правило не прошло. Одинаковые причины подавляются. Отправлено — ввод Windows. Применение подтверждено — игра сообщила об использовании. Начался КД — косвенный признак. Успех применения не доказывает попадание прерывания. Тест не отправляет клавиш.
Кнопка «Папка журнала» открывает logs. Midnight.log хранит время с миллисекундами. До трёх архивных файлов по 1 МиБ. Для передачи программы используй чистый ZIP.

English

Extract the ZIP to a writable folder. Install TestoHighlight under Interface\AddOns, enable it, then /reload and check /thp. Launch Midnight.exe. No Python required. Enter exact max HP (C → Stamina) and connect at full health.
Default is a blank template. Assign a self-targeting spell on a visible standard bar. Add a rule, enter the key and HP threshold, then choose a condition via ▾. Example for Word of Glory: F · 80 · Spell activation. One rule is sufficient. Use Save as to keep changes. Named profiles are saved when starting.
All fields in one row must match. Repeated keys on separate rows are alternatives. Blank resource fields are ignored. Holy Power <3 also requires explicit usability. Neither activation nor a discount proves a free cast.
Buff active requires a visible player effect ID. Buff absent requires a complete scan. Stagger uses delayed damage as a percentage of max HP. Stagger and activation requires both. Hidden data can block rules. After a buff list update, /reload and reconnect.
DPS uses Assisted Highlight. Interrupts and stuns use the current hostile target. Test with Dry run. Insert toggles live input in game. End stops it. Stop before chatting or changing characters. Automation may violate server rules.
Double-click a log entry for details. Sent means keyboard input. Ability used requires a game event. Cooldown started is indirect evidence. Repeated skip reasons are suppressed. Open logs shows Midnight.log and up to three rotated files.
