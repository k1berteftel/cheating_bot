import asyncio
import aiohttp
import logging
from typing import Literal
from cachetools import TTLCache

from config_data.config import Config, load_config
from datetime import datetime
from errors import ApiRequestError


config: Config = load_config()
BASE_URL = 'https://sexy-smm.ru/api/index.php'

cache = TTLCache(
    maxsize=1000,
    ttl=60 * 3
)
logger = logging.getLogger(__name__)


async def create_task(link: str, quantity: int) -> int:
    """
    Возвращает ID заказа типа int
    """
    logger.info(f"input params: {link}, {quantity}")
    params = {
        'r': 'v1/order/create',
        'key': config.sexysmm.api_key,
        'service': config.sexysmm.service_id,
        'link': link,
        'quantity': quantity
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(BASE_URL, params=params) as response:
            logger.info('send request')
            if response.status not in [200, 201]:
                try:
                    err_text = await response.json()
                except Exception:
                    err_text = await response.text()
                error = ApiRequestError.TEXT.format(err=err_text)
                logger.error(error)
                raise ApiRequestError
            data = await response.json()
    try:
        order_id = int(data['order'])
        if order_id <= 0:
            raise ValueError('ID заказа должен быть положительным')
    except (KeyError, TypeError, ValueError) as err:
        raise ApiRequestError('Сервис не вернул корректный ID заказа') from err
    return order_id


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