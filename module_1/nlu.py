"""Простой RU/EN NLU: свободная фраза → каноническая команда main.py.

Без внешних зависимостей: только словарь синонимов и regex-слоты.
"""
from devises import Rooms, Caffes, RGBColor

# [каноническая команда, русский синоним, описание]
SYNONYMS = [
  ['help', 'помощь', 'показывает более подробное описание команд'],
  ['show', 'покажи', 'показывает комнаты и устройства'],
  ['status', 'статус', 'показывает устройства без колонок комната/тип'],
  ['addroom', 'создать комнату', 'добавляет комнату с указанным типом'],
  ['delroom', 'удалить комнату', 'удаляет пустую комнату'],
  ['create', 'создать устройство', 'создаёт устройство в комнате'],
  ['move', 'перемести', 'переносит устройство в другую комнату'],
  ['delete', 'удали устройство', 'удаляет устройство из комнаты'],
  ['on', 'включи', 'включает устройство'],
  ['off', 'выключи', 'выключает устройство'],
  ['coffee', 'сварить кофе', 'готовит один или несколько напитков'],
  ['rgb', 'задай цвет', 'задаёт цвет RGB-светодиода'],
  ['setpower', 'задай мощность', 'устанавливает мощность устройства'],
  ['setvolume', 'задай объём', 'устанавливает объём воды'],
  ['meters', 'счётчики', 'показывает расход ресурсов'],
  ['ttl', 'время жизни', 'показывает/меняет время жизни блоков'],
  ['color', 'цвет вывода', 'показывает/меняет цвета вывода'],
  ['dbg', 'отладка', 'подкоманды logs/set_time/set_date/shift_time'],
  ['exit', 'выход', 'завершает работу'],
  ['ru', 'русский', 'переключить язык на русский'],
  ['en', 'английский', 'переключить язык на английский'],
]

# Все aliases, включая английские и сокращения
ALIASES: dict[str, tuple[str, ...]] = {
  'help': ('help', 'помощь', 'хелп', 'что умеешь'),
  'show': ('show', 'покажи', 'показать', 'список', 'list'),
  'status': ('status', 'статус', 'состояние'),
  'addroom': ('addroom', 'создать комнату', 'создай комнату', 'добавить комнату',
              'комн', 'комната', 'room', 'create room', 'add room'),
  'delroom': ('delroom', 'удалить комнату', 'удали комнату', 'delete room'),
  'create': ('create', 'создать устройство', 'создай устройство', 'add device',
             'создать', 'add'),
  'move': ('move', 'перемести', 'перенеси', 'переместить'),
  'delete': ('delete', 'удали устройство', 'удалить устройство', 'удали'),
  'on': ('on', 'включи', 'включить', 'turn on'),
  'off': ('off', 'выключи', 'выключить', 'turn off'),
  'coffee': ('coffee', 'сварить кофе', 'сварить', 'кофе', 'свари', 'brew'),
  'rgb': ('rgb', 'задай цвет', 'цвет диода', 'color led'),
  'setpower': ('setpower', 'задай мощность', 'мощность', 'set power'),
  'setvolume': ('setvolume', 'задай объём', 'объём', 'set volume'),
  'meters': ('meters', 'счётчики', 'счетчики', 'расход'),
  'ttl': ('ttl', 'время жизни'),
  'color': ('color', 'цвет вывода', 'цвета вывода', 'output color'),
  'dbg': ('dbg', 'отладка', 'debug'),
  'exit': ('exit', 'выход', 'выйти', 'quit'),
  'ru': ('ru', 'русский', 'russian'),
  'en': ('en', 'английский', 'english'),
}

ROOM_ALIASES = {
  'кухня': 'KITCHEN', 'kitchen': 'KITCHEN',
  'гостиная': 'LIVING', 'living': 'LIVING', 'зал': 'LIVING',
  'спальня': 'BEDROOM', 'bedroom': 'BEDROOM', 'спаль': 'BEDROOM',
  'ванная': 'BATHROOM', 'bathroom': 'BATHROOM',
  'улица': 'STREET', 'street': 'STREET',
  'холл': 'HALLWAY', 'hallway': 'HALLWAY', 'прихожая': 'HALLWAY',
}
DEVICE_ALIASES = {
  'лампа': 'led', 'светодиод': 'led', 'led': 'led',
  'rgb': 'rgb_led', 'цветной': 'rgb_led',
  'вентилятор': 'fan', 'fan': 'fan',
  'розетка': 'socket', 'socket': 'socket',
  'дверь': 'door', 'door': 'door',
  'окно': 'window', 'window': 'window',
  'чайник': 'kettle', 'kettle': 'kettle',
  'кофемашина': 'coffee', 'coffee': 'coffee',
  'датчик': 'temp_sensor', 'температура': 'temp_sensor',
  'плита': 'stove', 'stove': 'stove',
  'бойлер': 'boiler', 'котел': 'boiler', 'котёл': 'boiler',
  'посудомойка': 'dishwasher', 'dishwasher': 'dishwasher',
  'стиралка': 'washer', 'washer': 'washer',
}
CAFFE_ALIASES = {
  'латте': 'LATTE', 'latter': 'LATTE', 'latte': 'LATTE',
  'эспрессо': 'ESSPRESSO', 'espresso': 'ESSPRESSO',
  'американо': 'AMERICANO', 'americano': 'AMERICANO',
  'капучино': 'CAPPUCCINO', 'cappuccino': 'CAPPUCCINO',
  'мока': 'MOCHACHINO', 'mochachino': 'MOCHACHINO',
  'декаф': 'DECAF', 'decaf': 'DECAF',
}

ROOM_NAMES = {r.name.lower(): r.name for r in Rooms}
COLOR_NAMES = {c.name.lower(): c.name for c in RGBColor.__members__.values()}
CAFFE_NAMES = {c.name.lower(): c.name for c in Caffes}


def _room_type(text: str) -> str | None:
  """Тип комнаты по названию/синониму: kitchen3 → KITCHEN."""
  value = text.strip().lower()
  if value in ROOM_ALIASES:
    return ROOM_ALIASES[value]
  if value in ROOM_NAMES:
    return ROOM_NAMES[value]
  for alias, kind in ROOM_ALIASES.items():
    if value.startswith(alias):
      return kind
  return None


def _find_room(home, name: str) -> str | None:
  if home is None:
    return None
  for room in home.get_rooms():
    for existing in home.get_device_names(room):
      if existing.lower() == name.lower():
        return room
  return None


def _match_alias(text: str) -> tuple[str, str] | None:
  """Найти longest alias в начале фразы → (команда, остаток)."""
  best = None
  for command, aliases in ALIASES.items():
    for alias in aliases:
      if text == alias:
        return command, ''
      if text.startswith(alias + ' '):
        rest = text[len(alias):].strip()
        if best is None or len(alias) > best[2]:
          best = (command, rest, len(alias))
  return (best[0], best[1]) if best else None


def to_command(text: str, home=None) -> str | None:
  """Фраза (RU/EN/смешанная) → каноническая команда или None."""
  value = ' '.join(text.strip().lower().split())
  if not value:
    return None
  found = _match_alias(value)
  if found is None:
    return None
  command, rest = found
  tokens = rest.split()

  if command in ('help', 'show', 'status', 'meters', 'ttl', 'color', 'exit', 'ru', 'en'):
    return command + ((' ' + rest) if rest else '')
  if command == 'dbg':
    if not rest:
      return 'dbg'
    if rest in ('логи', 'logs'):
      return 'dbg logs'
    if rest.startswith('установи время ') or rest.startswith('set time '):
      return 'dbg set_time ' + rest.split(' ', 2)[-1]
    if rest.startswith('установи дату ') or rest.startswith('set date '):
      return 'dbg set_date ' + rest.split(' ', 2)[-1]
    if rest.startswith('сдвинь ') or rest.startswith('shift '):
      return 'dbg shift_time ' + rest.split(' ', 1)[-1]
    return 'dbg ' + rest

  if command == 'addroom':
    if not tokens:
      return 'addroom'
    name = tokens[0]
    kind = _room_type(tokens[1]) if len(tokens) > 1 else _room_type(name)
    if kind is None:
      return 'help addroom'      # просьба указать тип через справку
    return f'addroom {name} {kind}'

  if command == 'delroom':
    return f'delroom {tokens[0]}' if tokens else 'delroom'

  if command == 'create':
    if not tokens:
      return 'create'
    if len(tokens) < 3:
      return 'help create'
    dev = DEVICE_ALIASES.get(tokens[0], tokens[0])
    return f'create {dev} {tokens[1]} {tokens[2]}'

  if command in ('on', 'off', 'delete', 'rgb', 'setpower', 'setvolume', 'move'):
    if not tokens:
      return command
    name = tokens[0]
    room = _find_room(home, name)
    if room is None:
      return None               # не знаем комнату — пусть handle покажет ошибку
    if command in ('on', 'off', 'delete'):
      return f'{command} {room} {name}'
    if command == 'move':
      new_room = _room_type(tokens[-1]) or (home.get_rooms()[-1] if home else '')
      return f'move {room} {name} {new_room.title()}'
    value = tokens[1] if len(tokens) > 1 else ''
    return f'{command} {room} {name} {value}'

  if command == 'coffee':
    names = []
    for token in tokens:
      name = CAFFE_ALIASES.get(token) or CAFFE_NAMES.get(token)
      if name is None:
        return None
      names.append(name)
    return 'coffee ' + ' '.join(names) if names else 'coffee'

  return None
