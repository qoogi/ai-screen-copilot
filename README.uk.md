# AI Screen Copilot (Gemini Vision + Живий Тандем із Web Cockpit)

> 🌐 **Мова / Language:** [🇬🇧 English](README.md) | **🇺🇦 Українська**

Легкий десктопний AI-асистент (HUD поверх усіх вікон) для Windows на **Python**, **PyQt6** та **Google Gemini API (`google-genai`)**. Працює як автономно, так і в **живому тандемі** з [ai-support-copilot-toolkit](https://github.com/qoogi/ai-support-copilot-toolkit) — автоматично підтягує найсвіжішу Базу Знань (SOP) і в 1 клік передає ескалації прямо в **Jira-конструктор** веб-кокпіту.

## Основні можливості

- **Живий Тандем із Cockpit Studio (`config.py`, `ui_overlay.py`):**
  - **Автосинк Бази Знань (`/api/prompt`):** при кожному запиті автоматично тягне найсвіжіший промпт із `http://127.0.0.1:8765/api/prompt` (якщо веб-студія вимкнена — безшовно перемикається на локальний файл `support_system_prompt.txt`).
  - **1-клік кнопка `🎫 Jira` (`/api/handoff`):** витягує з активного чату Департамент, Пріоритет, метод/суму, Ref/ARN/TxID, Summary та чекліст і передає їх прямо в **Jira Ticket Builder** у браузері (або копіює готовий **Jira Wiki Markup** у буфер обміну, якщо веб-кокпіт не запущений).
  - **1-клік кнопка `🌐`:** миттєво відкриває Cockpit Studio у браузері.
- **Сучасний темний HUD + вкладки паралельних чатів (`ui_overlay.py`):**
  - Стильний темний інтерфейс у єдиній палітрі з Web Cockpit.
  - Паралельні вкладки **`Chat 1 / Chat 2 / +`** із незалежною багатоходовою пам'яттю (AI пам'ятає попередній контекст і не вітається повторно).
  - **Повний перемикач мови інтерфейсу `EN / UA`** прямо в шапці HUD (разом із Налаштуваннями та треєм) і окремий перемикач мови відповідей клієнту **`Відп: Авто / EN / UA`** + кнопки **`Копія 1` / `Копія 2`** для чистого копіювання без Markdown.
- **Мультимодальний стрімінг Gemini 3 / 4 (`gemini_client.py`):** підтримує `gemini-3.5-flash-lite` (дефолт), `gemini-3.5-flash`, `gemini-3.5-pro`, `gemini-3.8-flash`, `gemini-4-hydrogen/neon/carbon` або будь-який кастомний ID моделі в окремому потоці (`QThread`).
- **Локальне маскування PII (`pii_masker.py`):** автоматично приховує конфіденційні дані на пристрої перед відправкою в API (email, банківські картки, телефони, IP-адреси, крипто-гаманці й TxID).
- **Невидимість на шарингу екрана (`stealth.py`):** використовує Win32 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`, щоб HUD не потрапляв у записи та дзвінки (OBS, Teams, Meet, Zoom).
- **Глобальні гарячі клавіші (`hotkeys.py`):**
  - `Ctrl + Shift + B` — розібрати скопійований текст із буфера обміну (з PII-фільтром)
  - `Ctrl + Shift + A` — виділити область екрана (скріншот)
  - `Ctrl + Shift + C` — скопіювати чистий Варіант 1 відповіді
  - `Ctrl + Shift + H` — приховати / показати HUD

## Архітектура

```text
ai-screen-copilot (Десктоп PyQt6 HUD)  <── Live HTTP (127.0.0.1:8765) ──>  ai-support-copilot-toolkit
  ├── GET  /api/prompt   (автосинк актуальної Бази Знань SOP)
  └── POST /api/handoff  (1-клік відправка тікета в Jira Builder)

main.py            -> Точка входу, підключення хоткеїв, трею та HUD
capture.py         -> Захоплення екрана та виділення довільної області
pii_masker.py      -> Локальне regex-маскування PII та крипто-ідентифікаторів
gemini_client.py   -> QThread-воркер стрімінгу мультимодальних відповідей Gemini
ui_overlay.py      -> Головне вікно HUD (вкладки чатів, Copy 1/2, 🎫 Jira handoff)
ui_settings.py     -> Налаштування (API-ключ, модель, мова відповідей, Cockpit URL + Test)
stealth.py         -> Win32 WDA_EXCLUDEFROMCAPTURE захист від захоплення екрана
config.py          -> Збереження конфігу, клієнт Live Cockpit KB та Jira handoff
```

## Швидкий старт (Windows 10/11)

1. Встанови **Python 3.11+**.
2. Запусти `run.bat` (автоматично створить `.venv` і встановить `requirements.txt`):
   ```powershell
   .\run.bat
   ```
3. Відкрий **Налаштування (⚙)** у верхній панелі, встав безкоштовний ключ із [Google AI Studio](https://aistudio.google.com/apikey) і натисни **Test** біля **Cockpit URL** (`http://127.0.0.1:8765`), якщо запускаєш у тандемі з [ai-support-copilot-toolkit](https://github.com/qoogi/ai-support-copilot-toolkit).

## Збірка у standalone `.exe` (опціонально)

Запусти `build_exe.bat` для збірки в окремий виконуваний файл Windows через PyInstaller.

## Ліцензія

MIT
