#!/bin/bash

# Configuration
BOT_DIR="/home/centoff/bot"
VENV_DIR="$BOT_DIR/venv"
PYTHON="$VENV_DIR/bin/python"
MAIN_SCRIPT="$BOT_DIR/main.py"
LOG_FILE="$BOT_DIR/bot.log"
PID_FILE="$BOT_DIR/bot.pid"

# Check if virtual environment exists
if [ ! -d "$VENV_DIR" ]; then
    echo "Virtual environment not found. Creating..."
    cd "$BOT_DIR"
    python3 -m venv venv
    source "$VENV_DIR/bin/activate"
    pip install -r requirements.txt
fi

# Activate virtual environment
source "$VENV_DIR/bin/activate"

# Check if bot is already running
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null; then
        echo "Bot is already running with PID $PID"
        exit 1
    else
        echo "Removing stale PID file"
        rm "$PID_FILE"
    fi
fi

# Start bot
echo "Starting bot..."
cd "$BOT_DIR"
nohup $PYTHON $MAIN_SCRIPT > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

echo "Bot started with PID $(cat $PID_FILE)"
echo "Logs: $LOG_FILE"
