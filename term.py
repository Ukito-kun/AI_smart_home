"""Кроссплатформенный терминал: логи сверху, строка ввода снизу.

Никаких внешних библиотек: ANSI-коды + termios/tty на Unix, msvcrt/ctypes
на Windows. Ввод целиком живёт в классе Terminal — main.py только dispatcher.
"""
if True:
  import os
  import shutil
  import sys
  import threading
  import time
  from collections import deque
  from enum import IntEnum

IS_WINDOWS = os.name == 'nt'
LOG_HISTORY = 85    # сколько строк логов храним
MAX_LINE = 120      # максимум символов в строке (перенос по словам)

if IS_WINDOWS:
  import ctypes
  import msvcrt
else:
  import termios
  import tty


class COLORS(IntEnum):
  """16 ANSI-цветов; имена и биты совпадают с devises.RGBColor (A R G B)."""
  Black = 0;          Blue = 1;         Green = 2;         Cyan = 3
  Red = 4;            Magenta = 5;      Yellow = 6;        Grey = 7
  Light_Grey = 8;     Light_Blue = 9;   Light_Green = 10;  Light_Cyan = 11
  Light_Red = 12;     Light_Magenta = 13; Light_Yellow = 14; White = 15


def _ansi(color: COLORS) -> int:
  """ANSI-код из битов RGBColor: Red→31, Blue→34, Yellow→33, White→97."""
  r, g, b = (color >> 2) & 1, (color >> 1) & 1, color & 1
  base = 90 if color & 8 else 30
  return base + r + 2 * g + 4 * b


def get_term_size() -> tuple[int, int]:
  """Вернуть (строки, столбцы) текущего терминала."""
  cols, rows = shutil.get_terminal_size((80, 24))
  return rows, cols


def line_width() -> int:
  """Видимая ширина строки: 80% терминала, но не больше MAX_LINE.

  Запас в 10 символов оставляем под ANSI-коды цвета (\033[37m ... \033[0m).
  """
  _, cols = get_term_size()
  return max(1, min(MAX_LINE, int(cols * 0.8), cols - 10))


def wrap_words(text: str, width: int | None = None) -> list[str]:
  """Разбить строку по словам, не превышая width символов."""
  if width is None:
    width = line_width()
  if len(text) <= width:
    return [text]
  out = []
  while len(text) > width:
    cut = text.rfind(' ', 0, width + 1)
    if cut <= 0:
      cut = width
    out.append(text[:cut])
    text = text[cut + 1:] if cut < width else text[cut:]
  out.append(text)
  return out


class Terminal:
  """Консоль с областью логов сверху и нижней строкой ввода.

  Потоки безопасности: redraw() вызывается как из основного потока (ввод),
  так и из фонового (логи), поэтому всё рисование идёт под self.lock.
  """

  def __init__(self, prompt: str = '>> ') -> None:
    self.prompt = prompt
    rows, _ = get_term_size()
    self.input_buffer: list[str] = []
    self.log_lines: deque[str] = deque(maxlen=LOG_HISTORY)
    self.scroll_offset = 0                   # 0 — самые свежие строки
    self.pinned: list[tuple[str, float]] = []  # (строка, момент исчезновения)
    self.lock = threading.RLock()
    self._expiry_timer: threading.Timer | None = None
    self.default_pinned = None   # провайдер help, ставится на место удалённого
    self._old_settings = None
    self._fd: int | None = None
    self._running = False

  @staticmethod
  def _enable_windows_ansi() -> None:
    """Включить VT-обработку в Windows 10+ (иначе ANSI-цвета не работают)."""
    try:
      kernel32 = ctypes.windll.kernel32
      handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
      mode = ctypes.c_uint32()
      if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
      pass  # старый терминал просто проигнорирует ANSI-последовательности

  def start(self) -> None:
    """Подготовить экран и включить raw-режим один раз на всю сессию."""
    rows, _ = get_term_size()
    self.log_lines = deque(maxlen=LOG_HISTORY)
    if IS_WINDOWS:
      self._enable_windows_ansi()
    else:
      self._fd = sys.stdin.fileno()
      self._old_settings = termios.tcgetattr(self._fd)
      tty.setraw(self._fd)
    self._running = True
    sys.stdout.write(f'\033[1;{rows - 1}r')  # область прокрутки: всё кроме последней строки
    sys.stdout.write('\033[2J')
    sys.stdout.flush()
    self.redraw()

  def stop(self) -> None:
    """Вернуть терминал в исходное состояние."""
    if not self._running:
      return
    self._running = False
    self._cancel_expiry()
    if not IS_WINDOWS and self._old_settings is not None:
      termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_settings)
    sys.stdout.write('\033[r\033[0m\n')  # сбросить область и цвет
    sys.stdout.flush()

  def write(self, text: str, color: COLORS = COLORS.White,
            ttl: float | None = None, pin: bool = False) -> None:
    """Добавить строку в логи.

    pin=True — закрепить над строкой ввода; ttl — время жизни в секундах.
    """
    if not self._running:
      return
    code = _ansi(color)
    limit = line_width()
    lines = [f'\033[{code}m{part}\033[0m' for part in wrap_words(text, limit)]
    with self.lock:
      if pin:
        until = time.monotonic() + (ttl if ttl is not None else 30)
        self.pinned.extend((line, until) for line in lines)
        self._schedule_expiry()
      else:
        self.log_lines.extend(lines)
      self._redraw_locked()

  def _cancel_expiry(self) -> None:
    """Отменить запланированное истечение TTL."""
    if self._expiry_timer is not None:
      self._expiry_timer.cancel()
      self._expiry_timer = None

  def _schedule_expiry(self) -> None:
    """Запланировать перерисовку на момент ближайшего истечения TTL."""
    self._cancel_expiry()
    if not self.pinned:
      return
    delay = max(0.0, min(until for _, until in self.pinned) - time.monotonic())
    self._expiry_timer = threading.Timer(delay, self._on_expiry)
    self._expiry_timer.daemon = True
    self._expiry_timer.start()

  def _on_expiry(self) -> None:
    """Убрать просроченные строки; на их место вернуть help."""
    self.redraw()
    if not self.pinned and self.default_pinned is not None:
      self.default_pinned()
    self._schedule_expiry()

  def write_segments(self, segments: list[tuple[str, COLORS]],
                     color: COLORS = COLORS.White,
                     ttl: float | None = None, pin: bool = False) -> None:
    """Строка из сегментов: каждый сегмент своего цвета, перенос по словам."""
    if not self._running:
      return
    limit = line_width()
    pieces: list[str] = ['']
    used = 0
    for text, segment_color in segments:
      code = _ansi(segment_color)
      for part in wrap_words(text, limit):
        if used + len(part) > limit:
          pieces.append('')
          used = 0
        pieces[-1] += f'\033[{code}m{part}\033[0m'
        used += len(part)
    line = ''.join(pieces)
    with self.lock:
      if pin:
        until = time.monotonic() + (ttl if ttl is not None else 30)
        self.pinned.append((line, until))
        self._schedule_expiry()
      else:
        self.log_lines.append(line)
      self._redraw_locked()

  def frame(self, lines: list[str], color: COLORS = COLORS.White,
            ttl: float | None = None, pin: bool = False) -> None:
    """Нарисовать рамку со всех 4 сторон вокруг строк (ввод + вывод)."""
    inner = max(1, line_width() - 4)
    parts: list[str] = []
    for s in lines:
      parts.extend(wrap_words(s, inner))   # переносим по словам ДО сборки рамки
    width = min(max((len(s) for s in parts), default=0) + 4, line_width())
    border = '=' * width
    boxed = [border] + [f'| {s:<{width - 4}} |' for s in parts] + [border]
    for line in boxed:
      self.write(line, color, ttl, pin)

  def fail(self) -> None:
    """No-op для единообразного интерфейса с Capture."""
    return None

  def clear_pinned(self) -> None:
    """Сразу убрать всю закреплённую справку и перерисовать экран."""
    with self.lock:
      self.pinned.clear()
      self._cancel_expiry()
      self._redraw_locked()

  def print_log(self, message: str = '', color: COLORS = COLORS.White,
                ttl: float | None = None, pin: bool = False) -> None:
    """Совместимая обёртка над write()."""
    self.write(message, color, ttl, pin)

  def redraw(self) -> None:
    """Перерисовать логи и строку ввода (потокобезопасно)."""
    with self.lock:
      self._redraw_locked()

  def _redraw_locked(self) -> None:
    rows, cols = get_term_size()
    now = time.monotonic()
    self.pinned = [(line, until) for line, until in self.pinned if until > now]

    # Зоны: логи сверху, закреплённое над вводом, ввод — последняя строка
    pinned_zone = min(len(self.pinned), rows - 1)
    capacity = max(0, rows - 1 - pinned_zone)
    self.scroll_offset = max(0, min(self.scroll_offset, len(self.log_lines) - capacity))
    end = len(self.log_lines) - self.scroll_offset
    start = max(0, end - capacity)
    visible = list(self.log_lines)[start:end]
    shown_pinned = self.pinned[-pinned_zone:] if pinned_zone else []

    for row in range(1, rows):
      sys.stdout.write(f'\033[{row};1H\033[2K')
      if row <= capacity:
        index = row - (capacity - len(visible) + 1)
        line = visible[index] if 0 <= index < len(visible) else ''
      else:
        index = row - capacity - 1
        line = shown_pinned[index][0] if 0 <= index < len(shown_pinned) else ''
      if line:
        sys.stdout.write(line[: cols - 1])
    text = (self.prompt + ''.join(self.input_buffer))[: cols - 1]
    sys.stdout.write(f'\033[{rows};1H\033[2K{text}')
    sys.stdout.flush()

  def scroll(self, delta: int) -> None:
    """Сдвинуть view логов: +1 — старее, -1 — свежее."""
    with self.lock:
      rows, _ = get_term_size()
      pinned_zone = min(len(self.pinned), rows - 1)
      capacity = max(0, rows - 1 - pinned_zone)
      max_offset = max(0, len(self.log_lines) - capacity)
      self.scroll_offset = max(0, min(max_offset, self.scroll_offset + delta))
      self._redraw_locked()

  def get_key(self) -> str:
    """Считать клавишу; ESC-последовательности превращаются в токены."""
    if IS_WINDOWS:
      ch = msvcrt.getwch()
      if ch in ('\x00', '\xe0'):
        code = ord(msvcrt.getwch())
        return {72: 'UP', 80: 'DOWN', 73: 'PAGEUP', 81: 'PAGEDOWN'}.get(code, '')
      return ch
    ch = sys.stdin.read(1)
    if ch != '\x1b':
      return ch
    bracket = sys.stdin.read(1)
    if bracket != '[':
      return ''
    tail = sys.stdin.read(1)
    token = {'A': 'UP', 'B': 'DOWN', '5': 'PAGEUP', '6': 'PAGEDOWN'}.get(tail, '')
    if tail in ('5', '6'):
      sys.stdin.read(1)  # съесть завершающий '~'
    return token

  def read_line(self) -> str:
    """Прочитать всю команду: Backspace, Enter и Ctrl+C обрабатываются здесь."""
    self.input_buffer.clear()
    self.redraw()
    while True:
      key = self.get_key()
      if key == 'PAGEUP':
        self.scroll(5)          # страница — 5 строк
        continue
      if key == 'PAGEDOWN':
        self.scroll(-5)
        continue
      if key == 'UP':
        self.scroll(1)          # стрелка — 1 строка
        continue
      if key == 'DOWN':
        self.scroll(-1)
        continue
      if key in ('\r', '\n'):
        command = ''.join(self.input_buffer).strip()
        self.input_buffer.clear()
        self.redraw()
        return command
      if key in ('\x08', '\x7f'):
        if self.input_buffer:
          self.input_buffer.pop()
          self.redraw()
        continue
      if key == '\x03':
        raise KeyboardInterrupt
      if key and ord(key) >= 32:
        self.input_buffer.append(key)
        self.redraw()
