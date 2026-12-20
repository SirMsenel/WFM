"""İl merkezlerinin yaklaşık koordinatları (boylam, enlem), plaka sırasında."""
from ortak.personel_esleme import key, text

CITIES = {
    'Adana': (35.32, 37.00), 'Adıyaman': (38.28, 37.76), 'Afyonkarahisar': (30.54, 38.76),
    'Ağrı': (43.05, 39.72), 'Amasya': (35.83, 40.65), 'Ankara': (32.86, 39.93),
    'Antalya': (30.71, 36.89), 'Artvin': (41.82, 41.18), 'Aydın': (27.84, 37.85),
    'Balıkesir': (27.89, 39.65), 'Bilecik': (29.98, 40.14), 'Bingöl': (40.50, 38.88),
    'Bitlis': (42.11, 38.40), 'Bolu': (31.61, 40.74), 'Burdur': (30.29, 37.72),
    'Bursa': (29.06, 40.19), 'Çanakkale': (26.41, 40.15), 'Çankırı': (33.62, 40.60),
    'Çorum': (34.96, 40.55), 'Denizli': (29.09, 37.77), 'Diyarbakır': (40.23, 37.91),
    'Edirne': (26.56, 41.68), 'Elazığ': (39.22, 38.68), 'Erzincan': (39.49, 39.75),
    'Erzurum': (41.28, 39.90), 'Eskişehir': (30.52, 39.78), 'Gaziantep': (37.38, 37.07),
    'Giresun': (38.39, 40.92), 'Gümüşhane': (39.48, 40.46), 'Hakkâri': (43.74, 37.57),
    'Hatay': (36.16, 36.20), 'Isparta': (30.55, 37.76), 'Mersin': (34.64, 36.80),
    'İstanbul': (28.98, 41.01), 'İzmir': (27.14, 38.42), 'Kars': (43.10, 40.60),
    'Kastamonu': (33.78, 41.38), 'Kayseri': (35.49, 38.72), 'Kırklareli': (27.22, 41.73),
    'Kırşehir': (34.16, 39.15), 'Kocaeli': (29.94, 40.77), 'Konya': (32.49, 37.87),
    'Kütahya': (29.98, 39.42), 'Malatya': (38.31, 38.36), 'Manisa': (27.43, 38.61),
    'Kahramanmaraş': (36.93, 37.58), 'Mardin': (40.74, 37.31), 'Muğla': (28.36, 37.22),
    'Muş': (41.49, 38.73), 'Nevşehir': (34.71, 38.62), 'Niğde': (34.68, 37.97),
    'Ordu': (37.88, 40.98), 'Rize': (40.52, 41.03), 'Sakarya': (30.40, 40.78),
    'Samsun': (36.34, 41.28), 'Siirt': (41.94, 37.93), 'Sinop': (35.15, 42.03),
    'Sivas': (37.02, 39.75), 'Tekirdağ': (27.51, 40.98), 'Tokat': (36.55, 40.32),
    'Trabzon': (39.72, 41.00), 'Tunceli': (39.55, 39.11), 'Şanlıurfa': (38.79, 37.16),
    'Uşak': (29.41, 38.67), 'Van': (43.38, 38.50), 'Yozgat': (34.81, 39.82),
    'Zonguldak': (31.79, 41.46), 'Aksaray': (34.03, 38.37), 'Bayburt': (40.23, 40.26),
    'Karaman': (33.22, 37.18), 'Kırıkkale': (33.52, 39.85), 'Batman': (41.13, 37.88),
    'Şırnak': (42.46, 37.52), 'Bartın': (32.34, 41.63), 'Ardahan': (42.70, 41.11),
    'Iğdır': (44.04, 39.92), 'Yalova': (29.28, 40.65), 'Karabük': (32.62, 41.20),
    'Kilis': (37.12, 36.72), 'Osmaniye': (36.25, 37.07), 'Düzce': (31.16, 40.84),
}
NAMES = {key(city): city for city in CITIES}
NAMES.update(afyon='Afyonkarahisar', urfa='Şanlıurfa', maras='Kahramanmaraş',
             icel='Mersin', izmit='Kocaeli', adapazari='Sakarya', antakya='Hatay')


def city_name(value):
    return NAMES.get(key(value), text(value) or 'Belirtilmemiş')
