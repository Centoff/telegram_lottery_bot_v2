import json
import os
from pathlib import Path
from aiogram.fsm.storage.base import BaseStorage, StorageKey

# Get the directory where this script is located
_STORAGE_DIR = Path(__file__).parent
_STORAGE_PATH = _STORAGE_DIR / "state_data.json"


class FileStorage(BaseStorage):
    """File-based FSM storage that persists data between messages."""

    def __init__(self, path: str | Path = _STORAGE_PATH):
        self.path = Path(path)
        # Ensure parent directory exists
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data = self._load()
    
    def _load(self) -> dict:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}
    
    def _save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, default=str)
    
    async def close(self):
        pass
    
    async def wait_closed(self):
        pass
    
    async def set_state(self, key, state: str | None):
        sk = self._to_sk(key)
        k = self._make_key(sk)
        if k not in self._data:
            self._data[k] = {}
        if state is None:
            self._data[k].pop("__state__", None)
        else:
            self._data[k]["__state__"] = state
        self._save()
    
    async def set_data(self, key, data: dict):
        sk = self._to_sk(key)
        k = self._make_key(sk)
        if k not in self._data:
            self._data[k] = {}
        state = self._data[k].get("__state__")
        if not data:
            # Clear all data but preserve state
            self._data[k] = {}
            if state:
                self._data[k]["__state__"] = state
        else:
            self._data[k].update(data)
            if state:
                self._data[k]["__state__"] = state
        self._save()
    
    async def get_state(self, key) -> str | None:
        sk = self._to_sk(key)
        k = self._make_key(sk)
        return self._data.get(k, {}).get("__state__")
    
    async def get_data(self, key) -> dict:
        sk = self._to_sk(key)
        k = self._make_key(sk)
        d = self._data.get(k, {})
        return {x: v for x, v in d.items() if x != "__state__"}
    
    async def clear_data(self, key):
        sk = self._to_sk(key)
        k = self._make_key(sk)
        if k in self._data:
            self._data[k] = {}
            self._save()
    
    @staticmethod
    def _to_sk(key):
        return key if isinstance(key, StorageKey) else StorageKey(
            bot_id=key.bot_id, chat_id=key.chat_id, user_id=key.user_id
        )

    @staticmethod
    def _make_key(sk: StorageKey) -> str:
        return f"{sk.bot_id}:{sk.chat_id}:{sk.user_id}"


storage = FileStorage()
