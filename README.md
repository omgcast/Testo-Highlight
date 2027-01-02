# Testo Highlight

[Download / Скачать ZIP](https://github.com/omgcast/Testo-Highlight/releases/latest) · [English](#en) · [Русский](#ru)

Windows x64 · Firestorm 12.0.7

## EN

### Installation

1. Extract the entire release ZIP. Run `Testo Highlight.exe` (v3.0.8 should be visible in the title).
2. In **Profile → WoW client**, click **Choose WoW.exe** and select the game's executable. This installs the bundled addon.
3. Restart the game, enable Testo Highlight, and type `/thp` in chat. Check addon version 3.0.8.
4. Enable Assisted Highlight if using DPS. Put abilities on visible standard action bars and bind the keys.
5. At full health, enter exact maximum HP and click **Connect**. Try **Dry run** first and check Activity. Start only after the configuration is correct.

### Target Control

The controls are on the main screen, above Defense.

- **Cast window**: off = no extra delay; on = use **From** and **Until**, measured in seconds from cast start (default 0.5–0.9).
- **Margin**: minimum spare time before the cast ends.
- **Type**: All or Interruptible. A kick requires a confirmed interruptible cast. Stuns and AOE require a confirmed active cast, and follow the chosen priority.
- Enter kick and targeted stun keys in their lists. Enter AOE stun keys separated by commas, in order.
- **One action per cast** is always enabled. No second control key is sent for the same cast, even if the first fails. Without fresh, readable cast timing, controls are skipped.
- **Validate** checks the settings without sending input. **Save** stores them in the selected profile; **Save as** makes a copy.

### Defense

Each row combines its HP threshold with the other selected conditions. For abilities blocked by Forbearance, select **Debuff absent**, enter ID 25771, and set the required HP threshold. Unknown debuff absence does not pass the rule.

### Keys and updates

Insert toggles control; End stops it. In-game commands `/thstop` and `/thp stop` only stop.

The packaged app checks GitHub on startup. A newer stable release is offered only when its package can be verified. Confirm the download and restart; the previous EXE is kept as a backup. Use **Choose WoW.exe** to install the updated bundled addon, then reload the game UI. After /reload, stop and Connect again.

If DPS or a control key is not recognized, check the standard bar, its active page and the binding in `/thp`. Run `Diagnostics.cmd` for offline diagnostics. Profiles and logs normally live in `%LOCALAPPDATA%\Testo Highlight`; existing writable portable profiles remain next to the EXE.

## RU

### Установка

1. Распакуйте ZIP целиком. Запустите `Testo Highlight.exe` (в заголовке должна быть версия 3.0.8).
2. В разделе **Профиль → Клиент WoW** нажмите **Выбрать WoW.exe** и укажите EXE игры. Встроенный аддон будет установлен.
3. Перезапустите игру, включите Testo Highlight и введите `/thp` в чате. Проверьте версию аддона 3.0.8.
4. Для DPS включите Assisted Highlight. Разместите способности на видимых стандартных панелях и назначьте клавиши.
5. На полном здоровье введите точное максимальное HP и нажмите **Подключить**. Сначала воспользуйтесь **Тестом без нажатий** и посмотрите журнал. Запускайте управление после проверки настроек.

### Контроль цели

Все настройки на основном экране, над разделом защиты.

- **Окно каста**: выключено — без дополнительной задержки; включено — используйте поля **От** и **До** в секундах от начала каста (по умолчанию 0,5–0,9).
- **Запас**: минимальное оставшееся время до конца каста.
- **Тип**: Все или Только сбиваемые. Кик требует подтверждённого сбиваемого каста. Станы и АОЕ работают только по подтверждённому активному касту, в выбранном порядке приоритета.
- Клавиши кика и таргетных станов указываются в своих списках. Клавиши АОЕ станов — через запятую, по порядку.
- **Одно действие на каст** всегда включено. Повторной попытки на тот же каст нет, даже если первое действие не сработало. Без свежих доступных данных о длительности каста контроль пропускается.
- **Проверить** проверяет настройки без нажатий. **Сохранить** записывает их в выбранный профиль, **Сохранить как** создаёт копию.

### Защита

В одной строке одновременно проверяются порог HP и выбранные условия. Для способностей, заблокированных Воздержанностью, выберите **Дебафф отсутствует**, ID 25771, и нужный порог HP. Если отсутствие дебаффа неизвестно, правило пропускается.

### Клавиши и обновление

Insert переключает управление, End останавливает. Команды в игре `/thstop` и `/thp stop` только останавливают.

Приложение при запуске проверяет GitHub. Новая стабильная версия предлагается, если пакет можно проверить. Подтвердите скачивание и перезапуск; предыдущий EXE остаётся в резервной копии. Чтобы обновить встроенный аддон в игре, нажмите **Выбрать WoW.exe**, затем перезагрузите интерфейс игры. После /reload остановите управление и нажмите Подключить заново.

Если DPS или клавиша контроля не определяется, проверьте стандартную панель, её активную страницу и бинды в `/thp`. Для диагностики без игры запустите `Diagnostics.cmd`. Профили и журналы обычно хранятся в `%LOCALAPPDATA%\Testo Highlight`; существующие переносимые профили с доступом на запись остаются рядом с EXE.
