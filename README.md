<p align="center">
  <img src="assets/logo.png" alt="VPN BRO" width="132" />
</p>

<h1 align="center">VPN BRO Bot</h1>

<p align="center">
  <b>Telegram-бот + Cabinet API для продажи VPN-подписок и роутеров</b><br/>
  Интеграция с панелью <a href="https://docs.rw">Remnawave 3.0.0+</a>, личным кабинетом и веб-админкой
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.13" />
  <img src="https://img.shields.io/badge/aiogram-3-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white" alt="aiogram 3" />
  <img src="https://img.shields.io/badge/FastAPI-Cabinet_API-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Remnawave-3.0%2B-4B5563?style=for-the-badge" alt="Remnawave 3.0+" />
  <img src="https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
</p>

<p align="center">
  <a href="https://vpnbro.pro"><b>🌐 Сайт</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/dabroivanov-ship-it/cabinet"><b>🖥 Веб-кабинет</b></a>
  &nbsp;·&nbsp;
  <a href="https://t.me/broremnawave"><b>💬 Сообщество</b></a>
  &nbsp;·&nbsp;
  <a href="CHANGELOG.md"><b>📜 Changelog</b></a>
</p>

---

> **VPN BRO Bot** — это полноценная система продаж: Telegram-бот, REST API для кабинета, админ-панель и интеграция с Remnawave. Подписки, тарифы, платежи, промокоды, партнёрка, лендинги и контент-сайт — в одном стеке.

## 📦 Репозитории

| Репозиторий | Назначение |
| :--- | :--- |
| **Remnawave-bro-bot** <sub>(этот)</sub> | Telegram-бот + Cabinet API на порту `:8080` |
| [cabinet](https://github.com/dabroivanov-ship-it/cabinet) | Веб-кабинет, сайт и админ-панель |

---

## ✨ Возможности

| | |
| :--- | :--- |
| **🚀 Подписки** | Тарифы на разные сроки и мультитариф · лимиты трафика и пакеты с докупкой · лимит устройств · выбор серверов (авто или вручную) · триал (в т.ч. платный) · корзина при нехватке баланса · автопродление · подарки · веб-лендинги без входа |
| **💳 Платежи** | Несколько провайдеров параллельно (карты, СБП, Stars, крипто) · единый баланс → покупка подписки · автопокупка после пополнения · сохранённые карты и рекуррент · фискализация NaloGO · гостевые оплаты с лендингов |
| **📣 Маркетинг** | Промокоды · реферальная программа и партнёрка с выводом · рассылки по сегментам · кампании с трекингом · лендинги · конкурсы · персональные скидки · обязательная подписка на каналы |
| **🌐 Веб** | Сайт + личный кабинет + Telegram Mini App · гайды и база знаний из админки · SEO-страницы · статус серверов · магазин роутеров · рекомендуемые клиенты на главной (Incy / Happ) |
| **🛠 Админка** | Telegram- и веб-панель · RBAC · пользователи, платежи, балансы, автоплатежи · уведомления в топики (покупки, тикеты, ноды, биллинг) · мониторинг трафика · техработы · бэкапы БД |

<details>
<summary><b>💳 Поддерживаемые платёжные провайдеры</b></summary>

**YooKassa** · **Telegram Stars** · **CryptoBot** · **Platega** · **MulenPay** · **WATA** · **Tribute** · **Heleket** · **Pal24** · **CloudPayments** · **FreeKassa** · **Kassa AI** · **RioPay** · **SeverPay** · **RollyPay** · **PayPear** · **OverPay** · **AuraPay**

Полный список и переменные — в [`.env.example`](.env.example).

</details>

---

## 🧩 Изменения VPN BRO

Кастом относительно upstream **Bedolaga / Remnawave**-стека.

- **Кабинет API и контент** — CMS гайдов и базы знаний, SEO HTML из БД, рекомендуемые клиенты на главной, биллинг Remnawave с уведомлениями в Telegram-топик, кампании `/login?campaign=`, домен `vpnbro.pro`.
- **Платежи и финансы** — списание с сохранённой карты при пополнении, автоплатежи и финансы в админке, налоги NaloGO, лендинги и гостевые покупки.
- **Прочее** — магазин роутеров, рефералка и партнёрка, WebSocket для тикетов, rate limit публичного статуса, исправления Remnawave 3.x.

История по датам — в [`CHANGELOG.md`](CHANGELOG.md).

---

## 🐳 Требования

- Linux-сервер с **Docker** и **Docker Compose**
- Токен бота от [@BotFather](https://t.me/BotFather)
- Доступ к панели **Remnawave**
- Свой домен и обратный прокси (**Caddy** / **Nginx**) — для кабинета

---

## 🚀 Установка

### 1. Клонирование и `.env`

```bash
cd /root
git clone https://github.com/dabroivanov-ship-it/Remnawave-bro-bot.git remnawave-bro-bot
cd remnawave-bro-bot

cp .env.example .env
```

Заполните минимум:

```env
BOT_TOKEN=...
ADMIN_IDS=...
REMNAWAVE_URL=...
REMNAWAVE_API_TOKEN=...
```

При необходимости добавьте блок `CABINET_*` и нужные платёжные провайдеры — все параметры описаны в [`.env.example`](.env.example).

### 2. Запуск

```bash
docker compose up -d --build
```

### 3. Проверка

```bash
docker compose ps

curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/health
# ожидается 200, 401 или 403

docker compose logs bot --since 2m | tail -30
```

Дальше — сборка и прокси фронтенда: [инструкция в cabinet](https://github.com/dabroivanov-ship-it/cabinet#установка).

---

## 🔄 Обновление

```bash
cd /root/remnawave-bro-bot
git pull origin main
docker compose up -d --build bot
```

> Миграции БД применяются автоматически при старте контейнера.

---

## 🧰 Полезные команды

| Команда | Что делает |
| :--- | :--- |
| `docker compose ps` | Статус контейнеров |
| `docker compose logs bot -f --tail 100` | Логи бота в реальном времени |
| `docker compose restart bot` | Перезапуск только бота |
| `docker compose down && docker compose up -d` | Полный перезапуск стека |

---

## ⚙️ Переменные окружения (кабинет)

| Переменная | Описание |
| :--- | :--- |
| `CABINET_ENABLED` | Включить Cabinet API |
| `CABINET_URL` | Публичный URL кабинета (`https://example.com`) |
| `CABINET_JWT_SECRET` | Секрет JWT (`openssl rand -hex 32`) |
| `CABINET_ALLOWED_ORIGINS` | CORS — домен кабинета |

Полный список — в [`.env.example`](.env.example).

---

## 💬 Сообщество

- **Telegram-группа:** [@broremnawave](https://t.me/broremnawave)
- **Тестовый сайт:** [vpnbro.pro](https://vpnbro.pro)

<p align="center">
  <sub>VPN BRO · Интернет без границ</sub>
</p>
