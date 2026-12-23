<div align="center">

# Zapret Visuals

**Графический интерфейс для Zapret на Windows**

Управление стратегиями, тестирование подключения, редактирование сетевых списков и встроенный Telegram WS Proxy — в одном приложении.

[![Скачать последнюю сборку](https://img.shields.io/badge/Скачать-последнюю_сборку-2ea44f?style=for-the-badge&logo=windows)](https://github.com/vnikolas2009/ZapretVisuls/releases/latest/download/Zapret-Visuals-windows.zip)

[Сообщить об ошибке](https://github.com/vnikolas2009/ZapretVisuls/issues) · [Обсуждения](https://github.com/vnikolas2009/ZapretVisuls/discussions) · [Все релизы](https://github.com/vnikolas2009/ZapretVisuls/releases)

![Windows](https://img.shields.io/badge/Windows-10%2F11-3978c6?logo=windows)
![Python](https://img.shields.io/badge/Python-3.11-3776ab?logo=python)
![Build](https://img.shields.io/badge/build-PyInstaller%20onedir-6b7280)
![Interface](https://img.shields.io/badge/interface-pywebview-8b5cf6)

</div>

---

## Что это

**Zapret Visuals** — сторонний GUI-проект для управления Windows-сборкой [Flowseal/zapret-discord-youtube](https://github.com/Flowseal/zapret-discord-youtube). Он не заменяет оригинальный Zapret и не является официальным приложением Flowseal: интерфейс предоставляет более удобный доступ к стратегиям и настройкам, а системную работу выполняют оригинальные компоненты Zapret.

Приложение распространяется как ZIP-архив с папкой PyInstaller (**onedir**). При сборке в неё автоматически добавляются актуальные файлы Zapret от Flowseal и исполняемый файл Telegram WS Proxy.

## Возможности

| Раздел | Что умеет |
|---|---|
| **Главная** | Состояние обхода, запуск и остановка, сетевой трафик и проверка доступности ресурсов |
| **Стратегии** | Просмотр доступных `general*.bat`, запуск выбранной стратегии |
| **Тесты** | Проверка стратегий и сравнение доступности целевых ресурсов |
| **Сетевые списки** | Просмотр и редактирование доменов, IP-адресов, исключений и hosts; проверка формата и резервные копии |
| **Настройки** | Настройки Game Filter, IPSet и других доступных параметров Zapret |
| **Telegram WS Proxy** | Запуск и остановка локального прокси, настройка порта и Secret, копирование ссылки для Telegram |
| **Внешний вид** | Несколько цветовых тем и настройки интерфейса |

### Telegram WS Proxy

В приложение включён [Flowseal/tg-ws-proxy](https://github.com/Flowseal/tg-ws-proxy). Он запускается как отдельный локальный процесс, а управлять им можно из вкладки **Telegram WS Proxy**:

- запуск и остановка прокси;
- отображение состояния процесса и готовности локального порта;
- настройка порта и Secret;
- копирование ссылки подключения и открытие её в Telegram.

По умолчанию прокси использует адрес `127.0.0.1:1443`. Это локальный адрес на вашем компьютере, а не публичный сервер. Для работы Telegram Desktop должен быть установлен на том же устройстве. Сам TG WS Proxy остаётся отдельным процессом и может отображать собственный значок в системном трее.

## Загрузка и запуск

1. Нажмите зелёную кнопку **«Скачать последнюю сборку»** в верхней части README. Загрузка ZIP-архива начнётся напрямую.
2. Распакуйте архив целиком в отдельную папку. Не запускайте EXE прямо из архива.
3. Откройте папку `ZapretVisuals` и запустите `ZapretVisuals.exe`.
4. Подтвердите запрос Windows UAC — приложению нужны права администратора для управления сетевыми компонентами Zapret.
5. На вкладке **Стратегии** выберите стратегию и запустите её. Если выбранная стратегия не подходит вашему подключению, остановите её и проверьте другую.

> [!IMPORTANT]
> Не удаляйте папки `zapret` и `tg-ws-proxy` из комплекта приложения: в них находятся необходимые файлы. Для корректной работы распаковывайте архив полностью.

### Если приложение не запускается

- Убедитесь, что архив распакован полностью.
- Проверьте, не поместил ли антивирус файлы WinDivert в карантин.
- Запустите приложение повторно и подтвердите запрос UAC.
- Не запускайте несколько копий Zapret Visuals одновременно.
- Если проблема сохраняется, приложите описание ошибки и сведения о Windows в [Issues](https://github.com/vnikolas2009/ZapretVisuls/issues).

## Сетевые списки

В разделе **Сетевые списки** можно редактировать используемые Zapret файлы:

| Файл | Назначение |
|---|---|
| `lists/list-general-user.txt` | Домены, которые нужно обрабатывать |
| `lists/list-exclude-user.txt` | Домены-исключения |
| `lists/ipset-all.txt` | IP-адреса и подсети для фильтрации |
| `lists/ipset-exclude-user.txt` | IP-адреса и подсети-исключения |
| Системный `hosts` | Файл Windows `%SystemRoot%\\System32\\drivers\\etc\\hosts` |

Перед изменением сетевых файлов приложение проверяет формат данных и сохраняет резервную копию. Тем не менее перед массовым редактированием рекомендуется самостоятельно сохранить копию папки приложения.

Режимы IPSet:

- **loaded** — использовать загруженный список IP;
- **none** — не применять фильтрацию по IPSet;
- **any** — применять фильтрацию ко всем IP. Этот режим может нарушить доступ к ресурсам, которые не должны обрабатываться Zapret.

## Сборка из исходников

Для самостоятельной сборки потребуется Windows, Python 3.11 и доступ к GitHub.

```powershell
git clone https://github.com/vnikolas2009/ZapretVisuls.git
cd ZapretVisuls
python -m pip install --upgrade pip
python -m pip install pywebview pyinstaller psutil
python -m PyInstaller --clean --noconfirm --onedir --noconsole --uac-admin --name ZapretVisuals --add-data "ui.html;." --distpath dist app.py
```

Команда выше собирает только интерфейс и backend. Для полного комплекта с папками `zapret` и `tg-ws-proxy` используйте workflow **Build Windows EXE** в GitHub Actions: он дополнительно загружает актуальные релизы Flowseal Zapret и TG WS Proxy, помещает их в папку приложения и упаковывает результат в ZIP.

Готовые сборки публикуются в [Releases](https://github.com/vnikolas2009/ZapretVisuls/releases). В каждой сборке указана версия приложения. Обычные коммиты ветки gui создают тестовый артефакт с суффиксом dev и не засоряют список релизов. Официальный релиз создаётся при отправке Git-тега в формате vX.Y.Z, который должен совпадать с файлом VERSION.\n\n### Как выпустить новую версию\n\n1. Измените файл VERSION, например с 1.1.0 на 1.1.1.\n2. Закоммитьте и отправьте изменение в ветку gui.\n3. Создайте и отправьте тег версии: `git tag v1.1.1` и `git push origin v1.1.1`.\n4. Workflow автоматически соберёт полную папку Zapret Visuals, добавит Zapret и Telegram WS Proxy и создаст GitHub Release `Zapret Visuals v1.1.1`.\n\nАрхив релиза называется `Zapret-Visuals-v1.1.1-windows.zip`. Дополнительно создаётся постоянное имя `Zapret-Visuals-windows.zip`, поэтому кнопка скачивания выше всегда ведёт на последнюю стабильную версию.

## Важные замечания

- Zapret не гарантирует работу каждой стратегии у каждого провайдера. Результат зависит от сети, провайдера и текущих методов фильтрации.
- Изменение сетевых списков и режимов фильтрации может повлиять на доступность отдельных сайтов, приложений и игр.
- Компоненты WinDivert могут вызывать предупреждения антивирусов из-за характера своей работы. Не отключайте защиту без понимания последствий; проверяйте происхождение файлов и используйте официальные источники.
- Zapret Visuals не предоставляет VPN и не создаёт удалённый прокси-сервер.
- Проект не связан с Flowseal официально. Вопросы по интерфейсу и сборке Visuals направляйте в Issues этого репозитория; вопросы по оригинальному Zapret — в [репозиторий Flowseal](https://github.com/Flowseal/zapret-discord-youtube).

## Благодарности и авторство

Zapret Visuals — самостоятельный графический интерфейс, построенный поверх работ следующих проектов и разработчиков:

- **[Flowseal](https://github.com/Flowseal)** — автор и сопровождающий проекта [zapret-discord-youtube](https://github.com/Flowseal/zapret-discord-youtube), на базе которого поставляются стратегии и Windows-компоненты. Также автор [tg-ws-proxy](https://github.com/Flowseal/tg-ws-proxy), интегрированного в Visuals.
- **[bol-van](https://github.com/bol-van)** — автор оригинального [zapret2](https://github.com/bol-van/zapret2) и связанных низкоуровневых компонентов, на которых основана работа Zapret.
- **Контрибьюторы Flowseal/zapret-discord-youtube** — за исправления, тестирование, стратегии, списки и документацию. [Полный список участников](https://github.com/Flowseal/zapret-discord-youtube/graphs/contributors).
- **Контрибьюторы Flowseal/tg-ws-proxy** — за разработку и поддержку Telegram WS Proxy. [Участники проекта](https://github.com/Flowseal/tg-ws-proxy/graphs/contributors).
- **Контрибьюторы zapret2** — за развитие оригинального инструментария. [Участники проекта](https://github.com/bol-van/zapret2/graphs/contributors).

Отдельная благодарность всем, кто сообщает об ошибках, проверяет сборки и предлагает улучшения для **Zapret Visuals**. [Список контрибьюторов этого репозитория](https://github.com/vnikolas2009/ZapretVisuls/graphs/contributors).

> [!NOTE]
> Сторонние компоненты сохраняют авторство и лицензии исходных проектов. При распространении сборки сохраняйте соответствующие LICENSE-файлы. Zapret Visuals не заявляет авторство над Zapret, WinDivert или TG WS Proxy.

---

<div align="center">

**Если нашли ошибку или хотите предложить улучшение — [создайте Issue](https://github.com/vnikolas2009/ZapretVisuls/issues).**

</div>
