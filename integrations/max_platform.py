"""
Модуль для интеграции с платформой Макс.
Проверка подписок и управление пользователями.
"""
import aiohttp
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime


class MaxPlatform:
    """Клиент для работы с платформой Макс."""
    
    def __init__(self, api_key: str = None, base_url: str = "https://api.max.ru"):
        self.api_key = api_key
        self.base_url = base_url
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }
            )
        return self.session
    
    async def check_subscription(self, user_id: int, channel_id: str) -> bool:
        """
        Проверить подписку пользователя на канал в Макс.
        
        Args:
            user_id: ID пользователя в Макс
            channel_id: ID канала в Макс
            
        Returns:
            True если подписан, False если нет
        """
        try:
            session = await self._get_session()
            url = f"{self.base_url}/v1/channels/{channel_id}/members/{user_id}"
            
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("status") == "active"
                return False
        except Exception as e:
            print(f"Error checking Max subscription: {e}")
            return True  # Assume subscribed if can't check
    
    async def check_multiple_subscriptions(
        self, 
        user_id: int, 
        channel_ids: List[str]
    ) -> bool:
        """
        Проверить подписки на несколько каналов.
        
        Args:
            user_id: ID пользователя
            channel_ids: Список ID каналов
            
        Returns:
            True если подписан на все каналы
        """
        if not channel_ids:
            return True
        
        tasks = [
            self.check_subscription(user_id, channel_id)
            for channel_id in channel_ids
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception) or not result:
                return False
        
        return True
    
    async def get_user_info(self, user_id: int) -> Dict[str, Any]:
        """Получить информацию о пользователе."""
        try:
            session = await self._get_session()
            url = f"{self.base_url}/v1/users/{user_id}"
            
            async with session.get(url) as response:
                if response.status == 200:
                    return await response.json()
                return {}
        except Exception as e:
            print(f"Error getting Max user info: {e}")
            return {}
    
    async def close(self):
        """Закрыть HTTP сессию."""
        if self.session and not self.session.closed:
            await self.session.close()


# Глобальный экземпляр (инициализируется из настроек)
max_platform: Optional[MaxPlatform] = None


def init_max_platform(api_key: str = None, base_url: str = None):
    """Инициализировать клиент Макс."""
    global max_platform
    max_platform = MaxPlatform(
        api_key=api_key or "",
        base_url=base_url or "https://api.max.ru"
    )


async def check_max_subscriptions(user_id: int, channel_ids: List[str]) -> bool:
    """Проверить подписки на каналы Макс."""
    if not max_platform:
        return True  # Если Макс не настроен, считаем что подписан
    
    return await max_platform.check_multiple_subscriptions(user_id, channel_ids)


async def cleanup_max_platform():
    """Очистка ресурсов Макс."""
    global max_platform
    if max_platform:
        await max_platform.close()
