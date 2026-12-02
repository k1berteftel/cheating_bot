from math import floor
from random import choice, uniform
from typing import Literal


morning = [29, 14, 9, 6, 5, 4, 2.5, 3, 4, 3, 3, 2, 1.5, 1, 0.75, 0.5, 0.25, 0.5, 1, 1, 1.5, 2.5, 3, 2]

evening = [28, 14, 8, 6, 5, 3, 2.5, 2, 1, 0.5, 0.75, 1, 1.75, 2, 3, 2, 2.5, 2, 3.5, 2.5, 2, 2.5, 3, 2]

MIN_FILL_VOLUME = len(morning)


def get_sub_groups(volume: int, mode: Literal['morning', 'evening']) -> list[int]:
    if volume < MIN_FILL_VOLUME:
        raise ValueError(f'Минимальный объём — {MIN_FILL_VOLUME} подписчика')

    weights = morning if mode == 'morning' else evening
    weight_total = sum(weights)
    # Общее направление не даёт случайным поправкам взаимно погаситься.
    direction = choice((-1, 1))
    adjustment = uniform(0.03, 0.045)
    estimates = [
        volume * weight / weight_total
        * (1 + direction * (adjustment + uniform(-0.005, 0.005)))
        for weight in weights
    ]
    spread = volume // 20
    target = max(MIN_FILL_VOLUME, volume - spread, min(volume + spread, round(sum(estimates))))

    # Резервируем по одному подписчику на каждый час и распределяем остаток
    # пропорционально тому, насколько расчётные объёмы превышают единицу.
    extras = [max(0.0, estimate - 1) for estimate in estimates]
    extra_total = sum(extras)
    quotas = [(target - MIN_FILL_VOLUME) * extra / extra_total for extra in extras]
    groups = [1 + floor(quota) for quota in quotas]

    # Округление по наибольшим дробным остаткам сохраняет выбранную сумму.
    remainder_order = sorted(
        range(MIN_FILL_VOLUME),
        key=lambda index: quotas[index] % 1,
        reverse=True,
    )
    for index in remainder_order[:target - sum(groups)]:
        groups[index] += 1
    return groups
