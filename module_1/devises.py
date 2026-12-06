"""Модель «умного дома»: устройства, комнаты, команды и виртуальные часы.

Слои:
  * перечисления (Devices, Rooms, States, Verbs, ...) — словарь типов и команд;
  * F — реестр типов, фабрика устройств и держатель комнат;
  * Devs — базовый класс устройства: защищённые поля + единый вызов perform();
  * VClock — ускоренные часы для симуляции.
"""
if True:                                      # для сворачивания. 6 строк выглядят немного громоздко
  import inspect                                            # Подписи конструкторов для device_help()
  import time, random, datetime                             # Для теста и тп
  from abc import ABC                                       # Базовый класс-маркер для Devs / OobjO
  from enum import Enum, auto, IntEnum, IntFlag, unique     # Перечисления (состояния, типы, комнаты)
  from math import cos, sin, radians, exp                   # Математические функции для симуляции погоды
  from typing import Any, Callable                          # Произвольные значения и типы-фабрики

''' Ctrl + K, Ctrl + J;  Ctrl + K, Ctrl + 0'''
def pr(state: Any) -> None:
  """Быстрый отладочный вывод значения и его типа."""
  print(state, type(state))

def crt3_8(val: int) -> int:
  """Нелинейное преобразование 8-битного канала (gamma-подобная кривая)."""
  return ((val + 1) * (val + 1) * val) >> 16

def apply_brightness(rgb: tuple[int, int, int], brightness: int) -> tuple[int, int, int]:
  """Применить яркость к цвету: crt3_8 задаёт кривую диммирования.

  Каналы rgb уже гамма-корректированы; crt3_8(brightness) даёт коэффициент
  яркости, поэтому 0 — чёрный, а 255 оставляет цвет без изменений.
  """
  duty = crt3_8(max(0, min(255, brightness))) / 255
  return tuple(int(c * duty) for c in rgb)

def HUE(hue: int, brightness: int) -> tuple[int, int, int]:
  """Разложить оттенок hue (0..255) в тройку RGB.

  brightness задаёт яркость результата через crt3_8: 0 — чёрный,
  255 — исходный цвет без затемнения.
  """
  while hue > 255:
    hue -= 255
  while hue < 0:
    hue += 255
  if hue >= 170:
    hue = (hue - 170) * 3
    r = 255 - hue
    g = 0
    b = hue
  elif hue >= 85:
    hue = (hue - 85) * 3
    r = 0
    g = hue
    b = 255 - hue
  else:
    hue = (hue - 0) * 3
    r = hue
    g = 255 - hue
    b = 0
  r = crt3_8(r)
  g = crt3_8(g)
  b = crt3_8(b)
  return apply_brightness((r, g, b), brightness)

def pogoda(t: int, r: int = 0, shift: int = 25) -> float | int:
  """Симуляция уличной температуры с помощью синусоид и косинусов.

  График можно посмотреть в любом онлайн-калькуляторе по формуле: 
  y = 1.5 * (sin(x/40) + cos(x/20) + sin(x/8)) + 25
  r — число знаков округления (0 = не округлять).
  """
  a, b = 3 / 2, 1 / 4
  temp = a * (sin(b * t / 10) + cos(b * t / 5) + sin(b * t / 2)) + shift
  return temp if not r else round(temp, r)

def light(t: int, r: int = 0, shift: int = 0) -> float | int:
  """Симуляция изменения уровня освещённости в течение времени."""
  a,b = 2.5, 3.82
  l_val = a * sin(t / b) + shift
  return l_val if not r else round(l_val, r)

def _year_text(year: int) -> str:
  """Год yy0y показываем целиком, иначе две последние цифры."""
  text = f'{year:04d}'
  return text if '0' in text[-2:] else text[-2:]


def fmt_vdate(date: 'datetime.date') -> str:
  """Короткая дата: [ 5.6.2003] — без ведущих нулей, год по _year_text."""
  return f'[{date.day:2d}.{date.month}.{_year_text(date.year)}]'


def fmt_vtime(value: datetime.datetime) -> str:
  """Время виртуальных часов: [ 5.6.2003 5:08]."""
  return f'[{value.day:2d}.{value.month}.{_year_text(value.year)} {value.hour}:{value.minute:02d}]'


def boil_time(power: float, volume: float = 1.0, dtemp: float = 75) -> float:
  """Секунды нагрева воды при мощности power (Вт), объём volume (л).

  dtemp — перепад температуры в °C (по умолчанию 25→100 = 75), ведь стартовая
  температура не всегда 25°C. Энергия = 4186 Дж/(кг·К) × объём × dtemp.
  """
  if power <= 0:
    raise ValueError('Power must be positive')
  return 4186 * volume * dtemp / power

@unique
class Months(IntEnum): 
  JAN = 1;     FEB = 2;      MARCH = 3;      APR = 4
  MAY = 5;     JUN = 6;      JUL = 7;        AUG = 8
  SEPT = 9;    OCT = 10;     NOV = 11;       DEC = 12
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

class RGBColor(IntFlag):
  """Битовый цвет: 4 бита A R G B; 16 значений (8 обычных + 8 светлых).
  B=0b0001, G=0b0010, R=0b0100, A=0b1000 (старший бит усиливает все каналы).
  """
  B = 0b0001;  G = 0b0010;  R = 0b0100;  A = 0b1000
  Black = 0
  Blue = B;  Green = G;  Cyan = G | B;  Red = R;  Magenta = R | B
  Yellow = R | G;  Grey = R | G | B;  White = A | R | G | B
  Light_Grey = A
  Light_Blue = A | B;  Light_Green = A | G;  Light_Cyan = A | G | B
  Light_Red = A | R;  Light_Magenta = A | R | B;  Light_Yellow = A | R | G
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

def rgb_from_flag(color: RGBColor) -> tuple[int, int, int]:
  """Развернуть битовый цвет в (r, g, b); каждый канал [0;3]*85 → [0;255]."""
  a = 1 if color & RGBColor.A else 0
  def chan(bit: RGBColor) -> int:
    return ((a << 1) | int(bool(color & bit))) * 85
  return (chan(RGBColor.R), chan(RGBColor.G), chan(RGBColor.B))

def rgb_color_name(rgb: tuple[int, int, int]) -> str | None:
  """Найти имя цвета по RGB; у алиасов берём самое длинное имя."""
  matches = [name for name, member in RGBColor.__members__.items()
             if rgb_from_flag(member) == tuple(rgb)]
  return max(matches, key=len) if matches else None

class Caffes(Enum):
  ESSPRESSO = auto();     DOUBLE_ESSPRESSO = auto();      AMERICANO = auto()
  RISTRETTO = auto();     CAPPUCCINO = auto();            LATTE = auto()
  FLAT_WHITE = auto();    MOCHACHINO = auto();            DECAF = auto()
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

class Devices(Enum):
  """Перечисление всех физических устройств умного дома."""
  SENSOR_TEMP = auto();   WINDOW = auto();    LED = auto()
  SOCKET = auto();        FAN = auto();       SMART_DOOR = auto()
  KOFFEE = auto();        KETTLE = auto();    RGB_LED = auto()
  BOILER = auto();        STOVE = auto();     HEATER = auto()
  WATER_BOILER = auto()
  DISHWASHER = auto();    WASHER = auto()
  ELECTRIC_METER = auto();  GAS_METER = auto();  WATER_METER = auto()
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

class Rooms(Enum):
  """Перечисление типов комнат в доме (не путать с ключами реестра комнат)."""
  LIVING = auto();        BATHROOM = auto();      BEDROOM = auto()
  KITCHEN = auto();       STREET = auto();        HALLWAY = auto()
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

class States(Enum):
  """Возможные состояния устройств."""
  NON = auto()
  CLOSE = auto();       OPEN = auto()
  OFF = auto();         ON = auto()
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

@unique
class WindowOpened(Enum):
  CLOSED = 0      # Закрыто
  MICRO_VTNT = 1  # Микропровертивание/щелевое проветривание
  TILT = 2        # Откидное проветривание - сверху открЫвается
  TURN = 3        # Нараспашку. полностью открыто.
  @classmethod
  def get_values(obj: type[Enum]) -> list[str]:
    return [i.name for i in obj]

class Verbs(Enum):
  """Команды, которые можно отправить устройству через F.control()."""
  OPEN = auto(); CLOSE = auto(); ON = auto(); OFF = auto()
  HEATING = auto(); BOILING = auto(); SETCOLOR = auto()
  SETSPEED = auto(); LOCK = auto(); UNLOCK = auto()
  SETBRIGHTNESS = auto(); MAKE_COFFEE = auto()
  SETTEMPERATURE = auto(); SETLOAD = auto()
  SETPOWER = auto(); SETVOLUME = auto()

class Resource(IntEnum):
  """Ресурс для счётчиков и тип питания/нагрева."""
  ELECTRIC = 1   # электричество, кВт·ч
  GAS = 2        # газ, м³
  WATER = 3      # вода, литры (бытовая; отопительный контур замкнут)

class HeaterMode(IntEnum):
  """Какой отопительный прибор."""
  RADIATOR = 1   # батарея
  FLOOR = 2      # тёплый пол

# Значение команды: состояние, число (яркость/скорость/температура),
# RGB-тройка, строка (PIN двери), степень открытия окна, напиток, режим/ресурс.
Value = (States | int | tuple[int, int, int] | str | WindowOpened | Caffes
         | HeaterMode | Resource | RGBColor | None)

class F:
  """Реестр устройств + фабрика + держатель комнат.

  _db/_default — общие для всех экземпляров: сюда декоратором @F.reg пишутся
  классы устройств и их состояния по умолчанию. _app — комнаты конкретного
  дома: ключ — произвольное имя ('Kitchen', 'Bedroom1'), значение — тип
  комнаты и словарь созданных устройств. Все три словаря скрыты от внешнего
  кода: читать можно только через get_keys()/get_rooms()/pr(), а менять —
  через явные методы reg_room/create/move_device/delete_device.
  """
  _db: dict[str, type[Devs]] = {}
  _default: dict[str, States] = {}
  _app: dict[str, dict[str, Any]] = {}
  _clock: Any = None       # VClock для виртуальных суток счётчиков
  _on_change: Any = None   # колбэк перерисовки при смене суток счётчика

  @classmethod
  def get_keys(cls: type[F]) -> list[str]:
    """Список зарегистрированных типов устройств."""
    return [h for h in cls._db.keys()]

  @classmethod
  def device_class(cls: type[F], key: str) -> type[Devs]:
    """Публичный доступ к классу устройства по ключу (без учёта регистра)."""
    return cls._db[cls._resolve_key(key)]

  @staticmethod
  def _check_placement(cls: type[Devs], room_type: Rooms) -> None:
    """Проверить, что устройство допустимо в комнате этого типа."""
    allowed = getattr(cls, '_allowed_rooms', None)
    if allowed is not None and room_type not in allowed:
      names = ', '.join(r.name for r in allowed)
      raise ValueError(f'{cls.__name__}: можно разместить только в: {names}')

  @classmethod
  def _resolve_key(cls, key: str) -> str:
    """Найти ключ типа устройства без учёта регистра ('LED' → 'led')."""
    for name in cls._db:
      if name.lower() == key.lower():
        return name
    raise ValueError('Wrong key')

  @classmethod
  def reg(cls: type[F], key: str, ds: States) -> Callable[[type[Devs]], type[Devs]]:
    """Зарегистрировать класс устройства под ключом key и его состояние по умолчанию."""
    def decorator(subclass: type[Devs]) -> type[Devs]:
      cls._db[key] = subclass
      cls._default[key] = ds
      return subclass
    return decorator

  def get_rooms(self) -> list[str]:
    """Имена комнат, реально добавленных в этот дом (ключи реестра)."""
    return [h for h in self._app.keys()]

  def _resolve_room(self, room: str) -> str:
    """Найти каноническое имя комнаты без учёта регистра."""
    for name in self._app:
      if name.lower() == room.lower():
        return name
    raise ValueError('Wrong room')

  def _resolve_device(self, room: str, name: str) -> tuple[str, Devs]:
    """Найти устройство в комнате без учёта регистра имени."""
    room = self._resolve_room(room)
    for key, dev in self._app[room]['lst'].items():
      if key.lower() == name.lower():
        return key, dev
    raise ValueError('Wrong device')

  def reg_room(self, room: str, room_type: Rooms) -> None:
    """Добавить комнату с уникальным именем room заданного типа."""
    if any(name.lower() == room.lower() for name in self._app):
      raise ValueError('Wrong room')
    self._app[room] = {
      'kind': room_type,
      'lst': {}
    }

  def delete_room(self, room: str) -> None:
    """Удалить пустую комнату (с устройствами сначала нужно разобраться)."""
    room = self._resolve_room(room)
    if self._app[room]['lst']:
      raise ValueError('Room is not empty')
    del self._app[room]

  def get_device_names(self, room: str) -> tuple[str, ...]:
    """Имена устройств в комнате (только чтение)."""
    room = self._resolve_room(room)
    return tuple(self._app[room]['lst'].keys())

  def get_devices(self, room: str) -> tuple[Devs, ...]:
    """Устройства комнаты в порядке добавления (только чтение)."""
    room = self._resolve_room(room)
    return tuple(self._app[room]['lst'].values())

  def render(self, detail: bool = True) -> list[str]:
    """Псевдотаблица. detail=False убирает колонки ROOM и DEVICE (status)."""
    names = [n for data in self._app.values() for n, d in data['lst'].items()
             if not isinstance(d, meter)]  # счётчики скрыты
    width = max((len(n) for n in names), default=4) + 2
    lines = [Devs.header(width, room=detail, device=detail)]
    for room, data in self._app.items():
      devices = [(n, d) for n, d in data['lst'].items()
                 if not isinstance(d, meter)]  # счётчики не показываем
      if detail:
        lines.append(room)
      for name, dev in devices:
        row = dev.line(room=detail, device=detail)
        lines.append(f'  {name + ":":^{width}} | {row}')
    return lines

  def pr(self) -> None:
    """Печатать псевдотаблицу в обычный stdout."""
    for line in self.render():
      print(line)

  def control(self, room: str, name: str, verb: Verbs, value: Value = None) -> Any:
    """Отправить команду устройству: диспетчер только находит объект и делегирует."""
    _, dev = self._resolve_device(room, name)
    return dev.perform(verb, value)

  def create(self, key: str, name: str, room: str, state: States = States.NON,
             **options: Any) -> Devs:
    """Создать устройство типа key в комнате room под именем name.

    Ключ room ('Kitchen') передаётся в конструктор как room_key и используется
    только при выводе: в таблице видно 'Kitchen' — ключ из реестра, а не член
    перечисления Rooms.KITCHEN. Сам Rooms.KITCHEN остаётся в _room и нужен
    логике устройства (например, проверке Rooms.STREET у датчика).

    **options передаются в конструктор (mode=..., source=..., boiler=...).
    boiler='b1' — имя котла: F находит объект и передаёт ссылку.
    """
    key = self._resolve_key(key)
    room = self._resolve_room(room)
    self._check_placement(self._db[key], self._app[room]['kind'])
    if any(existing.lower() == name.lower() for existing in self._app[room]['lst']):
      raise ValueError('Device already exists')

    if state is States.NON:
      state = self._default.get(key)
      if state is None:
        raise ValueError('Wrong key')

    boiler_key = options.pop('boiler', None)
    if boiler_key is not None:
      options['boiler'] = self._find_device(boiler_key, kind=boiler)  

    c = self._db.get(key)(self._app.get(room).get('kind', None), state, room_key=room, **options)
    c._set('_home', self)                      # устройство знает свой дом
    c._set('_name', name)                      # собственное имя для вывода
    c._set('_last_accounting', self._current_time())  # точка отсчёта для учёта
    self._app[room]['lst'][name] = c
    return c

  def _find_device(self, name: str, kind: type | None = None) -> Devs:
    """Найти устройство по имени во всех комнатах (регистронезависимо)."""
    for room_data in self._app.values():
      for key, dev in room_data['lst'].items():
        if key.lower() == name.lower() and (kind is None or isinstance(dev, kind)):
          return dev
    raise ValueError('Wrong device')

  def move_device(self, room: str, name: str, new_room: str,
                  new_name: str | None = None) -> Devs:
    """Перенести устройство в другую комнату, при желании переименовав его."""
    room = self._resolve_room(room)
    new_room = self._resolve_room(new_room)
    name, dev = self._resolve_device(room, name)
    self._check_placement(type(dev), self._app[new_room]['kind'])
    target_name = new_name or name
    if target_name in self._app[new_room]['lst']:
      raise ValueError('Device already exists')

    del self._app[room]['lst'][name]
    self._app[new_room]['lst'][target_name] = dev
    dev._relocate(self._app[new_room]['kind'], new_room)
    dev._set('_name', target_name)
    return dev

  def delete_device(self, room: str, name: str) -> Devs | None:
    """Удалить устройство из комнаты и вернуть его (или None, если нет)."""
    name, dev = self._resolve_device(room, name)
    room = self._resolve_room(room)
    removed = self._app[room]['lst'].pop(name, None)
    self._detach_boiler(dev)   # не оставлять висячие ссылки у нагревателей
    return removed

  def _detach_boiler(self, boiler_dev: Devs) -> None:
    """Убрать ссылку на удалённый котёл у всех нагревателей."""
    for room_data in self._app.values():
      for other in room_data['lst'].values():
        if getattr(other, '_boiler', None) is boiler_dev:
          other._set('_boiler', None)

  def set_clock(self, clock: Any) -> None:
    """Привязать VClock для учёта виртуальных суток счётчиков."""
    self._clock = clock

  def set_redraw(self, callback: Any) -> None:
    """Привязать функцию перерисовки экрана (вызывается при смене суток)."""
    self._on_change = callback

  def _current_time(self) -> datetime.datetime:
    """Виртуальное время (или реальное, если часы не привязаны)."""
    if self._clock is not None:
      return self._clock.get_current_time()
    return datetime.datetime.now()

  def tick(self) -> None:
    """Точный учёт ресурсов по прошедшему времени (вызывает фоновый поток)."""
    for room_data in self._app.values():
      for dev in room_data['lst'].values():
        dev.account()

  def _current_day(self) -> 'datetime.date':
    """Текущая дата (виртуальная, если привязаны часы)."""
    if self._clock is not None:
      return self._clock.get_current_time().date()
    return datetime.date.today()

  def consume(self, resource: Resource, amount: float) -> None:
    """Списать ресурс на первый счётчик нужного типа; без счётчика — тихо."""
    if amount <= 0:
      return
    for room_data in self._app.values():
      for dev in room_data['lst'].values():
        if isinstance(dev, meter) and dev.resource is resource:  
          old = dev.daily
          dev.add(amount, self._current_day())
          if dev.daily < old and self._on_change is not None:  # смена суток
            self._on_change()
          return

  def meters(self, resource: Resource | None = None) -> tuple[Devs, ...]:
    """Счётчики (опционально отфильтрованные по ресурсу)."""
    out = []
    for room_data in self._app.values():
      for dev in room_data['lst'].values():
        if isinstance(dev, meter) and (resource is None or dev.resource is resource):
          out.append(dev)
    return tuple(out)

'''lst = [{
  'Depiction': '1 kitchen, 1 bedroom, 1 bathroom',
  'kitchen1': {'kind': Rooms.KITCHEN,
  'lst': []
  },
  'bedroom1': {'kind': Rooms.BEDROOM,
  'lst': []
  },
  'bathroom1': {'kind': Rooms.BATHROOM,
  'lst': []
  } }]
'''

class Devs(ABC):
  """Базовый класс устройства умного дома.

  Поля хранятся с одним подчёркиванием — наследники могут менять их через
  защищённый _set(). Внешний код видит только read-only свойства и не может
  присвоить поле напрямую: __setattr__ это запрещает.
  """
  _room: Rooms        # Тип комнаты, важен для логики (например, улица)
  _room_key: str | None = None  # Имя комнаты в реестре, нужно только для вывода
  _name: str | None = None      # Имя устройства внутри комнаты
  _home: Any = None             # Ссылка на F (дом); для списания ресурсов
  _device: Devices    # Тип устройства
  _state: States      # Текущее состояние
  _verbs: frozenset[Verbs] = frozenset()  # Команды, которые понимает устройство
  _allowed_rooms: frozenset[Rooms] | None = None  # Где устройство можно разместить
  _last_accounting: Any = None  # последний момент учёта ресурса

  def account(self) -> None:
    """Точный учёт за прошедшее время; переопределяется расходующими устройствами."""
    return None

  def __setattr__(self, name: str, value: Any) -> None:
    """Запретить обычное присваивание: state и прочие поля только для чтения."""
    raise AttributeError(f'{type(self).__name__}: атрибут {name!r} только для чтения; используйте _set()')

  def _set(self, name: str, value: Any) -> None:
    """Защищённая запись для конструкторов и методов наследников."""
    object.__setattr__(self, name, value)

  def _relocate(self, room: Rooms, room_key: str) -> None:
    """Вызывается только F.move_device() при переносе устройства."""
    self._set('_room', room)
    self._set('_room_key', room_key)

  def _consume(self, resource: Resource, amount: float) -> None:
    """Списать ресурс через дом (счётчики), если дом известен."""
    if amount > 0 and self._home is not None:
      self._home.consume(resource, amount)

  def _account_elapsed(self) -> float:
    """Секунды с последнего учёта (и обновляет точку отсчёта)."""
    now = self._home._current_time() if self._home is not None else datetime.datetime.now()
    last = self._last_accounting
    if last is None:
      self._set('_last_accounting', now)
      return 0.0
    elapsed = max(0.0, (now - last).total_seconds())
    self._set('_last_accounting', now)
    return elapsed

  def perform(self, verb: Verbs, value: Value = None) -> Any:
    """Единая точка выполнения команды: проверка + вызов _do_<команда>()."""
    if verb not in self._verbs:
      raise AttributeError(f'{self._device.name}: команда {verb.name} не поддерживается')
    handler = getattr(self, f'_do_{verb.name.lower()}', None)
    if handler is None:
      raise AttributeError(f'{type(self).__name__}: нет обработчика _do_{verb.name.lower()}')
    return handler(value)

  # Свойства (геттеры) для безопасного чтения закрытых полей извне
  @property
  def state(self) -> States:
    return self._state

  @property
  def room(self) -> Rooms:
    return self._room

  @property
  def room_key(self) -> str | None:
    """Имя комнаты в реестре (например, 'Kitchen'), если оно известно."""
    return self._room_key

  @property
  def device(self) -> Devices:
    return self._device

  @property
  def name(self) -> str | None:
    """Имя устройства внутри комнаты, если известно."""
    return self._name

  @property
  def verbs(self) -> frozenset[Verbs]:
    """Команды, которые понимает устройство (для универсальной симуляции)."""
    return self._verbs

  @classmethod
  def device_help(cls) -> str:
    """Подробная справка по типу устройства из его атрибутов."""
    verbs = ', '.join(sorted(v.name for v in cls._verbs)) or '—'
    rooms = (', '.join(r.name for r in cls._allowed_rooms)
             if cls._allowed_rooms else 'все, кроме STREET')
    skip = {'self', 'room', 'state', 'room_key'}
    params = []
    for name, param in inspect.signature(cls.__init__).parameters.items():
      if name in skip:
        continue
      if param.default is inspect.Parameter.empty:
        params.append(name)
      else:
        params.append(f'{name}={param.default!r}')
    doc = (cls.__doc__ or '').strip()
    return (f'{cls.__name__} — {doc}\n'
            f'Действия: {verbs}\n'
            f'Параметры: {", ".join(params) or "—"}\n'
            f'Комнаты: {rooms}')

  @classmethod
  def header(cls, width: int = 8, room: bool = True, device: bool = True) -> str:
    """Заголовок псевдотаблицы; room/device=False убирает эти колонки."""
    cols = [f'{"NAME":^{width}}']
    if room: cols.append(f'{"ROOM":^10}')
    if device: cols.append(f'{"DEVICE":^12}')
    cols += [f'{"STATE":^10}', f'{"OTHERS":<32}']
    return '  ' + ' | '.join(cols)

  def _extra(self) -> str:
    """Дополнительная колонка таблицы; по умолчанию пустая."""
    return ''

  def line(self, room: bool = True, device: bool = True) -> str:
    """Строка таблицы; room/device=False убирает эти колонки."""
    cols = []
    if room:
      cols.append(self._room_key or getattr(self._room, 'name', str(self._room)))
      cols[-1] = f'{cols[-1]:^10}'
    if device:
      cols.append(f'{self._device.name:^12}')
    cols += [f'{self._state.name:^10}', f'{self._extra():<32}']
    return ' | '.join(cols)

  def __str__(self) -> str:
    """Красивое строковое представление объекта для удобного вывода в лог."""
    return self.line()

@F.reg('door', ds=States.CLOSE)
class door(Devs):
  """Умная дверь: открывается/закрывается и запирается на PIN."""
  _device = Devices.SMART_DOOR
  _verbs = frozenset({Verbs.OPEN, Verbs.CLOSE, Verbs.LOCK, Verbs.UNLOCK})
  _locked: bool = False
  _pin: str

  def __init__(self, room: Rooms, state: States = States.CLOSE, pin: str = '1234',
               room_key: str | None = None) -> None:
    if state is States.NON:
      state = States.CLOSE
    if state not in (States.OPEN, States.CLOSE):
      raise AttributeError(f'Invalid type: {self._device} cannot be {state}ed')
    self._set('_state', state)
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_pin', pin)
    self._set('_locked', False)

  def change_pin(self, last_pin: str, new_pin: str) -> bool:
    """Сменить PIN, если совпадает старый."""
    if last_pin == self._pin:
      self._set('_pin', new_pin)
      return True
    return False

  def _do_open(self, value: Value = None) -> bool:
    if value is not None and not isinstance(value, str):
      raise TypeError('DOOR need str value')
    if not self._locked or value == self._pin:
      self._set('_state', States.OPEN)
      return True
    return False

  def _do_close(self, value: Value = None) -> bool:
    if value is not None and not isinstance(value, str):
      raise TypeError('DOOR need str value')
    if not self._locked or value == self._pin:
      self._set('_state', States.CLOSE)
      return True
    return False

  def _do_lock(self, value: Value = None) -> bool:
    if not isinstance(value, str) or value != self._pin:
      raise TypeError('door need str value - pin')
    if not self._locked:
      self._set('_locked', True)
      return True
    return False

  def _do_unlock(self, value: Value = None) -> bool:
    if not isinstance(value, str) or value != self._pin:
      raise TypeError('door need str value - pin')
    if self._locked:
      self._set('_locked', False)
      return True
    return False

  def _extra(self) -> str:
    return 'locked' if self._locked else 'unlocked'

@F.reg('window', ds=States.CLOSE)
class window(Devs):
  """Окно: четыре степени открытия от CLOSED до TURN."""
  _device = Devices.WINDOW
  _verbs = frozenset({Verbs.OPEN, Verbs.CLOSE})
  _openedstate: WindowOpened = WindowOpened.CLOSED

  def __init__(self, room: Rooms, state: States = States.CLOSE,
               room_key: str | None = None) -> None:
    if state not in (States.CLOSE, States.OPEN):
      raise AttributeError(f'Invalid type: {self._device} cannot be {state}ed')
    opened = WindowOpened.TURN if state is States.OPEN else WindowOpened.CLOSED
    self._set('_state', state)
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_openedstate', opened)

  def _do_open(self, value: Value = None) -> bool:
    """Открыть окно; value — желаемая степень открытия (по умолчанию TURN)."""
    if value is None:
      value = WindowOpened.TURN
    if not isinstance(value, WindowOpened):
      raise TypeError('WINDOW need WindowOpened value')
    self._set('_openedstate', value)
    self._set('_state', States.OPEN)
    return True

  def _do_close(self, value: Value = None) -> bool:
    self._set('_openedstate', WindowOpened.CLOSED)
    self._set('_state', States.CLOSE)
    return True

  def _extra(self) -> str:
    return f'{self._openedstate.name:^10}'

@F.reg('coffee', ds=States.NON)
class coffe(Devs):
  """Кофемашина: варит напитки, расходуя зерна и молоко."""
  _device = Devices.KOFFEE
  _allowed_rooms = frozenset({Rooms.KITCHEN, Rooms.LIVING})  # кухня или гостиная
  _verbs = frozenset({Verbs.MAKE_COFFEE})
  _state: States = States.NON
  _MILK: dict[Caffes, int] = {           # Расход молока на чашку, мл
    Caffes.ESSPRESSO: 0, Caffes.DOUBLE_ESSPRESSO: 0,
    Caffes.AMERICANO: 0, Caffes.RISTRETTO: 0, Caffes.DECAF: 0,
    Caffes.CAPPUCCINO: 100, Caffes.LATTE: 150,
    Caffes.FLAT_WHITE: 100, Caffes.MOCHACHINO: 120,
  }
  _WATER: dict[Caffes, int] = {          # Расход воды на чашку, мл
    Caffes.ESSPRESSO: 30, Caffes.DOUBLE_ESSPRESSO: 60,
    Caffes.AMERICANO: 200, Caffes.RISTRETTO: 20, Caffes.DECAF: 100,
    Caffes.CAPPUCCINO: 100, Caffes.LATTE: 150,
    Caffes.FLAT_WHITE: 100, Caffes.MOCHACHINO: 150,
  }

  def __init__(self, room: Rooms, state: States = States.NON,
               room_key: str | None = None) -> None:
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_state', state)
    self._set('_beans', 20)   # порции кофейных зёрен
    self._set('_milk', 1000)  # мл молока
    self._set('_water', 5000) # мл воды

  @classmethod
  def menu(cls) -> list[tuple[str, int, int, int]]:
    """Меню: (напиток, зёрна, молоко, вода)."""
    return [(cafe.name, 2 if cafe is Caffes.DOUBLE_ESSPRESSO else 1,
             cls._MILK[cafe], cls._WATER[cafe]) for cafe in Caffes]

  def _do_make_coffee(self, value: Value = None) -> bool:
    """Сварить напиток; нужен явный Caffes, дефолта нет."""
    if not isinstance(value, Caffes):
      raise TypeError('MAKE_COFFEE need Caffes value')
    cafe = value
    beans = 2 if cafe is Caffes.DOUBLE_ESSPRESSO else 1
    milk = self._MILK[cafe]
    water = self._WATER[cafe]
    if self._beans < beans:
      raise ValueError('Нет кофейных зёрен')
    if self._milk < milk:
      raise ValueError('Нет молока')
    if self._water < water:
      raise ValueError('Нет воды')
    self._set('_beans', self._beans - beans)
    self._set('_milk', self._milk - milk)
    self._set('_water', self._water - water)
    self._consume(Resource.WATER, water)
    return True

  def refill(self, beans: int = 0, milk: int = 0, water: int = 0) -> None:
    """Пополнить запасы: зерна в порциях, молоко и вода в мл."""
    self._set('_beans', self._beans + max(0, beans))
    self._set('_milk', self._milk + max(0, milk))
    self._set('_water', self._water + max(0, water))

  @property
  def ingredients(self) -> tuple[int, int, int]:
    """Остатки: (порции зёрен, мл молока, мл воды)."""
    return (self._beans, self._milk, self._water)

  def _extra(self) -> str:
    return f'beans: {self._beans} | milk: {self._milk} | water: {self._water}'

@F.reg('kettle', ds=States.NON)
class kettle(Devs):
  """Чайник: нагрев до температуры и кипячение (без блокирующего sleep)."""
  _device = Devices.KETTLE
  _allowed_rooms = frozenset({Rooms.KITCHEN, Rooms.LIVING})  # кухня или гостиная
  _verbs = frozenset({Verbs.HEATING, Verbs.BOILING, Verbs.SETPOWER, Verbs.SETVOLUME})
  _state: States = States.NON
  _power: int = 2200          # Вт
  _volume: float = 1.0        # литры
  _start_temp: int = 25       # °C, текущая температура воды
  _target_temp: int = 100     # °C, целевая температура

  def __init__(self, room: Rooms, state: States = States.NON,
               room_key: str | None = None, power: int = 2200,
               volume: float = 1.0, start_temp: int = 25) -> None:
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_state', state)
    self._set('_power', power)
    self._set('_volume', volume)
    self._set('_start_temp', start_temp)

  @property
  def power(self) -> int:
    """Мощность нагревательного элемента, Вт."""
    return self._power

  @property
  def volume(self) -> float:
    """Объём воды, литры."""
    return self._volume

  @property
  def start_temp(self) -> int:
    """Текущая стартовая температура воды, °C."""
    return self._start_temp

  def _do_setpower(self, value: Value = None) -> bool:
    if not isinstance(value, int) or value <= 0:
      raise TypeError('SETPOWER need positive int value')
    self._set('_power', value)
    return True

  def _do_setvolume(self, value: Value = None) -> bool:
    if not isinstance(value, (int, float)) or value <= 0:
      raise TypeError('SETVOLUME need positive number value')
    self._set('_volume', float(value))
    return True

  def _refresh_start_temp(self) -> None:
    """Перед командой стартовая температура случайна: 25 + rnd(-2, 30)."""
    self._set('_start_temp', round(25 + random.uniform(-2, 30)))

  def _do_heating(self, value: Value = None) -> str:
    if not isinstance(value, int):
      raise TypeError('HEATING need int value')
    self._refresh_start_temp()
    dtemp = max(0, value - self._start_temp)
    seconds = boil_time(self._power, self._volume, dtemp)
    kwh = self._power / 1000 * (seconds / 3600)
    self._consume(Resource.ELECTRIC, kwh)
    self._consume(Resource.WATER, self._volume)
    return f'Нагрев до {value}°C займёт {seconds:.0f} с'

  def _do_boiling(self, value: Value = None) -> str:
    self._refresh_start_temp()
    dtemp = max(0, self._target_temp - self._start_temp)
    seconds = boil_time(self._power, self._volume, dtemp)
    kwh = self._power / 1000 * (seconds / 3600)
    self._consume(Resource.ELECTRIC, kwh)
    self._consume(Resource.WATER, self._volume)
    return f'Кипячение займёт {seconds:.0f} с'

  def _extra(self) -> str:
    return f'{self._power} Вт | {self._volume:g} л | {self._start_temp}°C'

class OobjO(Devs, ABC):
  """Общий предок для устройств с парой состояний ON/OFF."""
  _verbs = frozenset({Verbs.ON, Verbs.OFF})

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None) -> None:
    if state not in (States.ON, States.OFF):
      raise AttributeError(f'Invalid type: {self._device} cannot be {state}ed')
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_state', state)

  def _do_off(self, value: Value = None) -> bool:
    self._set('_state', States.OFF)
    return True

  def _do_on(self, value: Value = None) -> bool:
    self._set('_state', States.ON)
    return True

@F.reg('led', ds=States.OFF)
class led(OobjO):
  """Лампа с регулируемой яркостью."""
  _device = Devices.LED
  _brightness: int = 0
  _verbs = OobjO._verbs | {Verbs.SETBRIGHTNESS}

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None) -> None:
    super().__init__(room, state, room_key)
    self._set('_brightness', 0)

  def _do_on(self, value: Value = None) -> bool:
    super()._do_on(value)
    # ON с числом — старый способ задать яркость: F.control(..., ON, 100)
    if isinstance(value, int):
      return self._do_setbrightness(value)
    return True

  def _do_setbrightness(self, value: Value = None) -> bool:
    if not isinstance(value, int):
      raise TypeError('SETBRIGHTNESS need int value')
    self._do_on()
    self._set('_brightness', max(0, min(255, value)))
    return True

  def _extra(self) -> str:
    return f'{self._brightness:^10}'

@F.reg('rgb_led', ds=States.OFF)
class rgb_led(led):
  """RGB-светодиод: обычная лампа + цвет и диммирование через crt3_8."""
  _device = Devices.RGB_LED
  _verbs = led._verbs | {Verbs.SETCOLOR}
  _base: tuple[int, int, int] = (0, 0, 0)  # Цвет до применения яркости

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None) -> None:
    super().__init__(room, state, room_key)
    # led стартует с нулевой яркостью, RGB-диоду нужна полная
    self._set('_brightness', 255)
    self._set('_base', (0, 0, 0))

  @property
  def color(self) -> tuple[int, int, int]:
    """Текущий цвет с учётом яркости; пересчитывается при каждом чтении."""
    return apply_brightness(self._base, self._brightness)

  def _do_setcolor(self, value: Value = None) -> bool:
    if isinstance(value, RGBColor):
      rgb = rgb_from_flag(value)                    # битовый цвет → (r,g,b)
    elif (isinstance(value, (tuple, list)) and len(value) == 3
          and all(isinstance(c, int) for c in value)):
      rgb = tuple(value)
    elif isinstance(value, int) and not isinstance(value, bool):
      if 0 <= value <= 0xFFF:                       # короткий 0xRGB, нибл ×17
        rgb = tuple(((value >> shift) & 0xF) * 17 for shift in (8, 4, 0))
      elif 0 <= value <= 0xFFFFFF:                  # полный 0xRRGGBB
        rgb = tuple((value >> shift) & 0xFF for shift in (16, 8, 0))
      else:
        raise ValueError('SETCOLOR hex out of range')
    else:
      raise TypeError('SETCOLOR need (int,int,int), RGBColor or hex int')
    rgb = tuple(max(0, min(255, c)) for c in rgb)   # зажимаем каналы в [0; 255]
    self._set('_base', rgb)
    return True

  def hue(self, Hue: int, brightness: int) -> bool:
    """Задать оттенок и яркость: база полная, диммирование применяется отдельно."""
    self._set('_base', HUE(Hue, 255))
    self._set('_brightness', max(0, min(255, brightness)))
    return True

  def rgb(self, r: int, g: int, b: int) -> bool:
    """Задать базовый цвет прямой тройкой RGB, каналы в [0;255]."""
    self._set('_base', tuple(max(0, min(255, c)) for c in (r, g, b)))
    return True

  def color_name(self) -> str | None:
    """Имя цвета по базовому _base (без учёта диммирования)."""
    return rgb_color_name(tuple(self._base))

  def _extra(self) -> str:
    r, g, b = self._base
    name = self.color_name()
    label = f'{name} ({r}, {g}, {b})' if name else f'rgb: {r}, {g}, {b}'
    return f'{label} @{self._brightness}'

@F.reg('fan', ds=States.OFF)
class fan(OobjO):
  """Вентилятор с регулируемой скоростью."""
  _device = Devices.FAN
  _speed: int = 0
  _verbs = OobjO._verbs | {Verbs.SETSPEED}

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None) -> None:
    super().__init__(room, state, room_key)
    self._set('_speed', 0)

  def _do_on(self, value: Value = None) -> bool:
    super()._do_on(value)
    # ON с числом — старый способ задать скорость
    if isinstance(value, int):
      return self._do_setspeed(value)
    return True

  def _do_setspeed(self, value: Value = None) -> bool:
    if not isinstance(value, int):
      raise TypeError('SETSPEED need int value')
    self._set('_speed', value)
    return True

  def _extra(self) -> str:
    return f'{self._speed:^10}'

@F.reg('socket', ds=States.OFF)
class socket(OobjO):
  """Розетка: ON/OFF + напряжение, ток, максимальная мощность и подключение нагрузки."""
  _device = Devices.SOCKET
  _verbs = OobjO._verbs | {Verbs.SETLOAD}
  _voltage: int = 220        # В
  _max_current: float = 16.0  # А
  _current: float = 0.0      # А, текущая нагрузка

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, voltage: int = 220,
               max_current: float = 16.0) -> None:
    super().__init__(room, state, room_key)
    self._set('_voltage', voltage)
    self._set('_max_current', max_current)
    self._set('_current', 0.0)

  @property
  def voltage(self) -> int:
    return self._voltage

  @property
  def current(self) -> float:
    return self._current

  @property
  def max_current(self) -> float:
    return self._max_current

  @property
  def max_power(self) -> float:
    """Максимальная мощность = напряжение × максимальный ток, Вт."""
    return self._voltage * self._max_current

  @property
  def load(self) -> float:
    """Текущая подключённая мощность, Вт."""
    return self._current * self._voltage

  def account(self) -> None:
    """Списать электричество за прошедшее время по текущей нагрузке."""
    seconds = self._account_elapsed()
    if self._state is States.ON:
      self._consume(Resource.ELECTRIC, self.load / 1000 * (seconds / 3600))

  def _do_setload(self, value: Value = None) -> bool:
    """Подключить нагрузку power (Вт): ток = P/U, проверка превышения максимума."""
    if not isinstance(value, (int, float)) or value < 0:
      raise TypeError('SETLOAD need non-negative number (watts)')
    current = value / self._voltage
    if current > self._max_current:
      raise ValueError(f'Превышение максимального тока {self._max_current} А')
    self.account()                             # закрываем предыдущий период по старому току
    self._set('_current', current)
    return True

  def _do_on(self, value: Value = None) -> bool:
    self.account()
    return super()._do_on(value)

  def _do_off(self, value: Value = None) -> bool:
    self.account()                             # досчитываем период до выключения
    super()._do_off(value)
    self._set('_current', 0.0)
    return True

  def _extra(self) -> str:
    ratio = (self._current / self._max_current * 100) if self._max_current else 0
    return f'U={self._voltage}В | I={self._current:.2f}А | I/Im={ratio:.0f}%'

@F.reg('water_boiler', ds=States.OFF)
class water_boiler(OobjO):
  """Электрический кипятильник/водонагреватель (не отопительный котёл)."""
  _device = Devices.WATER_BOILER
  _allowed_rooms = frozenset({Rooms.KITCHEN})
  _verbs = OobjO._verbs | {Verbs.BOILING}
  _power: int = 2000
  _volume: float = 1.0
  _start_temp: int = 25

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, power: int = 2000,
               volume: float = 1.0) -> None:
    super().__init__(room, state, room_key)
    self._set('_power', power)
    self._set('_volume', volume)

  def _do_boiling(self, value: Value = None) -> str:
    seconds = boil_time(self._power, self._volume, max(0, 100 - self._start_temp))
    kwh = self._power / 1000 * (seconds / 3600)
    self._consume(Resource.ELECTRIC, kwh)
    self._consume(Resource.WATER, self._volume)
    return f'Кипячение займёт {seconds:.0f} с'

  def _extra(self) -> str:
    return f'{self._power} Вт'

@F.reg('boiler', ds=States.OFF)
class boiler(OobjO):
  """Отопительный котёл: электрический или газовый (Resource.ELECTRIC/GAS)."""
  _device = Devices.BOILER
  _allowed_rooms = frozenset({Rooms.KITCHEN, Rooms.HALLWAY})
  _verbs = OobjO._verbs | {Verbs.SETTEMPERATURE}
  _source: Resource = Resource.GAS
  _power: float = 24000       # Вт
  _target_temp: int = 80      # °C теплоносителя
  _water_temp: float = 20.0   # текущая температура теплоносителя (снимок)
  _room_temp: float = 20.0    # до чего остывает при выключении
  _gas_flow: float = 2.4      # м³/ч для газа
  _last_change: Any = None    # момент последнего переключения

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, source: Resource = Resource.GAS,
               power: float = 24000, gas_flow: float = 2.4,
               target_temp: int = 80) -> None:
    super().__init__(room, state, room_key)
    if source not in (Resource.ELECTRIC, Resource.GAS):
      raise ValueError('boiler source must be ELECTRIC or GAS')
    self._set('_source', source)
    self._set('_power', power)
    self._set('_gas_flow', gas_flow)
    self._set('_target_temp', target_temp)
    self._set('_water_temp', 20.0)
    self._set('_last_change', self._now())

  @property
  def source(self) -> Resource:
    return self._source

  @property
  def water_temp(self) -> float:
    """Текущая температура теплоносителя, °C."""
    return self.current_water_temp()

  @property
  def target_temp(self) -> int:
    return self._target_temp

  def _now(self) -> datetime.datetime:
    home = self._home
    if home is not None and home._clock is not None:
      return home._clock.get_current_time()
    return datetime.datetime.now()

  def current_water_temp(self) -> float:
    """Ньютон: греется к _target_temp при ON, остывает к _room_temp при OFF."""
    now = self._now()
    if self._last_change is None:
      return self._water_temp
    elapsed = max(0.0, (now - self._last_change).total_seconds())
    T0 = self._water_temp
    if self._state is States.ON:
      return self._target_temp + (T0 - self._target_temp) * exp(-elapsed / 300)
    return self._room_temp + (T0 - self._room_temp) * exp(-elapsed / 600)

  def _snapshot(self) -> None:
    self._set('_water_temp', self.current_water_temp())
    self._set('_last_change', self._now())

  def account(self) -> None:
    """Точный расход газа/электричества за время работы котла."""
    seconds = self._account_elapsed()
    if self._state is not States.ON:
      return
    hours = seconds / 3600
    if self._source is Resource.ELECTRIC:
      self._consume(Resource.ELECTRIC, self._power / 1000 * hours)
    else:
      self._consume(Resource.GAS, self._gas_flow * hours)

  def _do_on(self, value: Value = None) -> bool:
    self.account()                             # досчитываем период до включения
    self._snapshot()
    super()._do_on(value)
    self._set('_last_change', self._now())
    return True

  def _do_off(self, value: Value = None) -> bool:
    self.account()                             # досчитываем период до выключения
    self._snapshot()
    super()._do_off(value)
    self._set('_last_change', self._now())
    return True

  def _do_settemperature(self, value: Value = None) -> bool:
    if not isinstance(value, int):
      raise TypeError('SETTEMPERATURE need int value')
    self._snapshot()
    self._set('_target_temp', value)
    self._set('_last_change', self._now())
    return True

  def _extra(self) -> str:
    kind = 'газ' if self._source is Resource.GAS else 'электро'
    arrow = '↑' if self._state is States.ON else '↓'
    return (f'{kind} | цель {self._target_temp}°C | '
            f'темп {self.current_water_temp():.0f}°C {arrow}')

@F.reg('heater', ds=States.OFF)
class heater(OobjO):
  """Отопительный прибор: батарея/пол, водяной или электрический."""
  _device = Devices.HEATER
  _allowed_rooms = frozenset({Rooms.LIVING, Rooms.BEDROOM, Rooms.BATHROOM,
                              Rooms.KITCHEN, Rooms.HALLWAY})
  _verbs = OobjO._verbs | {Verbs.SETTEMPERATURE, Verbs.HEATING}
  _mode: HeaterMode = HeaterMode.RADIATOR
  _heat: Resource = Resource.ELECTRIC
  _power: float = 1500
  _target_temp: int = 25
  _boiler: Any = None

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, mode: HeaterMode = HeaterMode.RADIATOR,
               heat: Resource = Resource.ELECTRIC, power: float = 1500,
               target_temp: int = 25, boiler: Any = None) -> None:
    super().__init__(room, state, room_key)
    if heat not in (Resource.WATER, Resource.ELECTRIC):
      raise ValueError('heater heat must be WATER or ELECTRIC')
    self._set('_mode', mode)
    self._set('_heat', heat)
    self._set('_power', power)
    self._set('_target_temp', target_temp)
    self._set('_boiler', boiler)

  @property
  def mode(self) -> HeaterMode:
    return self._mode

  @property
  def heat(self) -> Resource:
    """Тип нагрева: WATER (водяной, связан с котлом) или ELECTRIC (автономный)."""
    return self._heat

  def _do_settemperature(self, value: Value = None) -> bool:
    if not isinstance(value, int):
      raise TypeError('SETTEMPERATURE need int value')
    self._set('_target_temp', value)
    return True

  def _do_heating(self, value: Value = None) -> str:
    target = value if isinstance(value, int) else self._target_temp
    if self._heat is Resource.WATER:
      src = self._boiler.current_water_temp() if self._boiler is not None else None
      on = self._boiler._state is States.ON if self._boiler is not None else False
      return (f'Отдаёт тепло от воды {src:.0f}°C'
              + ('' if on else ', но котёл выключен') if src is not None else 'Нет связанного котла')
    return f'Электронагрев до {target}°C, {self._power:g} Вт'

  def _extra(self) -> str:
    src = 'вода' if self._heat is Resource.WATER else 'электро'
    kind = 'пол' if self._mode is HeaterMode.FLOOR else 'батарея'
    return f'{kind} {src} | {self._target_temp}°C'

@F.reg('stove', ds=States.OFF)
class stove(OobjO):
  """Плита: электрическая или газовая (Resource.ELECTRIC/GAS)."""
  _device = Devices.STOVE
  _allowed_rooms = frozenset({Rooms.KITCHEN})
  _source: Resource = Resource.ELECTRIC
  _power: float = 2000
  _gas_flow: float = 0.3

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, source: Resource = Resource.ELECTRIC,
               power: float = 2000, gas_flow: float = 0.3) -> None:
    super().__init__(room, state, room_key)
    if source not in (Resource.ELECTRIC, Resource.GAS):
      raise ValueError('stove source must be ELECTRIC or GAS')
    self._set('_source', source)
    self._set('_power', power)
    self._set('_gas_flow', gas_flow)

  def account(self) -> None:
    """Точный расход плиты за время работы."""
    seconds = self._account_elapsed()
    if self._state is not States.ON:
      return
    hours = seconds / 3600
    if self._source is Resource.ELECTRIC:
      self._consume(Resource.ELECTRIC, self._power / 1000 * hours)
    else:
      self._consume(Resource.GAS, self._gas_flow * hours)

  def _do_on(self, value: Value = None) -> bool:
    self.account()
    return super()._do_on(value)

  def _do_off(self, value: Value = None) -> bool:
    self.account()
    return super()._do_off(value)

  def _extra(self) -> str:
    if self._source is Resource.ELECTRIC:
      return f'электро | {self._power:g} Вт'
    return f'газ | {self._gas_flow:g} м³/ч'

@F.reg('dishwasher', ds=States.OFF)
class dishwasher(OobjO):
  """Посудомойка: расход воды и электричества при работе."""
  _device = Devices.DISHWASHER
  _allowed_rooms = frozenset({Rooms.KITCHEN})
  _power: float = 1500        # Вт
  _water_flow: float = 12.0   # л/ч

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, power: float = 1500,
               water_flow: float = 12.0) -> None:
    super().__init__(room, state, room_key)
    self._set('_power', power)
    self._set('_water_flow', water_flow)

  @property
  def power(self) -> float:
    return self._power

  @property
  def water_flow(self) -> float:
    return self._water_flow

  def account(self) -> None:
    """Списать электричество и воду за время работы."""
    seconds = self._account_elapsed()
    if self._state is not States.ON:
      return
    hours = seconds / 3600
    self._consume(Resource.ELECTRIC, self._power / 1000 * hours)
    self._consume(Resource.WATER, self._water_flow * hours)

  def _do_on(self, value: Value = None) -> bool:
    self.account()
    return super()._do_on(value)

  def _do_off(self, value: Value = None) -> bool:
    self.account()
    return super()._do_off(value)

  def _extra(self) -> str:
    return f'{self._power:g} Вт | {self._water_flow:g} л/ч'

@F.reg('washer', ds=States.OFF)
class washer(OobjO):
  """Стиралка: расход воды и электричества при работе."""
  _device = Devices.WASHER
  _allowed_rooms = frozenset({Rooms.BATHROOM})
  _power: float = 2000        # Вт
  _water_flow: float = 40.0   # л/ч

  def __init__(self, room: Rooms, state: States = States.OFF,
               room_key: str | None = None, power: float = 2000,
               water_flow: float = 40.0) -> None:
    super().__init__(room, state, room_key)
    self._set('_power', power)
    self._set('_water_flow', water_flow)

  @property
  def power(self) -> float:
    return self._power

  @property
  def water_flow(self) -> float:
    return self._water_flow

  def account(self) -> None:
    """Списать электричество и воду за время работы."""
    seconds = self._account_elapsed()
    if self._state is not States.ON:
      return
    hours = seconds / 3600
    self._consume(Resource.ELECTRIC, self._power / 1000 * hours)
    self._consume(Resource.WATER, self._water_flow * hours)

  def _do_on(self, value: Value = None) -> bool:
    self.account()
    return super()._do_on(value)

  def _do_off(self, value: Value = None) -> bool:
    self.account()
    return super()._do_off(value)

  def _extra(self) -> str:
    return f'{self._power:g} Вт | {self._water_flow:g} л/ч'

class meter(Devs):
  """Счётчик ресурса: накопительный и суточный счётчики."""
  _device = Devices.ELECTRIC_METER
  _resource = Resource.ELECTRIC
  _allowed_rooms = frozenset({Rooms.HALLWAY, Rooms.KITCHEN})
  _verbs = frozenset()
  _state: States = States.NON
  _total: float = 0.0
  _days: dict[Any, float] = {}   # последние 3 дня: дата → расход
  _day_count: int = 3

  def __init__(self, room: Rooms, state: States = States.NON,
               room_key: str | None = None) -> None:
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_state', state)
    self._set('_total', 0.0)
    self._set('_days', {})

  @property
  def resource(self) -> Resource:
    return self._resource

  @property
  def total(self) -> float:
    return self._total

  @property
  def daily(self) -> float:
    """Расход за последний из хранимых дней."""
    return self._days[max(self._days)] if self._days else 0.0

  @property
  def days(self) -> tuple[tuple[Any, float], ...]:
    """Последние дни по возрастанию даты."""
    return tuple(sorted(self._days.items()))

  def add(self, amount: float, day: Any) -> None:
    """Добавить расход за день; храним только последние _day_count дней."""
    days = dict(self._days)
    if day not in days:
      if len(days) >= self._day_count:
        del days[min(days)]
      days[day] = 0.0
    days[day] += amount
    self._set('_days', days)
    self._set('_total', self._total + amount)

  def _extra(self) -> str:
    tail = ' '.join(f'{fmt_vdate(d)}:{v:.3f}' for d, v in self.days)
    return f'день: {self.daily:.3f} | всего: {self._total:.3f} | {tail}'

@F.reg('electric_meter', ds=States.NON)
class electric_meter(meter):
  _device = Devices.ELECTRIC_METER
  _resource = Resource.ELECTRIC

@F.reg('gas_meter', ds=States.NON)
class gas_meter(meter):
  _device = Devices.GAS_METER
  _resource = Resource.GAS

@F.reg('water_meter', ds=States.NON)
class water_meter(meter):
  _device = Devices.WATER_METER
  _resource = Resource.WATER

@F.reg('temp_sensor', ds=States.NON)
class temp_sensor(Devs):
  """Датчик температуры: на улице по синусоиде, дома со случайным дрейфом."""
  _device: Devices = Devices.SENSOR_TEMP
  _verbs = frozenset()
  _temp: int = pogoda(0, 2, 25)

  def __init__(self, room: Rooms, state: States = States.NON,
               room_key: str | None = None) -> None:
    self._set('_room', room)
    self._set('_room_key', room_key)
    self._set('_state', state)
    self._set('_temp', pogoda(0, 2, 25))

  def get_temp(self, t: int = 0, month: Months = Months.SEPT) -> float | int:
    """Вернуть температуру; month задаёт сезонный сдвиг для улицы."""
    if self._room is Rooms.STREET:
      self._set('_temp', pogoda(t, 2, round(- 50 * sin(radians(30 * int(month))), 2)))
    else:
      self._set('_temp', self._temp + (random.random() * 2 - 1))
      while not (20 < self._temp < 30):
        if self._temp <= 20:
          self._set('_temp', self._temp + 1)
        elif self._temp >= 30:
          self._set('_temp', self._temp - 1)
    return self._temp

  def _extra(self) -> str:
    return f'{self._temp:^10}'

class VClock:
  """Виртуальные часы: 1 реальная секунда = time_spd виртуальных секунд."""
  def __init__(self, start_date: datetime.datetime,
               speed: float | None = None) -> None:
    self._virt_start_time = start_date
    # monotonic() не скачет, если система перевела часы
    self._real_start_time = time.monotonic()
    self.time_spd = speed if speed is not None else 86400 // 240

  def get_current_time(self) -> datetime.datetime:
    """Текущее виртуальное время с учётом ускорения."""
    real_elapsed = time.monotonic() - self._real_start_time
    virtual_elapsed_seconds = real_elapsed * self.time_spd
    return self._virt_start_time + datetime.timedelta(seconds=virtual_elapsed_seconds)

  def set_time(self, new_date: datetime.datetime) -> None:
    """Установить виртуальное время и начать отсчёт реального заново."""
    self._virt_start_time = new_date
    self._real_start_time = time.monotonic()

  def set_date(self, new_date: 'datetime.date') -> None:
    """Заменить дату, сохранив текущее время суток."""
    current = self.get_current_time()
    self._virt_start_time = datetime.datetime.combine(new_date, current.time())
    self._real_start_time = time.monotonic()

  def shift_time(self, delta: datetime.timedelta) -> None:
    """Сдвинуть время вперёд или назад на заданный промежуток."""
    self._virt_start_time += delta

  def __str__(self) -> str:
    return fmt_vtime(self.get_current_time())

def _check(label: str, condition: bool) -> None:
  """Вывести результат проверки и уронить скрипт при провале."""
  print(f'[{"OK" if condition else "FAIL"}] {label}')
  assert condition, label

if __name__ == "__main__":
  print('=== Проверки модели умного дома ===')
  home = F()
  home.reg_room('Kitchen', Rooms.KITCHEN)
  home.reg_room('Bedroom1', Rooms.BEDROOM)
  home.reg_room('Street', Rooms.STREET)

  _check('комнаты зарегистрированы',
         home.get_rooms() == ['Kitchen', 'Bedroom1', 'Street'])
  _check('реестр типов устройств не пуст', 'led' in F.get_keys())

  win = home.create('window', 'w1', 'Kitchen', States.OPEN)
  lamp = home.create('led', 'l1', 'Bedroom1', States.OFF)
  rgb = home.create('rgb_led', 'rgb1', 'Kitchen')
  coffee = home.create('coffee', 'c1', 'Kitchen')
  street = home.create('temp_sensor', 'ts1', 'Street')

  _check('состояние передано в конструктор', win.state is States.OPEN)
  _check('room_key — имя комнаты, room — её тип',
         win.room_key == 'Kitchen' and win.room is Rooms.KITCHEN)

  home.control('Kitchen', 'w1', Verbs.OPEN, WindowOpened.TILT)
  _check('окно приоткрыто', WindowOpened.TILT.name in str(win))
  home.control('Bedroom1', 'l1', Verbs.SETBRIGHTNESS, 100)
  _check('яркость лампы выставлена', '100' in str(lamp))

  home.control('Kitchen', 'rgb1', Verbs.SETCOLOR, (255, 255, 255))
  full = rgb.color
  home.control('Kitchen', 'rgb1', Verbs.SETBRIGHTNESS, 128)
  _check('яркость RGB затемняет цвет',
         full == (255, 255, 255) and rgb.color == (32, 32, 32))

  _check('кофе: начальные запасы', coffee.ingredients == (20, 1000, 5000))
  home.control('Kitchen', 'c1', Verbs.MAKE_COFFEE, Caffes.LATTE)
  _check('кофе: латте списал зерно, молоко и воду', coffee.ingredients == (19, 850, 4850))
  try:
    home.control('Kitchen', 'c1', Verbs.MAKE_COFFEE)   # без напитка
  except TypeError:
    no_default = True
  else:
    no_default = False
  _check('кофе: без напитка не варится', no_default)
  coffee.refill(beans=5, milk=300, water=200)
  _check('кофе: пополнение запасов', coffee.ingredients == (24, 1150, 5050))

  jan = street.get_temp(10, Months.JAN)
  jul = street.get_temp(10, Months.JUL)
  _check('месяц влияет на уличную температуру', jan != jul)

  home.move_device('Bedroom1', 'l1', 'Kitchen')
  _check('перенос обновил комнату у устройства',
         lamp.room_key == 'Kitchen' and lamp.room is Rooms.KITCHEN)
  removed = home.delete_device('Kitchen', 'l1')
  _check('удаление вернуло устройство', removed is lamp)
  try:
    home.control('Kitchen', 'l1', Verbs.ON)
  except ValueError:
    gone = True
  else:
    gone = False
  _check('удалённое устройство недоступно', gone)

  try:
    win.state = States.CLOSE
  except AttributeError:
    locked = True
  else:
    locked = False
  _check('прямая запись state запрещена', locked)

  clock = VClock(datetime.datetime(2028, 5, 8, 14, 0), speed=360)
  clock.set_time(datetime.datetime(2028, 5, 8, 14, 0))
  before = clock.get_current_time()
  clock.shift_time(datetime.timedelta(hours=2))
  shift = (clock.get_current_time() - before).total_seconds()
  _check('сдвиг времени на ~2 часа', 7200 <= shift < 7205)
  clock.set_date(datetime.date(2026, 1, 2))
  _check('set_date меняет дату', clock.get_current_time().date() == datetime.date(2026, 1, 2))
  clock.set_time(datetime.datetime(2026, 1, 2, 5, 8, 0))
  _check('формат времени', str(clock) == '[ 2.1.26 5:08]')

  # --- Счётчики ресурсов (создаём до списаний) ---
  home.reg_room('Hall', Rooms.HALLWAY)
  home.create('electric_meter', 'em', 'Hall')
  home.create('gas_meter', 'gm', 'Hall')
  home.create('water_meter', 'wm', 'Hall')
  _check('счётчики созданы', len(home.meters()) == 3)
  em = home.meters(Resource.ELECTRIC)[0]
  wm = home.meters(Resource.WATER)[0]

  # --- Чайник: мощность, объём, dtemp, без sleep ---
  ktl = home.create('kettle', 'kk', 'Kitchen')
  home.control('Kitchen', 'kk', Verbs.SETPOWER, 1800)
  _check('чайник: SETPOWER меняет мощность', ktl.power == 1800)
  home.control('Kitchen', 'kk', Verbs.SETVOLUME, 1.5)
  _check('чайник: SETVOLUME меняет объём', ktl.volume == 1.5)
  _check('boil_time с dtemp', abs(boil_time(2200, 1.0, 50) - (4186 * 50 / 2200)) < 0.5)
  home.control('Kitchen', 'kk', Verbs.BOILING)
  _check('чайник вернул строку без блокировки', isinstance(home.control('Kitchen', 'kk', Verbs.BOILING), str))
  _check('расход чайника пошёл в счётчики', em.total > 0 and wm.total > 0)

  # --- Котлы, нагреватели, плита ---
  boil = home.create('boiler', 'b1', 'Kitchen', source=Resource.GAS)
  _check('котёл: источник газ', boil.source is Resource.GAS)
  _check('котёл: температура в _extra', '°C' in str(boil))
  water_heat = home.create('heater', 'h1', 'Bedroom1', heat=Resource.WATER,
                           boiler='b1', mode=HeaterMode.FLOOR)
  _check('водяной пол связан с котлом', water_heat.heat is Resource.WATER)
  elec_heat = home.create('heater', 'h2', 'Bedroom1', heat=Resource.ELECTRIC,
                          mode=HeaterMode.RADIATOR)
  _check('электро-батарея без котла', elec_heat.heat is Resource.ELECTRIC)
  stv = home.create('stove', 's1', 'Kitchen', source=Resource.GAS)
  _check('плита газовая', stv._source is Resource.GAS)
  try:
    home.create('stove', 's2', 'Bedroom1')
  except ValueError:
    stove_room_ok = True
  else:
    stove_room_ok = False
  _check('плиту не поставить не на кухне', stove_room_ok)

  # --- RGBColor: 16 битовых цветов ---
  _check('RGBColor.White == 0b1111', int(RGBColor.White) == 15)
  _check('RGBColor.Grey == 0b0111', int(RGBColor.Grey) == 7)
  _check('RGBColor.Light_Grey == 0b1000', int(RGBColor.Light_Grey) == 8)
  _check('rgb_from_flag(White) == 255', rgb_from_flag(RGBColor.White) == (255, 255, 255))
  _check('RGBColor bitwise |', RGBColor.Red | RGBColor.Blue == RGBColor.Magenta)
  home.control('Kitchen', 'rgb1', Verbs.SETCOLOR, RGBColor.Red)
  _check('SETCOLOR принимает RGBColor', rgb._base == (85, 0, 0))
  home.control('Kitchen', 'rgb1', Verbs.SETCOLOR, (999, -5, 300))
  _check('SETCOLOR зажимает в [0,255]', rgb._base == (255, 0, 255))
  home.control('Kitchen', 'rgb1', Verbs.SETCOLOR, 0xf00)
  _check('0xRGB короткий', rgb._base == (255, 0, 0))
  home.control('Kitchen', 'rgb1', Verbs.SETCOLOR, 0x00ff00)
  _check('0xRRGGBB полный', rgb._base == (0, 255, 0))

  # --- Точный учёт по времени ---
  gas_before = home.meters(Resource.GAS)[0].total
  boil._set('_last_accounting', datetime.datetime.now() - datetime.timedelta(hours=1))
  boil._set('_state', States.ON)
  home.tick()
  _check('tic даёт расход газа', home.meters(Resource.GAS)[0].total > gas_before)
  boil._set('_state', States.OFF)
  _check('стрелка остывания котла', '↓' in str(boil))
  _check('виртуальное время short',
         fmt_vtime(datetime.datetime(2003, 6, 5, 5, 8)) == '[ 5.6.2003 5:08]')
  em = home.meters(Resource.ELECTRIC)[0]
  em.add(1.0, datetime.date(2028, 5, 8))
  em.add(2.0, datetime.date(2028, 5, 9))
  em.add(3.0, datetime.date(2028, 5, 10))
  em.add(4.0, datetime.date(2028, 5, 11))
  _check('счётчик хранит 3 дня', len(em.days) == 3 and em.daily == 4.0)

  # --- Посудомойка и стиралка ---
  home.reg_room('Bathroom', Rooms.BATHROOM)
  try:
    home.create('dishwasher', 'bad', 'Bedroom1')
  except ValueError:
    place_ok = True
  else:
    place_ok = False
  _check('посудомойка не в спальне', place_ok)
  dw = home.create('dishwasher', 'dw', 'Kitchen')
  wh = home.create('washer', 'wh', 'Bathroom')
  _check('техника создана', dw.power == 1500 and wh.water_flow == 40.0)
  before_e = home.meters(Resource.ELECTRIC)[0].total
  before_w = home.meters(Resource.WATER)[0].total
  dw._set('_state', States.ON)
  wh._set('_state', States.ON)
  past = datetime.datetime.now() - datetime.timedelta(hours=1)
  dw._set('_last_accounting', past)
  wh._set('_last_accounting', past)
  home.tick()
  dw._set('_state', States.OFF)
  wh._set('_state', States.OFF)
  _check('техника списывает воду и электричество',
         home.meters(Resource.ELECTRIC)[0].total > before_e
         and home.meters(Resource.WATER)[0].total > before_w)

  print('\nИтоговый реестр:')
  home.pr()
  print('\nВсе проверки пройдены.')


