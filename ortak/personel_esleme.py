"""Kaynak çalışma türü, mesai grubu ve çağrı dili birbirinden bağımsızdır."""
import unicodedata

WORK_LABELS = {'fulltime': 'Full Time', 'akademi': 'Akademi', 'dis_kaynak': 'Dış kaynak'}
LANG_LABELS = {'tr': 'Türkçe', 'en': 'İngilizce', 'ar': 'Arapça',
               'outbound': 'Dış Arama', 'training': 'Eğitim', 'other': 'Diğer'}
SOURCE_TYPES = ('work_type_name', 'calisma_turu', 'Çalışma Türü', 'Çalışma Türü Adı', 'source_work_type')
OUTSOURCE_MANAGER = 'Halil İbrahim Şahin'


def text(value):
    value = str(value).strip() if value is not None else ''
    return '' if value.lower() in ('nan', '<na>', 'nat') else value


def key(value):
    letters = unicodedata.normalize('NFD', text(value).casefold().replace('ı', 'i'))
    return ''.join(c for c in letters if c.isalnum())


LANG_CODES = {key(label): code for code, label in LANG_LABELS.items()}
LANG_CODES.update({code: code for code in LANG_LABELS})


def work_group(name, current):
    if not text(name):
        return current
    return {'chronos': 'fulltime', 'akademi': 'akademi'}.get(key(name), 'dis_kaynak')


def staff_record(raw):
    """Eski kaynaklarda work_type grup kodu, bazı listelerde doğrudan tür adıdır."""
    row = dict(raw)
    if row.get('position', 'agent') != 'agent':
        return row
    name = next((text(row[k]) for k in SOURCE_TYPES if text(row.get(k))), '')
    current = text(row.get('work_type'))
    if current and current not in WORK_LABELS:
        name = name or current
    if name:
        row['work_type_name'] = name
    group = work_group(name, current)
    if group:
        row['work_type'] = group
    # Yöneticiye ait ekip erişimi kaynak organizasyona bağlı kalır.
    if group == 'dis_kaynak':
        row.setdefault('access_manager', row.get('manager'))
        row['manager'] = OUTSOURCE_MANAGER
    lang = text(row.get('language')) or text(row.get('Çağrı Dili'))
    if lang:
        row['language'] = LANG_CODES.get(key(lang), lang)
    return row


def work_label(row):
    group = row.get('work_type')
    return text(row.get('work_type_name')) or WORK_LABELS.get(group, group) or 'Belirtilmemiş'


MAIN_LANGUAGES = ('tr','training','outbound')


def plan_scope(languages=MAIN_LANGUAGES):
    """Ana planın ve tek dil onaylarının kapsamını bütün adımlarda koru."""
    selected = set(languages)
    return {lang:lang in selected for lang in sorted(selected | set(MAIN_LANGUAGES) | {'en','ar'})}


def language_in_scope(scope, language):
    # Eski seçimler yalnızca en/ar bayraklarını taşır. Tek dil seçiliyse yeni
    # çağrı kategorileri o dilin kapasitesine kendiliğinden katılmaz.
    if language in scope:
        return scope[language]
    return 'tr' not in scope or all(scope.values())
