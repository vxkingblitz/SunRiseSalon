# local-tls Specification

## Purpose

Определяет локальный HTTPS-вход через отдельный reverse proxy и безопасный жизненный цикл самоподписанного сертификата, сохраняемого между запусками стека.

## Requirements

### Requirement: HTTPS reverse proxy
Отдельный Nginx proxy SHALL завершать TLS 1.2/1.3 и передавать запросы внутреннему frontend/Nginx. HTTP SHALL отвечать 308 на HTTPS localhost с настроенным HTTPS-портом и сохранением path/query. Proxy SHALL перезаписывать клиентские forwarded headers и сохранять внешнюю схему HTTPS для downstream.

#### Scenario: Redirect и HTTPS
- **WHEN** клиент запрашивает HTTP `/unknown-page?a=1` при стандартных или переопределённых host-портах
- **THEN** Location указывает `https://localhost:<configured-port>/unknown-page?a=1`, доверяющий сертификату клиент получает SPA по HTTPS, TLS ниже 1.2 не принимается

#### Scenario: Недоверенный Host
- **WHEN** HTTP-запрос содержит произвольный Host и поддельные forwarded headers
- **THEN** Location остаётся на localhost, downstream не получает подставленную клиентом внешнюю схему или адрес

### Requirement: Постоянный самоподписанный сертификат
При пустом project-scoped volume proxy SHALL создавать RSA 3072/SHA-256 сертификат на 365 дней с SAN localhost, 127.0.0.1 и ::1 и закрытым ключом с доступом только владельца. Валидная полная пара SHALL повторно использоваться; неполная, повреждённая, несовпадающая или просроченная пара MUST приводить к явной ошибке без перезаписи. Ключ MUST NOT попадать в Git, build layers и логи.

#### Scenario: Первый и повторный запуск
- **WHEN** proxy запускается с пустым volume, затем restart/recreate с тем же volume
- **THEN** HTTPS проходит проверку hostname и срока с доверием данному сертификату, SAN и параметры соответствуют контракту, fingerprint и ключ не меняются

#### Scenario: Повреждённая пара
- **WHEN** в отдельном новом test volume оставлена частичная, несовпадающая, повреждённая либо просроченная пара
- **THEN** proxy завершается ненулевым кодом с понятной ошибкой без вывода ключа и без замены файлов
