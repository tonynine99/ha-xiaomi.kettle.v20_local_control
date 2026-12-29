# Xiaomi Smart Kettle 2 Pro (`xiaomi.kettle.v20`) — Локальная интеграция для Home Assistant

[English documentation (README.md)](README.md)

Оригинальный, полностью локальный драйвер для **Xiaomi Smart Kettle 2 Pro** (`xiaomi.kettle.v20`) без зависимости от облака Xiaomi. Работает напрямую по локальной сети Wi-Fi 2,4 ГГц через зашифрованные UDP-пакеты MiIO/MIoT (`порт 54321`), используя только **локальный IPv4-адрес** и **32-символьный шестнадцатеричный токен** чайника.

## Подтверждённое железо и прошивка

| Параметр | Подтверждённое значение |
| :--- | :--- |
| **Модель** | `xiaomi.kettle.v20` |
| **Устройство** | Xiaomi Smart Kettle 2 Pro (`MJJYSH01-A` / `BHR9107EU`) |
| **Платформа** | `ESP32` |
| **Базовая прошивка** | `2.2.7_0016` (новые совместимые прошивки поддерживаются автоматически) |
| **Минимальная версия HA** | `2024.12.0` |
| **Зависимость от облака** | **ОТСУТСТВУЕТ** (100% локально) |

## Правила физической безопасности
- **Минимальный уровень воды:** `0,5 л` | **Максимальный уровень:** `1,7 л`
- Используйте чайник только для кипячения воды и только на штатной подставке.
- Протокол MIoT **не передаёт** уровень воды. Никогда не включайте пустой чайник.
- **Safety Engine** автоматически блокирует запуск нагрева, если чайник снят с базы (`Положение чайника = Снято с базы`) или зафиксирована аппаратная ошибка.
- Запуск нагрева из автоматизаций без присмотра **отключён по умолчанию** и включается вручную в настройках интеграции после проверки безопасности.

## Логика работы кнопок и аппаратные условия
Прошивка Xiaomi Smart Kettle 2 Pro поддерживает два физических алгоритма нагрева (`Кипячение` до 99 °C и `Нагрев` без кипячения). Каждая кнопка запускает строго определённый сценарий на плате чайника:

| Кнопка | Какую температуру берёт | Температура подогрева | Аппаратное поведение и индикация на базе |
| :--- | :--- | :--- | :--- |
| **Вскипятить** | `99 °C` | Выкл (`auto-keep-warm = False`) | Доводит воду до 99 °C и полностью отключается. |
| **Вскипятить с подогревом** | `99 °C` | **Температура поддержания тепла** (`40–90 °C`) | При кипячении горят оба белых кольца -> после 99 °C правое кольцо гаснет и вода остывает -> при падении на 1 °C ниже температуры подогрева левое кольцо загорается **синим** и держит тепло заданное время. |
| **Нагреть** | **Целевая температура** (`40–99 °C`) | Выкл (`auto-keep-warm = False`) | Нагревает воду ровно до `Целевой температуры` без кипячения и отключается. |
| **Нагреть с подогревом** | **Температура поддержания тепла** (`40–90 °C`) | **Температура поддержания тепла** (`40–90 °C`) | Прошивка чайника привязывает целевой нагрев и удержание к одной температуре (`Температура поддержания тепла`), нагревает воду без кипячения и удерживает её с синим кольцом. |
| **Остановить нагрев** | — | — | Выполняет аппаратную команду остановки `stop-work` (`SIID 3 / AIID 1`) и переводит чайник в `Ожидание`. |

## Настройка пользовательских пресетов регулятора (слоты 1–6)
Заводские слоты 1–4 (`Молоко 45°C`, `Мёд 60°C`, `Чай 70°C`, `Кофе 85°C`) автоматически отображаются на выбранном языке интерфейса. Пустые слоты 5–6 скрыты из списка, пока вы не зададите им температуру через **Инструменты разработчика -> Действия -> `xiaomi_kettle_v20.set_preset`**:

```yaml
action: xiaomi_kettle_v20.set_preset
data:
  slot: 5
  target_temperature: 80
  name: "Зелёный чай"
```

## Компактная карточка для дашборда Home Assistant (YAML)
```yaml
type: vertical-stack
cards:
  - type: horizontal-stack
    cards:
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_current_water_temperature
        name: Вода
        color: orange
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_status
        name: Статус
        color: blue
      - type: tile
        entity: sensor.xiaomi_smart_kettle_2_pro_kettle_position
        name: База
        color: green

  - type: horizontal-stack
    cards:
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_start_boiling
        name: Вскипятить
        icon: mdi:kettle-steam
        tap_action:
          action: toggle
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_start_boiling_with_keep_warm
        name: Кипятить + тепло
        icon: mdi:kettle-steam-outline
        tap_action:
          action: toggle
      - type: button
        entity: button.xiaomi_smart_kettle_2_pro_stop_heating
        name: Стоп
        icon: mdi:kettle-off
        tap_action:
          action: toggle

  - type: entities
    show_header_toggle: false
    entities:
      - entity: select.xiaomi_smart_kettle_2_pro_active_knob_preset
        name: Напиток (пресет)
      - entity: button.xiaomi_smart_kettle_2_pro_start_heating_with_keep_warm
        name: Нагреть до пресета и держать
      - entity: number.xiaomi_smart_kettle_2_pro_keep_warm_temperature
        name: Температура удержания
      - entity: switch.xiaomi_smart_kettle_2_pro_auto_keep_warm
        name: Автоподогрев после кипячения
```

## Установка через HACS (пользовательский репозиторий)
1. Откройте **HACS** в Home Assistant -> нажмите три точки в правом верхнем углу -> **Пользовательские репозитории** (Custom repositories).
2. Вставьте `https://github.com` и выберите категорию **Интеграция** (Integration).
3. Нажмите **Добавить**, найдите **Xiaomi Smart Kettle 2 Pro (Local)** и нажмите **Скачать**.
4. Перезагрузите Home Assistant -> **Настройки -> Устройства и службы -> Добавить интеграцию** -> **Xiaomi Smart Kettle 2 Pro (Local)**.

## Благодарности и атрибуция
- Иконки бренда и устройства созданы на платформе [Flaticon](https://flaticon.com "Flaticon").
