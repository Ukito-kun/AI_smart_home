if True:                                      # для сворачивания. строки выглядят немного громоздко
  import inspect                                            # Подписи конструкторов для device_help()
  import time, random, datetime                             # Для теста и тп
  from abc import ABC, abstractmethod                       # Базовый класс-маркер для Devs / OobjO
  from enum import Enum, auto, IntEnum, IntFlag, unique     # Перечисления (состояния, типы, комнаты)
  from math import cos, sin, radians, exp                   # Математические функции для симуляции погоды
  from typing import Any, Callable                          # Произвольные значения и типы-фабрики
  from dataclasses import dataclass                         # стало интересно немного с __repr__ повозиться. посмотреть
  from functools import total_ordering
  import numpy as np
  from numpy import array as arr
false, true = False, True

def pogoda(t: int, r: int = 0, shift: int = 25):
  """Симуляция уличной температуры с помощью синусоид и косинусов.
  График можно посмотреть в любом онлайн-калькуляторе по формуле: y = 1.5 *
  (sin(x/40) + cos(x/20) + sin(x/8)) + 25
  """
  a, b = 3 / 2, 1 / 4
  temp = a * (sin(b * t / 10) + cos(b * t / 5) + sin(b * t / 2)) + shift
  return temp if not r else round(temp, r)

def light(t: int, r: int = 0, shift: int = 0):
  """Симуляция изменения уровня освещенности в течение времени."""
  a,b = 2.5, 3.82
  l_val = a * sin(t / b) + shift
  return l_val if not r else round(l_val, r)

class Months(IntEnum):
  JAN = 1;  FEB = 2;  MAR = 3;  APR = 4
  MAY = 5;  JUN = 6;  JUL = 7;  AUG = 8
  SEP = 9;  OCT = 10; NOV = 11; DEC = 12
  @classmethod
  def get_values(obj):
    return [i.name for i in obj]
class Caffes(Enum):
  ESSPRESSO = auto();   DOUBLE_ESSPRESSO = auto();  AMERICANO = auto()
  RISTRETTO = auto();   CAPPUCCINO = auto();        LATTE = auto()
  FLAT_WHITE = auto();  MOCHACHINO = auto();        DECAF = auto()
  @classmethod
  def get_values(obj):
    return [i.name for i in obj]
class Devices(Enum):
  """Перечисление всех физических устройств умного дома."""
  SENSOR_TEMP = auto(); WINDOW = auto();  LED = auto()
  SOCKET = auto();      FAN = auto();     SMART_DOOR = auto()
  KOFFEE = auto();      KETTLE = auto();  RGB_LED = auto()
  @classmethod
  def get_values(obj):
    return [i.name for i in obj]
'''
Devs 
 OC_obj //
  Window
  Door
 OO_obj
  Socket
  Fam
  Led
   RGB_led
 Non_type //
  Koffee
  kettle
  Sensor
'''
class Rooms(Enum):
  """Перечисление комнат в доме."""
  LIVING = auto();  BATHROOM = auto();  BEDROOM = auto()
  KITCHEN = auto(); STREET = auto();    HALLWAY = auto()
  @classmethod
  def get_values(obj):
    return [i.name for i in obj]
class States(Enum):
  """Возможные состояния устройств."""
  NON = auto()
  CLOSE = auto(); OPEN = auto()
  OFF = auto();   ON = auto()
  @classmethod
  def get_values(obj):
    return [i.name for i in obj]

class F:
  db = {}
  default = {}
  app = {}
  @classmethod
  def get_keys(cls):
    return [h for h in cls.db.keys()]
  @classmethod
  def reg(cls, key, ds:States):
    def decorator(subclass):
      cls.db[key] = subclass
      cls.default[key] = ds
      return subclass
    return decorator
  def get_rooms(self):
    return [h for h in self.app.keys()]
  def reg_room(self, room_name:str, room_type:Rooms):
    if not room_name in [h for h in self.app.keys()]:
      self.app[room_name] = {
        'kind': room_type, 
        'lst': {}
      }
    else:
      raise ValueError('Wrong room')
  def pr(self):
    for i in self.app.keys():
      print(i, self.app[i])
  def create(self, key:str, name:str, room:str, state:States = States.NON):
    if not room in [h for h in self.app.keys()]:
      raise ValueError('Wrong room')
    
    if state is States.NON:
      state = self.default.get(key)
      if state is None:
        raise ValueError('Wrong key')
    c = self.db.get(key)(self.app.get(room).get('kind', None))
    if c is None:
      raise ValueError('Wrong key, room or state')
    self.app[room]['lst'][name] = c
    return c

@total_ordering
@dataclass(init = false, eq = false)
class Devs(ABC):
  """Класс устройства умного дома.
  Используем init=False, чтобы написать собственный конструктор для
  инкапсуляции (приватизации) полей через двойное подчеркивание.
  """
  _room: Rooms  # Комната, в которой находится устройство
  _device: Devices  # Тип устройства
  _state: States  # Текущее состояние устройства
  @abstractmethod
  def __init__(self, room: Rooms, state: States = States.NON):
    self._room = room
  
  # сравнение для сортировок.
  def __eq__(self, oth) -> bool:
    if not isinstance(oth, Devs):
      return NotImplemented
    return self._room == oth.room and self._device == orh._device
  def __lt__(self, oth) -> bool:
    if not isinstance(oth, Devs):
      return NotImplemented
    return (self._room.value, self._device.value) < (oth._room.value, oth._device.value)
  
  # Свойства (геттеры) для безопасного чтения закрытых (private) полей извне
  @property
  def state(self) -> States:
    return self._state
  @property
  def room(self) -> Rooms:
    return self._room
  @property
  def device(self) -> Devices:
    return self._device

  # т.к. будем работать с данными, решил сделать для них заготовки на будущее.
  @abstractmethod
  def __int__(self) -> int:
    pass
  @abstractmethod
  def __float__(self) -> float:
    pass
  @abstractmethod
  def __bool__(self) -> bool:
    return _state in (States.ON, States.Open)

  # красивый вывод на экран
  def __str__(self) -> str:
    """Красивое строковое представление объекта для удобного вывода в лог."""
    return f"{self._room.name:^10} | {self._device.name:^12} | {self._state.name:^10} | {self._extra():<10}"

@F.reg('door', ds=States.CLOSE)
@dataclass(init=false, eq=false)
class Door(Devs):
  _room: Rooms
  _device = Devices.SMART_DOOR
  def __init__(self, room:Rooms, state:States = States.CLOSE):
    super().__init__(room)
    self._state = state if state in (States.OPEN, 
        States.CLOSE) else States.CLOSE

  def __int__(self) -> int:
    return super()
  def __float__(self) -> float:
    return super()
  def __bool__(self) -> bool:
    return super()
  def _extra(self):
    return ''
if __name__ == '__main__':
  a = Door(Rooms.BEDROOM, States.CLOSE)
  b = Door(Rooms.KITCHEN, States.CLOSE)
  print(repr(a))
  print(a)
  c = [a, b]
  c.sort()
  for h in c:
    print(h)