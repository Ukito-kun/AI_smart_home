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

# Регистрируем комнаты дома
appart = F()
appart.reg_room('Kitchen', Rooms.KITCHEN)
appart.reg_room('Living', Rooms.LIVING)
appart.reg_room('Bedroom', Rooms.BEDROOM)
appart.reg_room('Street', Rooms.STREET)
appart.reg_room('Hall', Rooms.HALLWAY)

# Устройства создаются сразу в F; локальных копий больше нет
appart.create('led', 'led1', 'Living', States.ON)
appart.create('window', 'window1', 'Living')
appart.create('door', 'door1', 'Living')
appart.create('rgb_led', 'rgb1', 'Kitchen')
appart.create('coffee', 'coffee1', 'Kitchen')
appart.create('kettle', 'kettle1', 'Kitchen')  # чайник — на кухне, рядом с кофемашиной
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
TTL: dict[str, float] = {          # время жизни закреплённых блоков, секунды
  'help': 30.0, 'show': 30.0, 'status': 30.0,
  'coffee': 5.0, 'ttl': 5.0, 'color': 5.0, 'meters': 5.0,
  'info': 5.0, 'error': 5.0, 'default': 5.0,
}
COLOR: dict[str, COLORS] = {       # цвет вывода по группам команд
  'help': COLORS.BrightCyan, 'show': COLORS.White, 'status': COLORS.White,
  'coffee': COLORS.Green, 'ttl': COLORS.BrightCyan, 'color': COLORS.BrightCyan,
  'meters': COLORS.White, 'info': COLORS.Green, 'error': COLORS.Red,
  'default': COLORS.White,
}
HELP_TOPICS = ('help', 'ttl', 'color', 'addroom', 'delroom', 'create', 'move',
               'delete', 'coffee', 'rgb', 'setpower', 'setvolume', 'meters',
               'show', 'status', 'dbg', 'exit')

# Допустимое число слов в команде: (минимум, максимум).
# Не попали в диапазон — вместо ошибки показываем help этой команды.
ARITY: dict[str, tuple[int, int]] = {
  'help': (1, 2), 'ttl': (1, 3), 'color': (1, 3),
  'addroom': (3, 3), 'delroom': (2, 2),
  'create': (4, 4), 'move': (4, 5), 'delete': (3, 3),
  'setpower': (4, 4), 'setvolume': (4, 4), 'rgb': (4, 4),
  'coffee': (2, 2), 'meters': (1, 1), 'show': (1, 1),
  'status': (1, 1), 'dbg': (1, 1), 'exit': (1, 1),
}


def ttl_for(key: str) -> float:
  """Текущее время жизни для группы команд."""
  return TTL.get(key, TTL['default'])


def color_for(key: str) -> COLORS:
  """Текущий ANSI-цвет для группы команд."""
  return COLOR.get(key, COLOR['default'])


def ttl_lines() -> list[str]:
  """Список настраиваемых TTL для help ttl / ttl."""
  names = ('help', 'show', 'status', 'coffee', 'ttl', 'color', 'meters', 'info', 'error')
  return [f'{name} : {TTL[name]:g}s' for name in names]


def color_lines() -> list[str]:
  """Список настраиваемых цветов для help color / color."""
  names = ('help', 'show', 'status', 'coffee', 'ttl', 'color', 'meters', 'info', 'error')
  return [f'{name} : {COLOR[name].name}' for name in names]


def ansi_lines() -> list[str]:
  """16 ANSI-цветов матрицей 4×4: строки — обычные/яркие, столбцы — цвета."""
  names = [c.name for c in sorted(COLORS, key=int)]
  cell = max(len(n) for n in names) + 4      # место под индекс и имя
  lines = []
  for row in range(4):
    cells = []
    for col in range(4):
      i = row * 4 + col                       # 0..3 | 4..7 | 8..11 | 12..15
      cells.append(f'{i:2d} {names[i]:<{cell - 4}}')
    lines.append(' '.join(cells))
  return lines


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


def _coffee_cost(cafe: Caffes) -> tuple[int, int]:
  """Расход зёрен и молока на напиток — из реального меню."""
  for name, beans, milk in coffe.menu():
    if name == cafe.name:
      return beans, milk
  return 0, 0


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
      lines += [f'  {name:<18} зерна: {beans}, молоко: {milk} мл'
                for name, beans, milk in coffe.menu()]
      machine = _coffee_machine()
      if machine is not None:
        beans, milk = machine.ingredients
        lines.append(f'Остатки: зерна: {beans}, молоко: {milk} мл')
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
    case 'dbg':
      return 'dbg — включить/выключить фоновые логи'
    case 'exit':
      return 'exit — выйти из терминала'
    case _ if topic in F.get_keys():
      return F._db[F._resolve_key(topic)].device_help()
    case _:
      return None


def emit_help(term: Terminal, topic: str | None) -> None:
  """Закреплённая справка в рамке того же цвета; заменяет прежнюю."""
  term.clear_pinned()
  if topic is None:
    lines = ['Команды: ' + ', '.join(HELP_TOPICS), 'help <команда> — подробности']
    color = color_for('help')
  else:
    text = _help_text(topic)
    lines = (text or f'Нет справки по "{topic}"').splitlines()
    color = color_for('help') if text else color_for('error')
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
    if color in (COLORS.Yellow, COLORS.Red):
      self.failed = True
    if pin:
      self.pin, self.ttl, self.color = True, ttl, color

  def clear_pinned(self) -> None:
    self.term.clear_pinned()

  def frame(self, lines: list[str], color: COLORS = COLORS.White,
            ttl: float | None = None, pin: bool = False) -> None:
    for line in lines:
      self.write(line, color, ttl, pin)

  def __getattr__(self, name: str):
    return getattr(self.term, name)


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


def background_task(term: Terminal) -> None:
  """Раз в 2 секунды показать все комнаты, от меньшей к большой."""
  while True:
    time.sleep(2)
    appart.tick()          # учёт идёт даже при включённом dbg
    if dbg:
      continue
    try:
      rooms = sorted(appart.get_rooms(), key=lambda r: len(appart.get_devices(r)))
      for room in rooms:
        for dev in appart.get_devices(room):
          if isinstance(dev, meter):   # счётчики в фоновых логах не показываем
            continue
          _log_line(term, str(dev))
          _simulate(dev)
        _log_line(term, '')
    except Exception as err:
      _log_line(term, f'[ОШИБКА] {err}', COLORS.Yellow)


def handle(cmd_lower: str, term: Terminal) -> bool:
  """Разобрать команду; False означает выход."""
  global dbg
  parts = cmd_lower.split()
  try:
    match parts:
      case ['exit']:
        return False
      case ['help']:
        emit_help(term, None)
      case ['help', topic]:
        emit_help(term, topic)
      case ['show']:
        for line in appart.render(detail=True):
          term.write(line, color_for('show'), ttl=ttl_for('show'), pin=True)
      case ['status']:
        for line in appart.render(detail=False):
          term.write(line, color_for('status'), ttl=ttl_for('status'), pin=True)
      case ['ttl']:
        for line in ttl_lines():
          term.write(line, color_for('ttl'), ttl=ttl_for('ttl'), pin=True)
      case ['color']:
        for line in color_lines() + ['ANSI:'] + ansi_lines():
          term.write(line, color_for('color'), ttl=ttl_for('color'), pin=True)
      case ['color', name, color_name]:
        if name not in COLOR:
          raise ValueError(f'Нет цвета для группы "{name}"')
        matches = [m for m in COLORS if m.name.lower() == color_name.lower()]
        if not matches:
          raise ValueError(f'Нет ANSI-цвета "{color_name}"')
        color = matches[0]
        COLOR[name] = color
        term.write(f'{name} : {color.name}', COLORS.Green)
      case ['ttl', name, seconds]:
        if name not in TTL:
          raise ValueError(f'Нет TTL для "{name}"')
        value = float(seconds)
        if value <= 0:
          raise ValueError('TTL должен быть больше нуля')
        TTL[name] = value
        term.write(f'{name} : {value:g}s', COLORS.Green)
      case ['addroom', name, kind]:
        appart.reg_room(name.title(), Rooms[kind.upper()])
        term.write(f'Добавлена комната: {name.title()}', COLORS.Green)
      case ['delroom', room]:
        appart.delete_room(room)
        term.write(f'Удалена комната: {room}', COLORS.Green)
      case ['setpower', room, name, watts]:
        appart.control(room, name, Verbs.SETPOWER, int(watts))
        term.write(f'Мощность: {watts} Вт', COLORS.Green)
      case ['setvolume', room, name, liters]:
        appart.control(room, name, Verbs.SETVOLUME, float(liters))
        term.write(f'Объём: {liters} л', COLORS.Green)
      case ['rgb', room, name, value]:
        color = _parse_led_color(value)
        appart.control(room, name, Verbs.SETCOLOR, color)
        _, dev = appart._resolve_device(room, name)
        term.write(f'Цвет {name}: {dev._extra()}', COLORS.Green)
      case ['meters']:
        meters = appart.meters()
        width = max((len(m.name or '') for m in meters), default=4) + 3
        for m in meters:
          term.write(f'{m.name or "":<{width}} | {m}',
                     color_for('meters'), ttl=ttl_for('meters'), pin=True)
      case ['dbg']:
        dbg = not dbg
        term.write(f'Debug: {int(dbg)}', COLORS.BrightCyan)
      case ['create', key, name, room]:
        dev = appart.create(key, name, room)
        term.write(f'Добавлено: {dev}', COLORS.Green)
      case ['move', room, name, new_room, new_name]:
        dev = appart.move_device(room, name, new_room, new_name)
        term.write(f'Перенесено: {dev}', COLORS.Green)
      case ['move', room, name, new_room]:
        dev = appart.move_device(room, name, new_room)
        term.write(f'Перенесено: {dev}', COLORS.Green)
      case ['delete', room, name]:
        dev = appart.delete_device(room, name)
        term.write(f'Удалено: {dev}', COLORS.Green)
      case ['coffee', cafe_name]:
        cafe = Caffes[cafe_name.upper()]
        machine = _coffee_machine()
        if machine is None:
          raise ValueError('Нет кофемашины')
        if appart.control(machine.room_key, machine.name, Verbs.MAKE_COFFEE, cafe):
          beans, milk = _coffee_cost(cafe)
          machine = _coffee_machine()
          left = f' | остатки: зерна: {machine.ingredients[0]}, молоко: {machine.ingredients[1]} мл' if machine else ''
          term.write(f'Сделано кофе {cafe.name} — зерна: {beans}, молоко: {milk} мл{left}',
                     COLORS.Green, ttl=ttl_for('coffee'), pin=True)
      case [cmd, *_] if cmd in ARITY and not (ARITY[cmd][0] <= len(parts) <= ARITY[cmd][1]):
        # Недостаточно (или слишком много) аргументов — показываем справку команды
        emit_help(term, cmd)
      case _:
        term.write(f"Неизвестная команда: '{cmd_lower}'", COLORS.Yellow)
  except (ValueError, KeyError, AttributeError, TypeError) as err:
    term.write(f'[ОШИБКА] {err}', COLORS.Yellow)
  return True


def main() -> None:
  """Запустить терминал, фоновый поток и цикл команд."""
  term = Terminal()
  term.start()
  term.default_pinned = lambda: emit_help(term, None)
  threading.Thread(target=background_task, args=(term,), daemon=True).start()
  try:
    term.write('=== Консольный интерфейс запущен ===', COLORS.BrightGreen)
    emit_help(term, None)
    while True:
      try:
        command = term.read_line()
      except KeyboardInterrupt:
        term.write('Ctrl+C — выход', COLORS.Yellow)
        break
      cap = Capture(term, command)
      ok = False
      try:
        ok = handle(command.lower(), cap)   # True — команда выполнена, False — exit
      finally:
        words = command.lower().split()
        cmd = words[0] if words else ''
        key = 'error' if cap.failed else (cmd if cmd in TTL else 'info')
        term.frame(cap.lines, color_for(key), ttl=ttl_for(key), pin=True)
      if ok:
        continue
      term.write('Завершение работы...', COLORS.Yellow)
      break
  finally:
    term.stop()


if __name__ == '__main__':
  main()
