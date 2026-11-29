---
# gstack: design-md-format=spec
name: Клодик
description: Карманный девайс — каждое окно Клодика это маленький литой гаджет с экранчиком, в котором живёт персонаж.
colors:
  shell: "#D97757"
  shell-mold: "#9E4E33"
  shell-highlight: "#F2A685"
  shell-label: "#3A1F14"
  graphite: "#3A3936"
  graphite-mold: "#242321"
  graphite-highlight: "#55534F"
  bezel: "#2B2927"
  lcd: "#A9B394"
  lcd-shade: "#8E987A"
  ink: "#1E2819"
  ink-dim: "#97A182"
  keycap: "#ECE7DD"
  keycap-shadow: "#B8B1A3"
  primary: "#2C55D1"
  primary-slab: "#1C3A94"
  on-primary: "#FFFFFF"
  transparent-key: "#FF00FE"
typography:
  shell-label:
    fontFamily: Onest
    fontWeight: 600
    fontSize: 11pt
  key-label:
    fontFamily: Onest
    fontWeight: 600
    fontSize: 13pt
  lcd-title:
    fontFamily: JetBrains Mono
    fontWeight: 700
    fontSize: 28pt
  lcd-body:
    fontFamily: JetBrains Mono
    fontWeight: 400
    fontSize: 12pt
rounded:
  shell: 28px
  lcd-bezel: 16px
  lcd-glass: 10px
  key: 12px
  switch: 14px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
  2xl: 40px
components:
  key-primary:
    backgroundColor: "{colors.primary}"
    slabColor: "{colors.primary-slab}"
    textColor: "{colors.on-primary}"
    rounded: "{rounded.key}"
  key-secondary:
    backgroundColor: "{colors.graphite}"
    slabColor: "{colors.graphite-mold}"
    textColor: "{colors.keycap}"
    rounded: "{rounded.key}"
  switch:
    trackColor: "{colors.bezel}"
    thumbColor: "{colors.keycap}"
    ledOn: "{colors.primary}"
    rounded: "{rounded.switch}"
  lcd:
    bezelColor: "{colors.bezel}"
    glassColor: "{colors.lcd}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lcd-bezel}"
---

# Клодик

## Overview

**Creative North Star:** «Дорого и живо» — окна выглядят как премиальное железо (между «Электроникой» и Teenage Engineering), а персонаж не исчезает: он живёт в экранчике каждого окна.
**Product context:** пиксельный питомец-помощник для Windows 11, для владельца и его друзей-геймеров; окна поверх тёмных обоев, игр и IDE. Реализация — Python + tkinter, рисование на Canvas.
**Mode per surface:** установщик и знакомство — Experience (первое впечатление); меню по ПКМ — Operate (быстро и без раздумий); настройки, «Душа», журнал — Operate/Read.
**Reference sites:** https://trends.daisyui.com/ui-design-trends-2026/ , https://raycast.com/blog/a-fresh-look-and-feel , https://linear.app/blog/behind-the-latest-design-refresh
**Key characteristics:**
- Окно — это вещь: без рамки Windows, фигурный корпус, тащится за корпус.
- Информация живёт на экранчике-LCD; Клодик в нём спит, ходит, реагирует.
- Кнопки — клавиши с толщиной: при нажатии опускаются.
- Первое окно — оранжевое (цвет самого Клодика), повседневные — графитовые.

## Colors

**Strategy:** Committed — оранжевый Клодика владеет «вау»-поверхностями (установщик, знакомство), графит — повседневными. Кобальт — только главное действие, одна кнопка на окно.
**Light or dark:** корпуса тёмные или насыщенные, потому что окна висят над тёмными обоями, играми и редакторами кода; светлое — только стекло экранчика и колпачки клавиш, как у настоящего железа.
Объём даёт пара «цвет + литая тень» (shell/shell-mold, graphite/graphite-mold, primary/primary-slab): тень всегда ниже и темнее, никогда не свечение. Неактивное на экране — ink-dim, активное — ink.

## Typography

Onest — надписи, отпечатанные на корпусе, и подписи клавиш (современный гротеск с хорошей кириллицей). JetBrains Mono — всё, что показывает экранчик (моно-текст как на LCD-гаджетах). Цифры счётчиков — рисованный сегментный дисплей. Слово «КЛОДИК» — пиксельный логотип, рисуется клетками, а не шрифтом (у Pixelify Sans сломана кириллица: «К»).
Оба шрифта — OFL (лицензии рядом), лежат в `klodik/data/fonts` (вариативные TTF из google/fonts) и едут в exe; подключаются только для процесса через AddFontResourceEx(FR_PRIVATE) в `klodik/device.py`. Семейства: `Onest SemiBold` (константа `UI`) и `JetBrains Mono` (`MONO`, жирный — стилем bold). Если подключить не вышло — запасные Segoe UI Variable Text Semibold и Consolas.

## Layout

Установщик — портретный девайс 420×560: экран 356×240 сверху, под ним переключатели, внизу главная клавиша. Знакомство — альбомный 640×400: экран слева, управление справа. Меню — вертикальная полоса 248 px. Поля корпуса 32–40 px, ряды переключателей через 40 px. Одна главная клавиша на окно, справа от неё — маленькая графитовая «✕».

## Elevation & Depth

Только сдвиг: корпус лежит на своей литой тени (6 px вниз), клавиша — на плите (6 px вниз), экран утоплен (внутренняя тень сверху-слева 3 px). Никаких свечений с нулевым сдвигом и размытий.

## Shapes

Корпус 28, рамка экрана 16, стекло 10, клавиши 12, переключатели 14 (капсула). Внутренний радиус = внешний − зазор.

## Components

- **key-primary / key-secondary:** колпачок на плите; нажатие — колпачок вниз на 4 px, команда после отпускания (60 мс). Disabled — плита и колпачок одного цвета ink-dim.
- **switch:** дорожка-bezel 72×28, колпачок-ползунок, справа LED (кобальт — включено). Клик по ползунку, LED или подписи переключает.
- **lcd:** рамка-bezel, стекло lcd, внутренняя тень lcd-shade, «пол» линией ink-dim, на нём Клодик.
- **progress:** 20 ячеек на экране; Клодик идёт по ним.
- **Пустые и ошибки:** ошибка — текст на экране + Клодик грустит; загрузка — Клодик ходит/думает, никогда не пустой экран.

## Do's and Don'ts

- Do: каждое новое окно строить из `klodik/device.py` (Device, lcd, switch, key).
- Do: показывать Клодика в экранчике любого окна, где есть место.
- Do: одна кобальтовая клавиша на окно — главное действие.
- Do: подписи короткие и человеческие («Установить», «Запускать вместе с Windows»).
- Don't: стандартные серые виджеты tk (Checkbutton, Button) и рамку Windows в новых окнах.
- Don't: свечения, неон, градиентные кнопки, фиолетовый.
- Don't: карточка в карточке, иконка в цветном кружке над каждым заголовком.
- Don't: эмодзи как оформление (исключение — ✓ и ✕ как символы на клавишах).

## Motion

- **Approach:** intentional — каждое движение объясняет действие (нажалось, переключилось, выехало).
- **Easing:** enter(ease-out) exit(ease-out) move(ease-in-out)
- **Duration:** micro 60–90 ms (клавиша, ползунок), short 140–200 ms (меню выезжает), medium 300 ms, long 600 ms.
- **The one authored moment:** установка — спящий Клодик просыпается и идёт по полоске прогресса, «пиная» каждую ячейку.

## Decisions Log
| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-11-29 | Initial design system: «Карманный девайс» | /design-consultation: владелец выбрал «дорого и живо»; идея девайса — от независимого дизайнера (Claude-агент), графит и пиксельный логотип — из моего варианта; утверждено по живому прототипу установщика |
| 2026-11-29 | Шрифты Onest и JetBrains Mono вшиты | Владелец разрешил скачать; вариативные TTF, Windows отдаёт именованные начертания, ставятся только в процесс |
