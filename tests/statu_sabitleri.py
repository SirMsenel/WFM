"""Sabit statü kuralları: testler ürün varsayılanı değişince bozulmasın.

Ürünün güncel varsayılanları ortak.statuler.defaults içindedir. Buradaki
kurallar, eski davranışı ölçen testlerin dayandığı sabit değerlerdir:
her grupta 30 dk yemek (4 saat ve üzeri), 0–3,5 saat 15 dk / 3,5–24 saat 30 dk mola.
"""
from ortak.statuler import defaults as product_defaults


def legacy_defaults():
    cfg=product_defaults()
    for rule in cfg['groups'].values():
        rule.update(meal_disabled=False,meal_minutes=30,meal_day_overrides=[],min_shift_hours=4,
                    break_rules=[{'min_hours':0,'max_hours':3.5,'minutes':15},{'min_hours':3.5,'max_hours':24,'minutes':30}])
    return cfg
