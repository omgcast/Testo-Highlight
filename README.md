# Testo Highlight

[Download for Windows x64 / Скачать для Windows x64](https://github.com/omgcast/Testo-Highlight/releases/download/v3.0.5/Testo-Highlight-3.0.5-Win64.zip) · [All releases](https://github.com/omgcast/Testo-Highlight/releases) · [RU](#ru)

HP monitoring and hotkey automation for Firestorm 12.0.7. Supported game executables: `WoW.exe` / `WoW 12.0.7 - Firestorm.exe`. Automation may result in an account ban.

## EN

1. Send **Testo-Highlight-3.0.5-Win64.zip**. Extract the whole archive before opening the EXE. No Python, Lua installation or administrator rights are required to run the desktop app. This is an x64 Windows build, not a 32-bit Windows build.
2. Copy the included **TestoHighlight** folder to the game's `Interface\AddOns`. Its `.toc` and two `.lua` files must be directly inside `Interface\AddOns\TestoHighlight`, not in a second nested folder. If you only received the **3.0.5** EXE, launch it and choose **Extract AddOn**. Export to an empty folder first if you have an existing AddOn to back up. The exporter does not overwrite it. Restart the game and use `/thp` to check the AddOn.
3. At full health, enter your exact maximum HP and click **Connect**. Add rules to your own named profile; the factory Default has no rules. Check readings in **Dry run** first. Do not distribute your profiles, settings or logs with the release.
4. **No window, or settings not retained?** Run `Diagnostics.cmd` from the extracted ZIP. It prints the exit code and, when the EXE starts, the location of a JSON report under the current user's temp folder. It checks the UI, native imports, local storage and bundled AddOn without connecting to a game, sending keys or uploading anything. If Windows cannot start the EXE, the script says that no report was produced. Verify the download against the release's SHA-256 file; do not turn off Windows security to run it.
5. **Window opens but the game has no data?** Check AddOn placement and `/thp`. Diagnostics does not check the game connection. New installations keep settings/logs in `%LOCALAPPDATA%\Testo Highlight`. Existing writable installations with local profiles continue using their adjacent folder; otherwise it is left untouched. Back up and copy your own profiles if migrating.

Developer build: create a Windows x64 Python 3.14 `venv`, install `requirements-dev.txt`, then run `build.cmd`. It runs unit tests, builds the EXE, then tests both the extracted ZIP and a standalone EXE using a temporary user directory, unrelated working directory and Windows-only PATH. Lua bindings are needed for development tests, not for the packaged app. Send `dist/Testo-Highlight-3.0.5-Win64.zip`; the versioned EXE is `dist/3.0.5/Testo Highlight.exe`. A recognized older build at `dist/Testo Highlight.exe` is refreshed only after verification; unknown files are not overwritten.

## RU

Это помощник для отслеживания HP и автоматических нажатий для Firestorm 12.0.7. За автоматизацию могут заблокировать аккаунт.

1. Передавай **Testo-Highlight-3.0.5-Win64.zip**, а не старый архив одного аддона. Распакуй ZIP целиком и только потом запускай EXE. Нужна 64-битная Windows; устанавливать Python, Lua или запускать приложение от администратора не требуется.
2. Скопируй папку **TestoHighlight** в `Interface\AddOns` игры. В `Interface\AddOns\TestoHighlight` должны лежать `.toc` и два `.lua`, без вложенной одноимённой папки. Если есть только EXE **версии 3.0.5**, нажми **Извлечь аддон** (в английском интерфейсе **Extract AddOn**). Если аддон уже установлен, извлеки новый в пустую папку и сохрани резервную копию старого. Экспортёр существующую установку не затирает. Перезапусти игру и проверь аддон командой `/thp`.
3. На полном здоровье введи точный максимум HP и нажми **Подключить**. Создай свой профиль с правилами: в заводском Default их нет. Сначала проверь показания в **Тест без нажатий**. Чужие профили и журналы в поставку не входят.
4. **Нет окна или не сохраняются настройки?** Запусти `Diagnostics.cmd` из распакованного ZIP. Он покажет код выхода и путь к JSON в твоей временной папке, если EXE запустился. Проверяются окно, встроенный аддон и доступ к папке настроек. Подключения к игре, нажатий и отправки данных нет. Если Windows не смогла запустить EXE, отчёта не будет. Сверь SHA-256 архива с файлом в релизе; не отключай защиту Windows.
5. **Окно есть, но нет данных из игры?** Проверь расположение аддона и команду `/thp`. Офлайн-диагностика не подтверждает подключение к игре. Новые установки хранят настройки и журналы в `%LOCALAPPDATA%\Testo Highlight`. Старый доступный на запись каталог с профилями подхватывается рядом с EXE; недоступный не изменяется. При переносе сохрани резервную копию своих профилей.
