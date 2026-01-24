import sqlite3
import bcrypt
import os
import random
import string

DB_NAME = 'messenger.db'

def get_db_connection():
    """Создание подключения к базе данных"""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Инициализация базы данных - создание таблиц пользователей и сообщений"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            user_id TEXT UNIQUE,
            username TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Добавляем новые колонки, если их нет (для существующих баз данных)
    try:
        cursor.execute('ALTER TABLE users ADD COLUMN user_id TEXT UNIQUE')
    except sqlite3.OperationalError:
        pass  # Колонка уже существует
    
    try:
        cursor.execute('ALTER TABLE users ADD COLUMN username TEXT')
    except sqlite3.OperationalError:
        pass  # Колонка уже существует
    
    # Генерируем user_id для пользователей, у которых его нет
    cursor.execute('SELECT id, phone FROM users WHERE user_id IS NULL')
    users_without_id = cursor.fetchall()
    for user in users_without_id:
        # Генерируем уникальный user_id из 8 символов
        while True:
            new_user_id = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
            cursor.execute('SELECT id FROM users WHERE user_id = ?', (new_user_id,))
            if not cursor.fetchone():
                cursor.execute('UPDATE users SET user_id = ? WHERE id = ?', (new_user_id, user['id']))
                break
    
    conn.commit()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            message TEXT,
            image_path TEXT,
            reply_to_id INTEGER,
            is_pinned INTEGER DEFAULT 0,
            is_deleted INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP,
            FOREIGN KEY (sender_id) REFERENCES users(id),
            FOREIGN KEY (receiver_id) REFERENCES users(id),
            FOREIGN KEY (reply_to_id) REFERENCES messages(id)
        )
    ''')
    
    # Добавляем новые колонки, если их нет
    try:
        cursor.execute('ALTER TABLE messages ADD COLUMN image_path TEXT')
    except sqlite3.OperationalError:
        pass
    
    try:
        cursor.execute('ALTER TABLE messages ADD COLUMN reply_to_id INTEGER')
    except sqlite3.OperationalError:
        pass
    
    try:
        cursor.execute('ALTER TABLE messages ADD COLUMN is_pinned INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        pass
    
    try:
        cursor.execute('ALTER TABLE messages ADD COLUMN is_deleted INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        pass
    
    try:
        cursor.execute('ALTER TABLE messages ADD COLUMN updated_at TIMESTAMP')
    except sqlite3.OperationalError:
        pass
    
    # Проверяем структуру таблицы messages и исправляем, если нужно
    cursor.execute("PRAGMA table_info(messages)")
    columns = cursor.fetchall()
    message_col = None
    for col in columns:
        if col[1] == 'message':
            message_col = col
            break
    
    # Если поле message имеет ограничение NOT NULL, пересоздаем таблицу
    if message_col and message_col[3] == 1:  # 1 означает NOT NULL
        try:
            # Создаем новую таблицу с правильной структурой
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS messages_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_id INTEGER NOT NULL,
                    receiver_id INTEGER NOT NULL,
                    message TEXT,
                    image_path TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sender_id) REFERENCES users(id),
                    FOREIGN KEY (receiver_id) REFERENCES users(id)
                )
            ''')
            
            # Копируем данные из старой таблицы
            cursor.execute('''
                INSERT INTO messages_new (id, sender_id, receiver_id, message, image_path, created_at)
                SELECT id, sender_id, receiver_id, message, COALESCE(image_path, NULL), created_at
                FROM messages
            ''')
            
            # Удаляем старую таблицу и переименовываем новую
            cursor.execute('DROP TABLE messages')
            cursor.execute('ALTER TABLE messages_new RENAME TO messages')
            conn.commit()
        except sqlite3.OperationalError as e:
            # Если что-то пошло не так, откатываем изменения
            conn.rollback()
            print(f"Предупреждение: не удалось обновить структуру таблицы messages: {e}")
    
    conn.commit()
    conn.close()
    print(f"База данных {DB_NAME} инициализирована")

def hash_password(password):
    """Хеширование пароля с использованием bcrypt"""
    salt = bcrypt.gensalt()
    password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)
    return password_hash.decode('utf-8')

def verify_password(password, password_hash):
    """Проверка пароля"""
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))

def register_user(phone, password):
    """Регистрация нового пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Проверка существования пользователя
        cursor.execute('SELECT id FROM users WHERE phone = ?', (phone,))
        if cursor.fetchone():
            conn.close()
            return None
        
        # Хеширование пароля
        password_hash = hash_password(password)
        
        # Генерируем уникальный user_id из 8 символов
        while True:
            new_user_id = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
            cursor.execute('SELECT id FROM users WHERE user_id = ?', (new_user_id,))
            if not cursor.fetchone():
                break
        
        # Вставка нового пользователя
        cursor.execute(
            'INSERT INTO users (phone, password_hash, user_id) VALUES (?, ?, ?)',
            (phone, password_hash, new_user_id)
        )
        
        user_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return user_id
        
    except sqlite3.IntegrityError:
        conn.close()
        return None
    except Exception as e:
        conn.close()
        raise e

def authenticate_user(phone, password):
    """Аутентификация пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id, phone, password_hash FROM users WHERE phone = ?', (phone,))
    user = cursor.fetchone()
    conn.close()
    
    if user and verify_password(password, user['password_hash']):
        return {
            'id': user['id'],
            'phone': user['phone']
        }
    
    return None

def get_all_users(exclude_user_id):
    """Получение списка всех пользователей кроме текущего"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id, phone, username FROM users WHERE id != ? ORDER BY phone LIMIT 50', (exclude_user_id,))
    users = cursor.fetchall()
    conn.close()
    
    return [{'id': user['id'], 'phone': user['phone'], 'username': user['username'] if user['username'] else None} for user in users]

def search_users_by_phone(exclude_user_id, search_query):
    """Поиск пользователей по номеру телефона"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Поиск по частичному совпадению номера
    search_pattern = f'%{search_query}%'
    
    # Отладка: проверяем, сколько всего пользователей в базе
    cursor.execute('SELECT COUNT(*) as count FROM users')
    total_users = cursor.fetchone()['count']
    print(f"Всего пользователей в базе: {total_users}, исключаем: {exclude_user_id}, ищем: '{search_pattern}'")
    
    cursor.execute(
        'SELECT id, phone, username FROM users WHERE id != ? AND phone LIKE ? ORDER BY phone LIMIT 20',
        (exclude_user_id, search_pattern)
    )
    users = cursor.fetchall()
    
    # Отладка: выводим найденных пользователей
    print(f"Найдено пользователей: {len(users)}")
    for user in users:
        print(f"  - ID: {user['id']}, Phone: {user['phone']}, Username: {user['username']}")
    
    conn.close()
    
    return [{'id': user['id'], 'phone': user['phone'], 'username': user['username'] if user['username'] else None} for user in users]

def send_message(sender_id, receiver_id, message=None, image_path=None, reply_to_id=None):
    """Отправка сообщения"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        'INSERT INTO messages (sender_id, receiver_id, message, image_path, reply_to_id) VALUES (?, ?, ?, ?, ?)',
        (sender_id, receiver_id, message, image_path, reply_to_id)
    )
    
    message_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return message_id

def get_messages(user_id, other_user_id):
    """Получение сообщений между двумя пользователями"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, sender_id, receiver_id, message, image_path, reply_to_id, is_pinned, created_at, updated_at
        FROM messages
        WHERE ((sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?))
        AND is_deleted = 0
        ORDER BY is_pinned DESC, created_at ASC
    ''', (user_id, other_user_id, other_user_id, user_id))
    
    messages = cursor.fetchall()
    conn.close()
    
    return [{
        'id': msg['id'],
        'sender_id': msg['sender_id'],
        'receiver_id': msg['receiver_id'],
        'message': msg['message'],
        'image_path': msg['image_path'],
        'reply_to_id': msg['reply_to_id'],
        'is_pinned': msg['is_pinned'],
        'created_at': msg['created_at'],
        'updated_at': msg['updated_at']
    } for msg in messages]

def update_message(message_id, user_id, new_message):
    """Обновление сообщения"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем, что сообщение принадлежит пользователю
    cursor.execute('SELECT sender_id FROM messages WHERE id = ?', (message_id,))
    msg = cursor.fetchone()
    
    if not msg or msg['sender_id'] != user_id:
        conn.close()
        return False
    
    cursor.execute(
        'UPDATE messages SET message = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (new_message, message_id)
    )
    
    conn.commit()
    conn.close()
    return True

def delete_message(message_id, user_id):
    """Удаление сообщения (мягкое удаление)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем, что сообщение принадлежит пользователю
    cursor.execute('SELECT sender_id FROM messages WHERE id = ?', (message_id,))
    msg = cursor.fetchone()
    
    if not msg or msg['sender_id'] != user_id:
        conn.close()
        return False
    
    cursor.execute(
        'UPDATE messages SET is_deleted = 1 WHERE id = ?',
        (message_id,)
    )
    
    conn.commit()
    conn.close()
    return True

def toggle_pin_message(message_id, user_id):
    """Закрепление/открепление сообщения"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем, что пользователь участвует в чате
    cursor.execute('SELECT sender_id, receiver_id FROM messages WHERE id = ?', (message_id,))
    msg = cursor.fetchone()
    
    if not msg or (msg['sender_id'] != user_id and msg['receiver_id'] != user_id):
        conn.close()
        return False
    
    # Получаем текущее состояние
    cursor.execute('SELECT is_pinned FROM messages WHERE id = ?', (message_id,))
    current = cursor.fetchone()
    new_pin_state = 1 if not current or current['is_pinned'] == 0 else 0
    
    cursor.execute(
        'UPDATE messages SET is_pinned = ? WHERE id = ?',
        (new_pin_state, message_id)
    )
    
    conn.commit()
    conn.close()
    return new_pin_state == 1

def forward_message(message_id, sender_id, receiver_id):
    """Пересылка сообщения"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Получаем оригинальное сообщение
    cursor.execute('SELECT message, image_path FROM messages WHERE id = ?', (message_id,))
    original = cursor.fetchone()
    
    if not original:
        conn.close()
        return None
    
    # Создаем новое сообщение с теми же данными
    new_message_id = send_message(sender_id, receiver_id, original['message'], original['image_path'])
    conn.close()
    return new_message_id

def get_message_by_id(message_id):
    """Получение сообщения по ID"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, sender_id, receiver_id, message, image_path, reply_to_id, is_pinned, created_at, updated_at
        FROM messages WHERE id = ? AND is_deleted = 0
    ''', (message_id,))
    
    msg = cursor.fetchone()
    conn.close()
    
    if msg:
        return {
            'id': msg['id'],
            'sender_id': msg['sender_id'],
            'receiver_id': msg['receiver_id'],
            'message': msg['message'],
            'image_path': msg['image_path'],
            'reply_to_id': msg['reply_to_id'],
            'is_pinned': msg['is_pinned'],
            'created_at': msg['created_at'],
            'updated_at': msg['updated_at']
        }
    return None

def get_user_by_id(user_id):
    """Получение пользователя по ID"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id, phone, user_id, username FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        return {
            'id': user['id'], 
            'phone': user['phone'],
            'user_id': user['user_id'],
            'username': user['username']
        }
    return None

def get_current_user_profile(user_id):
    """Получение профиля текущего пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id, phone, user_id, username FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        return {
            'id': user['id'],
            'phone': user['phone'],
            'user_id': user['user_id'],
            'username': user['username'] if user['username'] else None
        }
    return None

def update_user_profile(user_id, username=None):
    """Обновление профиля пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        if username is not None:
            cursor.execute('UPDATE users SET username = ? WHERE id = ?', (username.strip() if username else None, user_id))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        conn.close()
        raise e

def get_user_chats(user_id):
    """Получение списка пользователей, с которыми есть переписка, отсортированных по времени последнего сообщения"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Оптимизированный запрос: получаем всех пользователей с перепиской и их последние сообщения за один запрос
    cursor.execute('''
        SELECT 
            u.id,
            u.phone,
            u.username,
            m.message as last_message,
            m.image_path as last_image_path,
            m.created_at as last_message_time,
            m.sender_id as last_message_sender_id
        FROM users u
        INNER JOIN (
            SELECT 
                CASE 
                    WHEN sender_id = ? THEN receiver_id
                    ELSE sender_id
                END as other_user_id,
                MAX(created_at) as max_time
            FROM messages
            WHERE sender_id = ? OR receiver_id = ?
            GROUP BY other_user_id
        ) latest ON u.id = latest.other_user_id
        INNER JOIN messages m ON (
            (m.sender_id = ? AND m.receiver_id = u.id) OR 
            (m.sender_id = u.id AND m.receiver_id = ?)
        ) AND m.created_at = latest.max_time
        WHERE u.id != ?
        ORDER BY m.created_at DESC
    ''', (user_id, user_id, user_id, user_id, user_id, user_id))
    
    chats = cursor.fetchall()
    
    result = []
    for chat in chats:
        last_msg_text = chat['last_message'] if chat['last_message'] else None
        if not last_msg_text and chat.get('last_image_path'):
            last_msg_text = '📷 Фото'
        
        result.append({
            'id': chat['id'],
            'phone': chat['phone'],
            'username': chat['username'] if chat['username'] else None,
            'last_message': last_msg_text,
            'last_message_time': chat['last_message_time'] if chat['last_message_time'] else None,
            'last_message_sender_id': chat['last_message_sender_id'] if chat['last_message_sender_id'] else None
        })

    conn.close()
    return result
