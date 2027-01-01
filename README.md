# Testo Highlight

[Download ZIP / Скачать ZIP](https://github.com/omgcast/Testo-Highlight/releases/download/v3.0.6/Testo-Highlight-3.0.6-Win64.zip) · [EN](#en) · [RU](#ru) · [Releases](https://github.com/omgcast/Testo-Highlight/releases)

Windows x64 · Firestorm 12.0.7 · `WoW.exe` / `WoW 12.0.7 - Firestorm.exe`

## EN

Monitors HP and sends keys for defenses, interrupts and assisted combat. Automation can lead to an account ban.

1. Extract the entire ZIP and run `Testo Highlight.exe`. Under **Profile → WoW client**, click **Choose WoW.exe** and select the game executable. The app installs the bundled addon automatically.
2. Restart WoW, enable Testo Highlight and type `/thp` in game. Check that it reports 3.0.6.
3. Enable Assisted Highlight and **DPS**. Put abilities on a visible standard action bar. Bind the buttons directly to letters, digits, F1–F12, `-` or `=` without modifiers.
4. At full health, enter your exact maximum HP and click **Connect**. Use **Dry run** first. Focus WoW, close chat, target a training dummy and start combat manually. Check the log before enabling input. Save defense and control rules in a named profile.

### No DPS or Hidden bar

A visible icon can have a key assigned to a different button. In chat, check keys 2–4 with the command below. No extra addon is required.

```lua
/run for i=2,4 do print(i,GetBindingAction(tostring(i),true)) end
```

- For slots 2–4 on the main bar, expect `ACTIONBUTTON2`, `ACTIONBUTTON3`, `ACTIONBUTTON4`.
- `CLICK BT4Button2:Keybind` points to Bartender4. Save your bindings, disable Bartender4 for a test, reload the UI and rebind the affected keys to the standard buttons in WoW. Run the check again.
- If the bindings match, check the active bar page and compare the spell ID in `/thp` with the spell on that button. A hidden copy does not mean you need to enable bar 8. Test with the spell directly from the spellbook.

**No window?** Run `Diagnostics.cmd` from the extracted folder. It reports an exit code and, if available, the path to an offline JSON report. For in-game issues use `/thp` and the app log.

## RU

Следит за HP и нажимает клавиши защиты, прерываний и подсвеченных способностей. За автоматизацию могут заблокировать аккаунт.

1. Распакуйте весь ZIP и запустите `Testo Highlight.exe`. Под профилем в строке **Клиент WoW** нажмите **Выбрать WoW.exe** и укажите игровой EXE. Программа сама установит аддон.
2. Перезапустите WoW, включите Testo Highlight и введите в игре `/thp`. Проверьте версию 3.0.6.
3. Включите подсветку рекомендуемых способностей в игре и **DPS** в программе. Поместите способности на видимую стандартную панель. Назначьте кнопкам буквы, цифры, F1–F12, `-` или `=` без модификаторов.
4. При полном здоровье введите точный максимум HP и нажмите **Подключить**. Запустите **Тест без нажатий**. Вернитесь в игру, закройте чат, выберите манекен и начните бой вручную. Проверьте журнал перед включением ввода. Правила защиты и контроля сохраните в отдельном профиле.

### Нет атак или «Панель скрыта»

Даже если значок виден, клавиша может быть назначена другой кнопке. Для проверки клавиш 2–4 вставьте команду в чат. Дополнительный аддон не нужен.

```lua
/run for i=2,4 do print(i,GetBindingAction(tostring(i),true)) end
```

- Для кнопок 2–4 основной панели ожидаются `ACTIONBUTTON2`, `ACTIONBUTTON3`, `ACTIONBUTTON4`.
- `CLICK BT4Button2:Keybind` указывает на Bartender4. Сохраните привязки, временно отключите Bartender4, выполните `/reload` и заново назначьте проблемные клавиши стандартным кнопкам в настройках WoW. Повторите проверку.
- Если привязки совпадают, проверьте текущую страницу панели и ID способности из `/thp`. Аддон мог найти скрытую копию. Включать панель 8 наугад не нужно. Для проверки перетащите саму способность из книги заклинаний на нужную кнопку.

**Окно не открывается?** Запустите `Diagnostics.cmd` из распакованной папки. Он покажет код выхода и путь к файлу JSON, если отчёт создан. Для проверки связи с игрой используйте `/thp` и журнал программы.

### Files / Файлы

New profiles and logs / Новые профили и журналы — `%LOCALAPPDATA%\Testo Highlight`. Existing writable local profiles stay beside the EXE. Старые локальные профили остаются рядом с EXE, если папка доступна для записи.

Build / Сборка — Windows x64, Python 3.14

```bat
py -3.14 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
build.cmd
```
