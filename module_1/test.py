import numpy as np
from numpy import array as arr
import pandas as pd

'''
import torch
import torch.nn as nn

# 1. Данные: [res, a, b, c]
raw_data = [
    (5, 1, 2, 2),
    (4, 2, 1, 1),
    (6, 1, 2, 3),
    (10, 5, 2, 3),
    (15, 5, 5, 5),
    (20, 10, 5, 5),
    (3, 1, 1, 1),
    (12, 4, 4, 4),
    (20, 2, 9, 9),
    (40, 2, 20, 18),
    (30, 1, 20, 9),
    (2, 1, 1, 0),
    (1000, 500, 300, 200),
    (10023, 10000, 20, 3)
]
df = pd.DataFrame(raw_data, columns=['res', 'a', 'b', 'c'])

# 2. Подготовка тензоров
X = torch.from_numpy(df[['a', 'b', 'c']].to_numpy(dtype=np.float32))
y = torch.from_numpy(df[['res']].to_numpy(dtype=np.float32))

# 3. Нейросеть
model = nn.Sequential(
    nn.Linear(3, 8),
    nn.ReLU(),
    nn.Linear(8, 1)
)

loss_fn = nn.MSELoss()
optimizer = torch.optim.Adam(model.parameters(), lr=0.05)

# 4. Обучение
for epoch in range(500):
    loss = loss_fn(model(X), y)
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()

# 5. Тест на новых числах (10 + 20 + 30)
test_data = torch.tensor([(10.0, 20.0, 30.0)])
print(f"Предсказание: {model(test_data).item():.2f}")
test_data2 = torch.tensor([(2.0, 2094.0, 400.0)])
print(f"Предсказание: {model(test_data2).item():.2f}")
'''

'''
import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

# 1. Загружаем компактную модель для русского языка
model_name = "cointegrated/rubert-tiny2"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModel.from_pretrained(model_name)

words = ["привет", "жаворонок", "сова", "приложение"]


# 2. Получаем эмбеддинги (векторы) слов
def get_embeddings(text_list):
    encoded = tokenizer(
        text_list, padding=True, truncation=True, return_tensors="pt"
    )
    with torch.no_grad():
        model_output = model(**encoded)
    # Берем усреднение по токенам (mean pooling)
    embeddings = model_output.last_hidden_state.mean(dim=1)
    # Нормализуем векторы, чтобы косинусное сходство считалось простым скалярным произведением
    embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
    return embeddings.numpy()


vectors = get_embeddings(words)

# 3. Считаем матрицу косинусного сходства (через numpy)
similarity_matrix = np.dot(vectors, vectors.T)

# 4. Оформляем результат в таблицу pandas для наглядности
df_sim = pd.DataFrame(similarity_matrix, index=words, columns=words)
print("Матрица схожести:\n", df_sim.round(3))

# 5. Находим пару с максимальным сходством (исключая диагональ, где слово сравнивается само с собой)
np.fill_diagonal(similarity_matrix, -1)
max_idx = np.unravel_index(np.argmax(similarity_matrix), similarity_matrix.shape)

word_1 = words[max_idx[0]]
word_2 = words[max_idx[1]]
score = similarity_matrix[max_idx]

print(f"\nСамые похожие слова: '{word_1}' и '{word_2}' (схожесть: {score:.3f})")

'''


'''
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

# Загружаем модель (весит ~120 МБ, работает за миллисекунды на CPU)
model = SentenceTransformer("cointegrated/rubert-tiny2")


def find_most_similar(items: list[str]) -> pd.DataFrame:
    # 1. Получаем нормализованные векторы смыслов
    embeddings = model.encode(items, normalize_embeddings=True)

    # 2. Считаем матрицу косинусного сходства через numpy
    sim_matrix = np.dot(embeddings, embeddings.T)

    # 3. Собираем уникальные пары (верхний треугольник матрицы без диагонали)
    rows, cols = np.triu_indices(len(items), k=1)

    df = pd.DataFrame({
        "item_1": [items[i] for i in rows],
        "item_2": [items[j] for j in cols],
        "similarity": sim_matrix[rows, cols],
    })

    # Сортируем от самых похожих к разным
    return df.sort_values(by="similarity", ascending=False).reset_index(drop=True)


# --- Тест 1: Одиночные слова ---
words = ["привет", "жаворонок", "сова", "приложение"]
print("Слова:")
print(find_most_similar(words))

# --- Тест 2: Команды (ваша будущая задача) ---
commands = [
    "включи музыку",
    "поставь трек на паузу",
    "запусти плейлист",
    "выключи свет в комнате",
]
print("\nКоманды:")
print(find_most_similar(commands))
'''

# Словарь команд для NLU: [каноническая, русский синоним, описание]
cmds = [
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
]
print(arr([1, 2, 3]))