# Установка бота розыгрышей на Ubuntu

## 1. Копирование файлов

Скопируйте папку `bot` на сервер:
```bash
scp -r bot centoff@SERVER_IP:/home/centoff/
```

## 2. Настройка виртуального окружения

```bash
cd /home/centoff/bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 3. Настройка .env

Убедитесь, что файл `.env` содержит:
```
BOT_TOKEN=ваш_токен_бота
ADMIN_ID=ваш_telegram_id
DATABASE_URL=sqlite:///giveaway_bot.db
```

## 4. Автозапуск через systemd

### Установка сервиса:
```bash
sudo cp giveaway-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable giveaway-bot
sudo systemctl start giveaway-bot
```

### Управление сервисом:
```bash
# Проверить статус
sudo systemctl status giveaway-bot

# Перезапустить
sudo systemctl restart giveaway-bot

# Остановить
sudo systemctl stop giveaway-bot

# Просмотр логов
sudo journalctl -u giveaway-bot -f
```

## 5. Ручной запуск (альтернатива)

```bash
cd /home/centoff/bot
chmod +x start_bot.sh
./start_bot.sh
```

### Управление через скрипт:
```bash
# Запустить
./start_bot.sh

# Остановить
pkill -f main.py

# Просмотр логов
tail -f bot.log
```

## 6. Проверка работы

Отправьте боту команду `/start` и проверьте логи:
```bash
tail -f bot.log
```
