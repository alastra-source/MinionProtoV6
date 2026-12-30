# MinionProto v6 — Менеджер аддонов на основе Minion

**MinionProto v6** — графический менеджер аддонов для **The Elder Scrolls Online (ESO)**, вдохновлённый Minion.
Позволяет устанавливать, обновлять и удалять аддоны из каталога ESOUI, автоматически ставить зависимости (`DependsOn`), проверять совместимость с `APIVersion`, делать бэкапы/откаты и диагностировать манифесты и `Log.txt`.

## Возможности

- Каталог ESOUI с кэшем и офлайн-режимом
- Установка / обновление / удаление аддонов и `.zip`
- Автоустановка зависимостей (`DependsOn`, `AddOnVersion`)
- Обнаружение встроенных библиотек (embedded Libs)
- Бэкапы (до 5 на аддон) и откат
- Удаление неиспользуемых `Libs`
- Диагностика: `Log.txt`, автоопределение API, BOM, строки > 301 байт
- Бэкап `SavedVariables`
- Избранное, тёмная/светлая темы, фильтры и сортировка

## Установка

    git clone https://github.com/alastra-source/MinionProtoV6.git
    cd MinionProtoV6
    pip install -r requirements.txt
    python main.py

## Документация

Подробное руководство — в [Wiki](../../wiki).

## Лицензия

MIT
