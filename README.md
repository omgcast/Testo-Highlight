# Midnight

**Firestorm 12.0.7 · Windows x64 · English / Русский**

[Download the Windows release](https://github.com/omgcast/Midnight-Firestorm/releases/latest) · [Инструкция на русском](#русский) · [Build from source](#development)

Midnight pairs a Windows app with the Testo Highlight addon. It can send key presses for personal defenses, interrupts, stuns and Assisted Highlight recommendations. Start with **Dry run** to see decisions without sending input.

> Automation may violate server rules and put your account at risk. The Windows executable is unsigned. Compatibility is limited to the tested client build. No party or raid healing is included.

## Quick start

1. Download **Midnight-3.0.1-Win64.zip** from Releases. Extract it to a writable folder. No Python installation is needed.
2. Copy the whole `TestoHighlight` folder into the game's `Interface\AddOns` directory. Check that `Interface\AddOns\TestoHighlight\TestoHighlight.toc` exists. Enable the addon and enter `/thp` in game. It should report **2.9**. Restart the game if the addon is missing.
3. Run `Midnight.exe`. Enter your exact maximum HP. Open Character Info with **C** and hover over **Stamina**. Restore full health and select **Connect**. Avoid changing gear during detection. Compare the HP readings before continuing.
4. Put the spell on a visible standard action bar and bind it in game. For a defense, check that it targets you while an enemy is selected. Choose **+ Rule**, enter the binding and HP threshold, then click the condition button. **Save as** creates a named profile.
5. Choose **Dry run**, return to the game and check **Activity**. Press **End** to stop. Use **Insert** in the game to toggle live input. Stop before chatting, switching characters or leaving the world.

| Control | Effect |
| --- | --- |
| Insert | Toggle live input while the game has focus |
| End | Stop live input or dry run, or cancel connection |
| /thp | Show the addon version, visible buffs, watched IDs and bindings |
| /reload | Reload addon data. Reconnect afterward |

## One ability, one rule

For example, if Word of Glory is bound to **F**, try **F · HP ≤ 80% · Spell activation**. All three must match. A spell activation indicates a proc, but does not guarantee a free cast. Only repeat a binding for alternative rules. The app reads rows from the top down.

| Condition | When it matches |
| --- | --- |
| HP only | HP is at or below your threshold and the ability is ready |
| Spell activation | The game reports an activation overlay for that ability |
| Buff active | The player has the specified aura ID |
| Buff absent | The aura is missing from a scan the addon reports as complete |
| Stagger | Delayed damage reaches the configured percentage of maximum HP |
| Stagger and activation | Both the damage threshold and the brew proc match |

Mana and Holy Power are optional minimums. Entering `<3` requires 0–2 Holy Power and explicit spell usability. A discount can also satisfy this condition. Some combat data may be hidden, so check your rules in Dry run before relying on them. Stagger and buff absence depend on what the client exposes.

## How decisions work

- The addon checks visible action bars, public cooldowns, resources, player effects and target casts. The desktop app reads HP and the addon's data from the local game process. It does not write to process memory. Live mode sends keyboard input to the focused game.
- A ready defense at 35% HP or lower takes priority. Otherwise, the app checks target control, then alternates eligible defenses with DPS. Interrupts precede fallback stuns. Up to two distinct control keys may be attempted per cast. Target immunity is not checked.
- Enable **Assisted Highlight** in game and **DPS** in the app for recommended attacks. DPS requires an attackable target. Bindings reserved for defenses or control are excluded. Standard DPS bindings are A–Z, 0–9, F1–F12, minus and equals.
- Unknown readiness or a missing addon sample blocks input immediately. An unconfirmed attempt increases the retry delay for that key. A successful cast event does not prove that an interrupt landed.

## Local data and diagnostics

`Default` is a blank template. Named profiles live in `profiles/` beside the EXE. Back up that folder before updating. The app exports numeric buff IDs from saved profiles to `TestoHighlight/Buffs.lua` in the installed addon. Reload and reconnect when prompted.

Double-click an activity entry for the full text. **Sent** means Windows input was issued. **Ability used** means the game reported success. **Cooldown started** is indirect evidence. **Skipped** names the blocking condition. Logs rotate in `logs/` at 1 MiB with three backups. Review logs before sharing them.

| Symptom | Check |
| --- | --- |
| Addon offline | Verify /thp, the folder path and version, then reconnect at full HP |
| Green dot, no action | The key is ready. Check the rule, combat state, game focus and Activity |
| Buff never detected | Check the aura ID in /thp. The client may hide it during combat |
| No DPS | Check the target, visible bindings, Assisted Highlight and the DPS checkbox |

## Русский

**[Скачать сборку для Windows](https://github.com/omgcast/Midnight-Firestorm/releases/latest)**. Автоматизация может нарушать правила сервера. Сборка без цифровой подписи. Программа рассчитана на Firestorm 12.0.7, лечит только своего персонажа.

1. Распакуй **Midnight-3.0.1-Win64.zip** в папку с правом записи. Устанавливать Python не нужно. Скопируй папку `TestoHighlight` в `Interface\AddOns` игры. Включи аддон. Команда `/thp` должна показать версию **2.9**.
2. Запусти `Midnight.exe`. Введи точный максимум HP из меню персонажа **C → Выносливость**. При полном здоровье нажми **Подключить** и сравни показания. Не меняй экипировку во время поиска.
3. Назначь клавишу на видимой стандартной панели. Проверь, что защита применяется к тебе даже с выбранным врагом. Нажми **+ Правило**. Для паладина достаточно одной строки **F · HP ≤ 80% · Подсветка способности**, если на F стоит Word of Glory. Подсветка сама по себе не гарантирует бесплатное применение.
4. В одной строке должны выполняться все заданные условия. Несколько строк с одной клавишей дают альтернативы. Можно проверять наличие бафа, его отсутствие при полном списке, пошатывание в процентах от максимального HP или сочетание пошатывания и подсветки отвара. Пустые поля ресурсов игнорируются.
5. **Default** остаётся пустым. Нажми **Сохранить как…** для создания профиля. После обновления списка бафов введи `/reload` и подключись заново.
6. Запусти **Тест без нажатий**, вернись в игру и проверь журнал. **End** останавливает работу. **Insert** в игре включает и выключает ввод. Для DPS включи Assisted Highlight и отметь DPS в приложении.

Программа читает HP и данные аддона из памяти игры, не изменяя её. В активном режиме она отправляет клавиши. При критическом HP приоритет получает готовая защита, затем проверяются прерывания и станы. В обычном режиме защита чередуется с DPS. Скрытые данные могут блокировать правила. Зелёная точка показывает готовность кнопки.

Двойной щелчок открывает полную запись. «Отправлено» означает ввод Windows, «Применение подтверждено» означает ответ игры. Причина пропуска указана в журнале. Профили сохраняются в `profiles/`, журналы в `logs/`. [Подробная памятка](README.txt).

## Development

Use 64-bit Python 3.14 with Tcl/Tk on Windows. The desktop runtime uses the standard library. Lupa runs the Lua 5.1 fixtures and PyInstaller builds the executable.

```powershell
py -3.14 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m unittest discover
.\main.cmd
```

Run `.\build.cmd` to execute the tests, build the EXE, package a clean addon and smoke-test the extracted archive. The ZIP and its SHA-256 file are written to `dist/`. To verify a download, compare the release checksum with the output below.

```powershell
Get-FileHash .\Midnight-3.0.1-Win64.zip -Algorithm SHA256
```
