import asyncio
import aiohttp
import logging
from typing import Literal
from cachetools import TTLCache

from config_data.config import Config, load_config
from datetime import datetime
from errors import ApiRequestError, RetryableOrderError, UncertainOrderError


config: Config = load_config()
BASE_URL = 'https://sexy-smm.ru/api/index.php'

cache = TTLCache(
    maxsize=1000,
    ttl=60 * 3
)
logger = logging.getLogger(__name__)


async def create_task(link: str, service: int, quantity: int) -> int:
    """
    Возвращает ID заказа типа int
    """
    params = {
        'r': 'v1/order/create',
        'key': config.sexysmm.api_key,
        'service': service,
        'link': link,
        'quantity': quantity
    }
    try:
        timeout = aiohttp.ClientTimeout(total=20, connect=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(BASE_URL, params=params, allow_redirects=False) as response:
                if response.status == 429:
                    raise RetryableOrderError('Сервис ограничил частоту запросов')
                if 400 <= response.status < 500 and response.status != 408:
                    raise ApiRequestError(f'Сервис отклонил заявку (HTTP {response.status})')
                if response.status not in (200, 201):
                    raise UncertainOrderError(f'Сервис вернул HTTP {response.status}')
                data = await response.json()
        order_id = int(data['order'])
        if order_id <= 0:
            raise ValueError('Некорректный ID заказа')
        return order_id
    except aiohttp.ClientConnectorError:
        raise RetryableOrderError('Не удалось установить соединение') from None
    except (TimeoutError, aiohttp.ClientError, KeyError, TypeError, ValueError):
        raise UncertainOrderError('Сервис не подтвердил создание заявки') from None


# print(asyncio.run(create_task('https://t.me/reacrive_testing', 10)))


async def get_account_balance() -> float:
    """
    Возвращает баланс аккаунт типа float
    """
    params = {
        'r': 'v1/user/balance',
        'key': config.sexysmm.api_key
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(BASE_URL, params=params) as response:
            if response.status not in [200, 201]:
                try:
                    err_text = await response.json()
                except Exception:
                    err_text = await response.text()
                error = ApiRequestError.TEXT.format(err=err_text)
                logger.error(error)
                raise ApiRequestError
            data = await response.json()
    return float(data.get('balance'))




#asyncio.run(get_cookies('Дополнительный'))