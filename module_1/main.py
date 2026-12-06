"""Консольный интерфейс симуляции умного дома.

Вся работа с клавиатурой и выводом — в term.Terminal; здесь только команды.
Единственный источник правды об устройствах и комнатах — экземпляр F.
"""
from devises import *   # noqa: F403 — Devices / Rooms / States / Verbs / F / Caffes / coffe
import datetime
import random
import threading
import time

from term import COLORS, Terminal
import nlu

# Регистрируем комнаты дома
appart = F()
appart.reg_room('Kitchen', Rooms.KITCHEN)
appart.reg_room('Living', Rooms.LIVING)
appart.reg_room('Bedroom', Rooms.BEDROOM)
appart.reg_room('Street', Rooms.STREET)
appart.reg_room('Hall', Rooms.HALLWAY)
appart.reg_room('Bathroom', Rooms.BATHROOM)

# Устройства создаются сразу в F; локальных копий больше нет
appart.create('led', 'led1', 'Living', States.ON)
appart.create('window', 'window1', 'Living')
appart.create('door', 'door1', 'Living')
appart.create('rgb_led', 'rgb1', 'Kitchen')
appart.create('coffee', 'coffee1', 'Kitchen')
appart.create('kettle', 'kettle1', 'Kitchen')  # чайник — на кухне, рядом с кофемашиной
appart.create('dishwasher', 'dish1', 'Kitchen')
appart.create('washer', 'wash1', 'Bathroom')
appart.create('temp_sensor', 'ts1', 'Street')
# В разных комнатах имена могут совпадать — это разные устройства
appart.create('coffee', 'coffee1', 'Living')
appart.create('kettle', 'kettle1', 'Living')

# Счётчики ресурсов + виртуальные часы для суточного учёта
for key, name in (('electric_meter', 'em'), ('gas_meter', 'gm'), ('water_meter', 'wm')):
  appart.create(key, name, 'Hall')
clock = VClock(datetime.datetime(2026, 1, 1, 0, 0), speed=360)
appart.set_clock(clock)
appart.create('boiler', 'boiler1', 'Hall')  # остывание видно в логах

dbg = 0
LANG = 'ru'   # язык интерфейса: ru / en


def tr(ru: str, en: str) -> str:
  """Локализовать строку по текущему языку интерфейса."""
  return ru if LANG == 'ru' else en
_GROUPS = ('help', 'ttl', 'color', 'addroom', 'delroom', 'create', 'move',
           'delete', 'coffee', 'rgb', 'setpower', 'setvolume', 'meters',
           'show', 'status', 'dbg', 'exit', 'on', 'off')
TTL: dict[str, float] = {g: 5.0 for g in _GROUPS}   # время жизни, секунды
TTL.update({'help': 30.0, 'show': 30.0, 'status': 30.0,
            'info': 5.0, 'error': 5.0, 'default': 5.0})
COLOR: dict[str, COLORS] = {g: COLORS.Green for g in _GROUPS}  # цвет вывода
COLOR.update({'help': COLORS.Light_Cyan, 'show': COLORS.White,
              'status': COLORS.White, 'ttl': COLORS.Light_Cyan,
              'color': COLORS.Light_Cyan, 'meters': COLORS.White,
              'info': COLORS.Green, 'error': COLORS.Red, 'default': COLORS.White})
# Допустимые числа слов в команде; заполняется @command вместе с реестром.
ARITY: dict[str, frozenset[int]] = {}

# Реестр команд: имя → функция (parts, term) -> bool (False = выход).
COMMANDS: dict = {}


def command(name: str, *lengths: int):
  """Зарегистрировать команду и допустимые длины (1 или несколько чисел)."""
  def decorator(fn):
    COMMANDS[name] = fn
    ARITY[name] = frozenset(lengths)
    return fn
  return decorator


def ttl_for(key: str) -> float:
  """Текущее время жизни для группы команд."""
  return TTL.get(key, TTL['default'])


def color_for(key: str) -> COLORS:
  """Текущий ANSI-цвет для группы команд."""
  return COLOR.get(key, COLOR['default'])


def _columns(items: list[str], count: int = 3) -> list[str]:
  """Сжать список в строки по count колонок через табуляцию."""
  return ['\t'.join(items[i:i + count]) for i in range(0, len(items), count)]


def ttl_lines() -> list[str]:
  """Список TTL: построчно для help, тремя колонками для ttl."""
  names = _GROUPS + ('info', 'error', 'default')
  return [f'{name} : {TTL[name]:g}s' for name in names]


def ttl_columns() -> list[str]:
  names = _GROUPS + ('info', 'error', 'default')
  return _columns([f'{name} : {TTL[name]:g}s' for name in names])


def color_lines() -> list[str]:
  """Список цветов: построчно для help, тремя колонками для color."""
  names = _GROUPS + ('info', 'error', 'default')
  return [f'{name} : {COLOR[name].name}' for name in names]


def color_columns() -> list[str]:
  names = _GROUPS + ('info', 'error', 'default')
  return _columns([f'{name} : {_paint(COLOR[name].name, COLOR[name])}'
                   for name in names])


def ansi_lines() -> list[str]:
  """Текстовая матрица 4×4 для help color."""
  names = [c.name for c in sorted(COLORS, key=int)]
  cell = max(len(n) for n in names) + 4
  lines = []
  for row in range(4):
    cells = []
    for col in range(4):
      i = row * 4 + col
      cells.append(f'{i:2d} {names[i]:<{cell - 4}}')
    lines.append(' '.join(cells))
  return lines


def _paint(text: str, color: COLORS) -> str:
  """Окрасить часть строки, не меняя цвет остальной."""
  from term import _ansi
  return f'\033[{_ansi(color)}m{text}\033[0m'


def ansi_lines_colored() -> list[str]:
  """Матрица: каждая ячейка '1 Blue' своего цвета."""
  names = [c.name for c in sorted(COLORS, key=int)]
  cell = max(len(n) for n in names) + 4
  lines = []
  for row in range(4):
    cells = []
    for col in range(4):
      i = row * 4 + col
      cells.append(_paint(f'{i:2d} {names[i]:<{cell - 4}}', COLORS(i)))
    lines.append('  '.join(cells))
  return lines


def color_lines_colored() -> list[str]:
  """Список групп: имя — цвет рамки, значение — свой цвет."""
  names = _GROUPS + ('info', 'error', 'default')
  return [f'{name} : {_paint(COLOR[name].name, COLOR[name])}' for name in names]


def _devices_line(room: str) -> str:
  """Строка справки: комната и имена её устройств."""
  names = appart.get_device_names(room)
  return f'  {room}: {", ".join(names) if names else "—"}'


def _coffee_machine() -> coffe | None:
  """Найти кофемашину среди устройств всех комнат."""
  for room in appart.get_rooms():
    for dev in appart.get_devices(room):
      if isinstance(dev, coffe):
        return dev
  return None


def _coffee_cost(cafe: Caffes) -> tuple[int, int, int]:
  """Расход зёрен, молока и воды на напиток — из реального меню."""
  for name, beans, milk, water in coffe.menu():
    if name == cafe.name:
      return beans, milk, water
  raise ValueError(f'Нет напитка {cafe.name} в меню')


def _parse_duration(text: str) -> datetime.timedelta:
  """2y3m4d5h6m7s: y,m(месяц),d,h,m(минуты),s; пропуск = 0.

  'm' трактуется по позиции: перед 'd' или сразу после 'y' — месяц,
  после 'h' — минуты; одиночное 'm' — минуты.
  """
  import re
  text = text.strip().lower().replace(' ', '')
  if not text:
    raise ValueError('Пустая длительность')
  raw = re.findall(r'(\d+)([ymdhs])', text)
  if not raw or ''.join(f'{n}{u}' for n, u in raw) != text:
    raise ValueError(f'Не понял длительность: {text}')

  order = {'y': 0, 'mo': 1, 'd': 2, 'h': 3, 'mi': 4, 's': 5}
  prev = -1
  parts: dict[str, int] = {}
  for idx, (num, unit) in enumerate(raw):
    if unit == 'm':
      before = raw[idx - 1][1] if idx else ''
      after = raw[idx + 1][1] if idx + 1 < len(raw) else ''
      unit = 'mo' if before == 'y' or after == 'd' else 'mi'
    if order[unit] <= prev:
      raise ValueError('Единицы должны идти от большой к меньшей')
    prev = order[unit]
    parts[unit] = int(num)

  # Год ≈ 365 дней, месяц ≈ 30 дней
  days = parts.get('d', 0) + 365 * parts.get('y', 0) + 30 * parts.get('mo', 0)
  return datetime.timedelta(days=days, hours=parts.get('h', 0),
                            minutes=parts.get('mi', 0), seconds=parts.get('s', 0))


def _parse_clock_time(text: str) -> datetime.time:
  """H:MM или H:MM:SS."""
  import re
  m = re.fullmatch(r'(\d{1,2}):(\d{2})(?::(\d{2}))?', text.strip())
  if not m:
    raise ValueError(f'Не понял время: {text}')
  h, minute = int(m.group(1)), int(m.group(2))
  second = int(m.group(3) or 0)
  if h > 23 or minute > 59 or second > 59:
    raise ValueError('Время вне диапазона')
  return datetime.time(h, minute, second)


def _parse_clock_date(text: str) -> datetime.date:
  """DD.MM.YY или DD.MM.YYYY."""
  import re
  m = re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})', text.strip())
  if not m:
    raise ValueError(f'Не понял дату: {text}')
  day, month = int(m.group(1)), int(m.group(2))
  year = int(m.group(3))
  if len(m.group(3)) == 2:
    year += 2000
  return datetime.date(year, month, day)


def _parse_led_color(text: str) -> Value:
  """Цвет для rgb: имя RGBColor, 0xRGB/0xRRGGBB, 0b0110 или r,g,b."""
  value = text.strip()
  for name, member in RGBColor.__members__.items():
    if name.lower() == value.lower():
      return member
  if value.lower().startswith('0x'):
    return int(value, 16)
  elif value.lower().startswith('0b'):
    return RGBColor(int(value, 2))
  elif ',' in value:
    parts = [int(p.strip()) for p in value.split(',')]
    if len(parts) != 3:
      raise ValueError('Нужно три числа: r,g,b')
    return tuple(parts)
  else:
    raise ValueError(f'Не понял цвет: {text}')


def _help_text(topic: str) -> str | None:
  """Справка по теме строится из текущего состояния дома."""
  match topic:
    case 'help':
      return 'help [команда] — список команд или справка по команде'
    case 'ttl':
      return 'ttl — показать время жизни; ttl <имя> <секунды> — изменить\n' + '\n'.join(ttl_lines())
    case 'color':
      return ('color — показать цвета вывода; color <группа> <COLORS> — изменить\n'
              '\n'.join(color_lines()) + '\nANSI:\n' + '\n'.join(ansi_lines()))
    case 'rgb':
      return ('rgb <комната> <имя> <цвет> — задать цвет светодиода.\n'
              'Цвет: имя RGBColor, 0xRGB, 0xRRGGBB, 0b0110 или r,g,b')
    case 'addroom':
      return ('addroom <имя> <тип> — добавить комнату.\n'
              'Типы: ' + ', '.join(Rooms.get_values()) + '\n'
              'Комнаты: ' + ', '.join(appart.get_rooms()))
    case 'delroom':
      return ('delroom <имя> — удалить пустую комнату.\n'
              'Комнаты: ' + '\n'.join('  ' + r for r in appart.get_rooms()))
    case 'create':
      return ('create <тип> <имя> <комната> — создать устройство.\n'
              'Типы: ' + ', '.join(F.get_keys()) + '\n'
              'Комнаты: ' + ', '.join(appart.get_rooms()))
    case 'move':
      return '\n'.join(['move <комната> <имя> <новая> [новое_имя] — перенести устройство',
                        'Комнаты и устройства:'] + [_devices_line(r) for r in appart.get_rooms()])
    case 'delete':
      return '\n'.join(['delete <комната> <имя> — удалить устройство',
                        'Комнаты и устройства:'] + [_devices_line(r) for r in appart.get_rooms()])
    case 'coffee':
      lines = ['coffee <напиток> — сварить кофе; без напитка показывается эта справка.',
               'Расход на чашку:']
      lines += [f'  {name:<18} зерна: {beans}, молоко: {milk} мл, вода: {water} мл'
                for name, beans, milk, water in coffe.menu()]
      machine = _coffee_machine()
      if machine is not None:
        beans, milk, water = machine.ingredients
        lines.append(f'Остатки: зерна: {beans}, молоко: {milk} мл, вода: {water} мл')
      lines += ['', coffe.device_help()]   # и подробности самого устройства
      return '\n'.join(lines)
    case 'rgb_led':
      lines = ['rgb_led — 16 битовых цветов; rgb <комната> <имя> <цвет>',
               'Палитра:']
      for name, member in RGBColor.__members__.items():
        if len(name) == 1:            # битовые алиасы B/G/R/A не показываем
          continue
        r, g, b = rgb_from_flag(member)
        lines.append(f'  {name:<14} {r:3d}, {g:3d}, {b:3d}')
      lines += ['', rgb_led.device_help()]
      return '\n'.join(lines)
    case 'setpower':
      return 'setpower <комната> <имя> <ватты> — задать мощность (чайник и др.)'
    case 'setvolume':
      return 'setvolume <комната> <имя> <литры> — задать объём воды'
    case 'meters':
      return 'meters — показать счётчики (день/всего)'
    case 'show':
      return 'show — показать комнаты и устройства (псевдотаблица)'
    case 'status':
      return 'status — показать устройства без колонок комната/тип (упрощённый show)'
    case 'on':
      return 'on <комната> <имя> — включить устройство'
    case 'off':
      return 'off <комната> <имя> — выключить устройство'
    case 'dbg':
      return ('dbg logs — включить/выключить фоновые логи\n'
              'dbg set_time H:MM[:SS] — установить время\n'
              'dbg set_date DD.MM.YY — установить дату\n'
              'dbg shift_time 2h3m — сдвинуть время')
    case 'exit':
      return 'exit — выйти из терминала'
    case _ if topic in F.get_keys():
      return F.device_class(topic).device_help()
    case _:
      return None


def emit_help(term: Terminal, topic: str | None) -> None:
  """Закреплённая справка в рамке того же цвета; заменяет прежнюю."""
  term.clear_pinned()
  if topic is None:
    lines = [tr('Команды: ', 'Commands: ') + ', '.join(HELP_TOPICS),
             tr('help <команда> — подробности', 'help <command> — details'),
             tr('Синонимы (RU/EN):', 'Synonyms (RU/EN):')]
    syn = [f'{c}={ru}' for c, ru, _ in nlu.SYNONYMS]
    lines += ['\t'.join(syn[i:i + 3]) for i in range(0, len(syn), 3)]
    color = color_for('help')
  else:
    text = _help_text(topic)
    lines = (text or f'Нет справки по "{topic}"').splitlines()
    color = color_for('help') if text else color_for('error')
    if text is None:
      term.fail()
  term.frame(lines, color, ttl=ttl_for('help'), pin=True)


class Capture:
  """Собирает строки команды, чтобы нарисовать их одной рамкой."""

  def __init__(self, term: Terminal, command: str) -> None:
    self.term = term
    self.lines: list[str] = [f'ввод: {command}']
    self.pin = False
    self.ttl: float | None = None
    self.color = COLORS.White
    self.failed = False

  def write(self, text: str, color: COLORS = COLORS.White,
            ttl: float | None = None, pin: bool = False) -> None:
    self.lines.append(text)
    if pin:
      self.pin, self.ttl, self.color = True, ttl, color

  def fail(self) -> None:
    """Явно пометить команду как ошибочную (не по цвету!)."""
    self.failed = True

  def clear_pinned(self) -> None:
    self.term.clear_pinned()

  def frame(self, lines: list[str], color: COLORS = COLORS.White,
            ttl: float | None = None, pin: bool = False) -> None:
    for line in lines:
      self.write(line, color, ttl, pin)

  def write_segments(self, segments: list[tuple[str, COLORS]],
                     color: COLORS = COLORS.White,
                     ttl: float | None = None, pin: bool = False) -> None:
    """Собрать строку из сегментов с разными цветами."""
    self.lines.append(''.join(text for text, _ in segments))

  def __getattr__(self, name: str):
    return getattr(self.term, name)


# --- Обработчики команд (регистрируются декоратором @command) ---

@command('exit', 1)
def cmd_exit(parts: list[str], term: Terminal) -> bool:
  return False

@command('ru', 1)
def cmd_ru(parts: list[str], term: Terminal) -> bool:
  global LANG
  LANG = 'ru'
  term.write(tr('Язык: русский', 'Language: Russian'), COLORS.Light_Cyan)
  return True

@command('en', 1)
def cmd_en(parts: list[str], term: Terminal) -> bool:
  global LANG
  LANG = 'en'
  term.write(tr('Язык: английский', 'Language: English'), COLORS.Light_Cyan)
  return True


# --- Пошаговые диалоги для команд без аргументов ---
DIALOG_COMMANDS = {'coffee', 'addroom', 'delroom', 'create', 'move', 'delete'}


def coffee_menu_lines() -> list[str]:
  lines = [tr('какой кофе хотите?', 'which coffee do you want?')]
  for name, beans, milk, water in coffe.menu():
    lines.append(f'{name.lower()} — {beans} {tr("порция зерна", "bean(s)")}, '
                 f'{milk} мл {tr("молока", "milk")}, {water} мл {tr("воды", "water")}')
  return lines


def _room_display(text: str) -> str:
  """«кухня 2» → «Kitchen 2» по синонимам комнат."""
  value = text.strip().lower()
  for alias, kind in nlu.ROOM_ALIASES.items():
    if value.startswith(alias):
      tail = value[len(alias):].strip().replace(' ', '')
      return (kind.title() + tail).title()
  return text.title()


def start_dialog(kind: str, term: Terminal) -> dict:
  """Начать диалог; вернуть состояние с вопросами."""
  state = {'kind': kind, 'step': 0, 'data': []}
  if kind == 'coffee':
    for line in coffee_menu_lines():
      term.write(line, color_for('coffee'))
  elif kind == 'addroom':
    term.write(tr('введите тип комнаты: кухня, гостиная, спальня, ванная, улица, холл',
                  'enter room type: kitchen, living, bedroom, bathroom, street, hallway'),
               COLORS.Light_Cyan)
  elif kind == 'delroom':
    term.write(tr('введите название комнаты', 'enter room name'), COLORS.Light_Cyan)
  elif kind == 'create':
    term.write(tr('введите тип устройства: лампа, чайник, розетка, ...',
                  'enter device type: led, kettle, socket, ...'), COLORS.Light_Cyan)
  else:
    term.write(tr('введите комнату', 'enter room'), COLORS.Light_Cyan)
  return state


def feed_dialog(answer: str, state: dict, term: Terminal) -> str | None:
  """Обработать ответ; вернуть готовую команду или None, чтобы спросить дальше."""
  value = answer.strip().lower()
  kind, step, data = state['kind'], state['step'], state['data']
  color = COLORS.Light_Cyan

  if kind == 'coffee':
    cafe = nlu.CAFFE_ALIASES.get(value) or nlu.CAFFE_NAMES.get(value)
    if cafe is None:
      term.write(tr('нет такого напитка', 'no such drink'), COLORS.Red)
      for line in coffee_menu_lines():
        term.write(line, color_for('coffee'))
      return None
    term.write(tr('готово!', 'done!'), COLORS.Green)
    return f'coffee {cafe}'

  if kind == 'delroom':
    return f'delroom {_room_display(value)}'

  if kind == 'addroom':
    if step == 0:
      room_type = nlu.ROOM_ALIASES.get(value) or nlu.ROOM_NAMES.get(value)
      if room_type is None:
        term.write(tr('не понял тип комнаты', 'unknown room type'), COLORS.Red)
        return None
      data.append(room_type)
      state['step'] = 1
      term.write(tr('введите название', 'enter name'), color)
      return None
    return f'addroom {_room_display(value)} {data[0]}'

  if kind == 'create':
    dev = nlu.DEVICE_ALIASES.get(value, value)
    if step == 0:
      data.append(dev)
      state['step'] = 1
      term.write(tr('введите имя устройства', 'enter device name'), color)
      return None
    if step == 1:
      data.append(value)
      state['step'] = 2
      term.write(tr('введите комнату', 'enter room'), color)
      return None
    room = nlu.ROOM_ALIASES.get(value) or nlu.ROOM_NAMES.get(value)
    return f'create {data[0]} {data[1]} {(room or value).title()}'

  # move / create: комната; delete: комната, затем имя
  if step == 0:
    room = nlu.ROOM_ALIASES.get(value) or nlu.ROOM_NAMES.get(value)
    data.append(room.title() if room else value.title())
    state['step'] = 1
    term.write(tr('введите имя устройства', 'enter device name'), color)
    return None
  if step == 1:
    data.append(value)
    if kind == 'delete':
      return f'delete {data[0]} {data[1]}'
    state['step'] = 2
    term.write(tr('введите новую комнату', 'enter new room'), color)
    return None
  new_room = nlu.ROOM_ALIASES.get(value) or nlu.ROOM_NAMES.get(value)
  return f'move {data[0]} {data[1]} {(new_room or value).title()}'

@command('help', 1, 2)
def cmd_help(parts: list[str], term: Terminal) -> bool:
  emit_help(term, parts[1] if len(parts) == 2 else None)
  return True

@command('show', 1)
def cmd_show(parts: list[str], term: Terminal) -> bool:
  for line in appart.render(detail=True):
    term.write(line, color_for('show'), ttl=ttl_for('show'), pin=True)
  return True

@command('status', 1)
def cmd_status(parts: list[str], term: Terminal) -> bool:
  for line in appart.render(detail=False):
    term.write(line, color_for('status'), ttl=ttl_for('status'), pin=True)
  return True

@command('ttl', *range(1, 13))
def cmd_ttl(parts: list[str], term: Terminal) -> bool:
  if len(parts) == 1:
    for line in ttl_columns():
      term.write(line, color_for('ttl'), ttl=ttl_for('ttl'), pin=True)
  else:
    raw = parts[-1].lower()
    if raw.endswith('m'):
      value = float(raw[:-1]) * 60
    elif raw.endswith('s'):
      value = float(raw[:-1])
    else:
      value = float(raw)
    if value <= 0:
      raise ValueError('TTL должен быть больше нуля')
    for name in parts[1:-1]:
      if name not in TTL:
        raise ValueError(f'Нет TTL для "{name}"')
      TTL[name] = value
    term.write(f'{", ".join(parts[1:-1])} : {value:g}s', COLORS.Green)
  return True

@command('color', *range(1, 13))
def cmd_color(parts: list[str], term: Terminal) -> bool:
  if len(parts) == 1:
    for line in color_columns() + ['ANSI:'] + ansi_lines_colored():
      term.write(line, color_for('color'), ttl=ttl_for('color'), pin=True)
  else:
    matches = [m for m in COLORS if m.name.lower() == parts[-1].lower()]
    if not matches:
      raise ValueError(f'Нет ANSI-цвета "{parts[-1]}"')
    color = matches[0]
    for name in parts[1:-1]:
      if name not in COLOR:
        raise ValueError(f'Нет цвета для группы "{name}"')
      COLOR[name] = color
    # рисуем справку в реальном терминале (Capture только собирает строки),
    # иначе новая рамка попадёт в Capture и на экран не выйдет
    emit_help(getattr(term, 'term', term), None)
    term.write(f'{", ".join(parts[1:-1])} : {color.name}', COLORS.Green)
  return True

@command('addroom', 3)
def cmd_addroom(parts: list[str], term: Terminal) -> bool:
  name = parts[1].title()
  appart.reg_room(name, Rooms[parts[2].upper()])
  term.write(f'Добавлена комната: {name}', COLORS.Green)
  return True

@command('delroom', 2)
def cmd_delroom(parts: list[str], term: Terminal) -> bool:
  appart.delete_room(parts[1])
  term.write(f'Удалена комната: {parts[1]}', COLORS.Green)
  return True

@command('setpower', 4)
def cmd_setpower(parts: list[str], term: Terminal) -> bool:
  appart.control(parts[1], parts[2], Verbs.SETPOWER, int(parts[3]))
  term.write(f'Мощность: {parts[3]} Вт', COLORS.Green)
  return True

@command('setvolume', 4)
def cmd_setvolume(parts: list[str], term: Terminal) -> bool:
  appart.control(parts[1], parts[2], Verbs.SETVOLUME, float(parts[3]))
  term.write(f'Объём: {parts[3]} л', COLORS.Green)
  return True

@command('rgb', 4)
def cmd_rgb(parts: list[str], term: Terminal) -> bool:
  color = _parse_led_color(parts[3])
  appart.control(parts[1], parts[2], Verbs.SETCOLOR, color)
  _, dev = appart._resolve_device(parts[1], parts[2])
  term.write(f'Цвет {parts[2]}: {dev._extra()}', COLORS.Green)
  return True

@command('meters', 1)
def cmd_meters(parts: list[str], term: Terminal) -> bool:
  meters = appart.meters()
  width = max((len(m.name or '') for m in meters), default=4) + 3
  for m in meters:
    term.write(f'{m.name or "":<{width}} | {m}',
               color_for('meters'), ttl=ttl_for('meters'), pin=True)
  return True

@command('dbg', 1, 2, 3)
def cmd_dbg(parts: list[str], term: Terminal) -> bool:
  global dbg
  color = color_for('dbg')
  if len(parts) == 1:
    emit_help(term, 'dbg')
  elif parts[1] == 'logs':
    dbg = not dbg
    term.write(f'Debug: {int(dbg)}', color)
  elif parts[1] in ('set_time', 'set_date', 'shift_time'):
    if len(parts) != 3:
      emit_help(term, 'dbg')
    elif parts[1] == 'set_time':
      now = clock.get_current_time()
      t = _parse_clock_time(parts[2])
      clock.set_time(now.replace(hour=t.hour, minute=t.minute,
                                 second=t.second, microsecond=0))
      term.write(f'Время: {clock}', color)
    elif parts[1] == 'set_date':
      clock.set_date(_parse_clock_date(parts[2]))
      term.write(f'Дата: {clock}', color)
    else:
      delta = _parse_duration(parts[2])
      clock.shift_time(delta)
      term.write(f'Сдвиг: {clock}', color)
  else:
    raise ValueError(f'Неизвестная подкоманда dbg: {parts[1]}')
  return True

@command('create', 4)
def cmd_create(parts: list[str], term: Terminal) -> bool:
  dev = appart.create(parts[1], parts[2], parts[3])
  term.write(f'Добавлено: {dev}', COLORS.Green)
  return True

@command('move', 4, 5)
def cmd_move(parts: list[str], term: Terminal) -> bool:
  dev = (appart.move_device(parts[1], parts[2], parts[3], parts[4])
         if len(parts) == 5 else appart.move_device(parts[1], parts[2], parts[3]))
  term.write(f'Перенесено: {dev}', COLORS.Green)
  return True

@command('delete', 3)
def cmd_delete(parts: list[str], term: Terminal) -> bool:
  dev = appart.delete_device(parts[1], parts[2])
  term.write(f'Удалено: {dev}', COLORS.Green)
  return True

@command('coffee', 2, 3, 4, 5)
def cmd_coffee(parts: list[str], term: Terminal) -> bool:
  machine = _coffee_machine()
  if machine is None:
    raise ValueError('Нет кофемашины')
  lines = []
  spent_beans = spent_milk = spent_water = 0
  for name in parts[1:]:
    cafe = Caffes[name.upper()]
    beans, milk, water = _coffee_cost(cafe)
    if not appart.control(machine.room_key, machine.name, Verbs.MAKE_COFFEE, cafe):
      continue
    spent_beans += beans
    spent_milk += milk
    spent_water += water
    clock.shift_time(datetime.timedelta(seconds=30))  # 30 с на чашку
    lines.append(f'Сделано кофе {cafe.name} — зерна: {beans}, молоко: {milk} мл, вода: {water} мл')
  machine = _coffee_machine()
  left = (f' | остатки: зерна: {machine.ingredients[0]}, '
          f'молоко: {machine.ingredients[1]} мл, вода: {machine.ingredients[2]} мл') if machine else ''
  lines.append(f'Итого: зерна: {spent_beans}, молоко: {spent_milk} мл, вода: {spent_water} мл{left}')
  for line in lines:
    term.write(line, COLORS.Green, ttl=ttl_for('coffee'), pin=True)
  return True

@command('on', 3)
def cmd_on(parts: list[str], term: Terminal) -> bool:
  appart.control(parts[1], parts[2], Verbs.ON)
  term.write(f'{parts[2]}: ON', COLORS.Green)
  return True

@command('off', 3)
def cmd_off(parts: list[str], term: Terminal) -> bool:
  appart.control(parts[1], parts[2], Verbs.OFF)
  term.write(f'{parts[2]}: OFF', COLORS.Green)
  return True

HELP_TOPICS = tuple(sorted(COMMANDS))


def _simulate(dev: Devs) -> None:
  """Поменять состояние устройства, если оно поддерживает подходящую команду."""
  if Verbs.SETBRIGHTNESS in dev.verbs:
    dev.perform(Verbs.SETBRIGHTNESS, random.randint(1, 100))
  elif Verbs.SETSPEED in dev.verbs:
    dev.perform(Verbs.SETSPEED, random.randint(1, 5))
  elif Verbs.OPEN in dev.verbs and Verbs.CLOSE in dev.verbs:
    if dev.state is States.CLOSE:
      dev.perform(Verbs.OPEN)
    else:
      dev.perform(Verbs.CLOSE)


def _log_line(term: Terminal, text: str, color: COLORS = COLORS.White) -> None:
  """Фоновая строка с микроанимацией: 30 мс между появлениями."""
  term.write(text, color)
  time.sleep(0.03)


def background_task(term: Terminal, stop_event: threading.Event) -> None:
  """Раз в 2 секунды показать все комнаты, от меньшей к большой."""
  while not stop_event.wait(2):
    appart.tick()          # учёт идёт даже при включённом dbg
    if dbg:
      continue
    try:
      rooms = sorted(appart.get_rooms(), key=lambda r: len(appart.get_devices(r)))
      for room in rooms:
        for dev in appart.get_devices(room):
          if stop_event.is_set():
            return              # не писать в stdout при остановке
          if isinstance(dev, meter):   # счётчики в фоновых логах не показываем
            continue
          _log_line(term, str(dev))
          _simulate(dev)
        _log_line(term, '')
    except (ValueError, KeyError, AttributeError, TypeError) as err:
      _log_line(term, f'[ОШИБКА] {err}', COLORS.Red)


def handle(cmd_lower: str, term: Terminal) -> bool:
  """Разобрать команду через реестр; False означает выход."""
  parts = cmd_lower.split()
  cmd = parts[0] if parts else ''
  try:
    if cmd in ARITY and len(parts) not in ARITY[cmd]:
      # Неверное число аргументов — справка команды
      emit_help(term, cmd)
      return True
    fn = COMMANDS.get(cmd)
    if fn is None:
      term.fail()
      term.write(f"Неизвестная команда: '{cmd_lower}'", COLORS.Red)
      return True
    return fn(parts, term)
  except (ValueError, KeyError, AttributeError, TypeError) as err:
    term.fail()
    term.write(f'[ОШИБКА] {err}', COLORS.Red)
    return True


def main() -> None:
  """Запустить терминал, фоновый поток и цикл команд."""
  term = Terminal()
  term.start()
  term.default_pinned = lambda: emit_help(term, None)
  appart.set_redraw(term.redraw)
  stop_event = threading.Event()
  # Не daemon: при выходе дожидаемся потока, иначе он пишет в stdout во время
  # финализации интерпретатора → Fatal Python error: _enter_buffered_busy.
  worker = threading.Thread(target=background_task, args=(term, stop_event))
  worker.start()
  try:
    term.write('=== Консольный интерфейс запущен ===', COLORS.Light_Green)
    emit_help(term, None)
    pending: dict | None = None
    while True:
      try:
        command = term.read_line()
      except KeyboardInterrupt:
        term.write('Ctrl+C — выход', COLORS.Light_Green)
        break
      if pending is not None:
        canonical = feed_dialog(command, pending, term)
        if canonical is None:
          continue
        pending = None
      else:
        canonical = nlu.to_command(command, appart)
        if canonical in DIALOG_COMMANDS:
          pending = start_dialog(canonical, term)
          continue
      cap = Capture(term, command)   # в рамке показываем то, что написал пользователь
      ok = False
      try:
        ok = handle((canonical or command).lower(), cap)   # True — выполнена, False — exit
      finally:
        words = (canonical or command).lower().split()
        cmd = words[0] if words else ''
        key = 'error' if cap.failed else (cmd if cmd in TTL else 'info')
        term.frame(cap.lines, color_for(key), ttl=ttl_for(key), pin=True)
      if ok:
        continue
      term.write('Завершение работы...', COLORS.Light_Green)
      break
  finally:
    stop_event.set()
    worker.join(timeout=5)
    term.stop()


if __name__ == '__main__':
  main()
