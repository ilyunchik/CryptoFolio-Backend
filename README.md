# CryptoFolio API

Сервер [Android-приложения](https://github.com/ilyunchik/CryptoFolio-Android). Для запуска из каталога репозитория выполните `docker compose up --build -d`. Откройте http://localhost:8000/docs.

Без Docker используйте Python 3.12 в виртуальном окружении.

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m uvicorn main:app --no-access-log

## Проверка

- GET /health возвращает ok.
- GET /market возвращает курсы в USD и историю примерно за неделю от CoinGecko, резервный источник Kraken.
- POST /portfolio принимает JSON `{"address":"1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"}`. Пример использует публичный адрес генезис-блока Bitcoin.

Для 0x проверяются Ethereum и BNB Smart Chain, для Solana используется RPC Solana. Учитываются нативные BTC, ETH, BNB, SOL и контракты USDT/USDC из main.py, включая Binance-Peg. Цена обёрнутых монет приблизительная. Bitcoin учитывает только подтверждённые средства одного адреса. Нет NFT, стейкинга и произвольных токенов. При частичном ответе total равен null, ошибки перечислены в errors.

Нужен интернет. Публичные адреса передаются узлам сетей или Blockstream. Кэш в памяти на 45 секунд для балансов и 120 секунд для цен. Приватные ключи и seed-фразы не используются. Compose слушает только localhost. Для внешнего доступа нужны HTTPS и ограничение частоты запросов.

В Windows при установленном Python 3.12 и Android SDK можно запустить .\start.ps1 из PowerShell с одним подключённым эмулятором или телефоном. Скрипт выполняет adb reverse, готовит локальное окружение и запускает сервер вместо Docker.

Для запуска двойным щелчком в Windows используйте start.cmd. Окно сервера должно оставаться открытым во время демонстрации.
