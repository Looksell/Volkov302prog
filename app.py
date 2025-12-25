
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, session
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
import sqlite3

app = Flask(__name__)
# !!! ОЧЕНЬ ВАЖНО: В реальном проекте замените этот ключ на длинный, сложный и случайно сгенерированный.
# app.secret_key = os.environ.get('SECRET_KEY') or 'очень_сложный_секретный_ключ_для_продакшена'
app.secret_key = 'super_secret_key_change_me'

UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'mp3'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Функция для инициализации базы данных
def init_db():
    with sqlite3.connect('database.db') as conn:
        cursor = conn.cursor()
        
        # Создание таблицы для песен
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS songs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                artist TEXT NOT NULL,
                filename TEXT NOT NULL
            )
        ''')
        
        # Создание таблицы для пользователей
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0 -- 0 для обычного пользователя, 1 для админа
            )
        ''')
        
        # Проверяем, существует ли столбец 'is_admin' и добавляем его, если нет
        # Это для случаев, когда вы обновляете базу данных со старой схемой
        try:
            cursor.execute("SELECT is_admin FROM users LIMIT 1")
        except sqlite3.OperationalError:
            print("Добавление столбца 'is_admin' в таблицу 'users'...")
            cursor.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
            
        # Добавляем админа, если его нет
        cursor.execute('SELECT id FROM users WHERE username = ? AND is_admin = 1', ('admin',))
        if cursor.fetchone() is None:
            hashed = generate_password_hash('admin123')
            cursor.execute('INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)',
                         ('admin', hashed, 1))
            print("Добавлен пользователь 'admin' с паролем 'admin123'.")
        else:
            # Если админ уже существует (например, был создан до добавления столбца is_admin),
            # убедимся, что его is_admin = 1
            cursor.execute('UPDATE users SET is_admin = 1 WHERE username = "admin" AND is_admin = 0')

        conn.commit()

init_db() # Вызов инициализации базы данных при запуске приложения

# Инициализация Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' # Страница, на которую перенаправляются неавторизованные пользователи

# Класс пользователя для Flask-Login
class User(UserMixin):
    def __init__(self, id, is_admin=False):
        self.id = id
        self.is_admin = is_admin
        # Для удобства, можно также добавить username, если он часто нужен
        # self.username = username 

    def get_id(self):
        return str(self.id)

# Загрузчик пользователя для Flask-Login
@login_manager.user_loader
def load_user(user_id):
    with sqlite3.connect('database.db') as conn:
        cursor = conn.execute('SELECT id, is_admin FROM users WHERE id = ?', (user_id,))
        user_data = cursor.fetchone()
        if user_data:
            return User(user_data[0], bool(user_data[1]))
    return None

# Вспомогательная функция для проверки расширения файла
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- МАРШРУТЫ ПРИЛОЖЕНИЯ ---

@app.route('/')
def index():
    query = request.args.get('search', '')
    with sqlite3.connect('database.db') as conn:
        if query:
            songs = conn.execute(
                'SELECT id, title, artist, filename FROM songs WHERE title LIKE ? OR artist LIKE ?',
                (f'%{query}%', f'%{query}%')
            ).fetchall()
        else:
            songs = conn.execute('SELECT id, title, artist, filename FROM songs').fetchall()
    return render_template('index.html', songs=songs, search_query=query, current_user=current_user)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Маршрут для регистрации пользователей
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        flash('Вы уже вошли в систему.', 'info')
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if not username or not password:
            flash('Имя пользователя и пароль не могут быть пустыми.', 'danger')
            return render_template('register.html')

        with sqlite3.connect('database.db') as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id FROM users WHERE username = ?', (username,))
            if cursor.fetchone():
                flash('Это имя пользователя уже занято. Выберите другое.', 'danger')
            else:
                hashed_password = generate_password_hash(password)
                cursor.execute('INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)',
                             (username, hashed_password, 0)) # 0 означает обычный пользователь
                conn.commit()
                flash('Регистрация прошла успешно! Теперь вы можете войти.', 'success')
                return redirect(url_for('login')) # Перенаправляем на страницу входа
    return render_template('register.html')

# Маршрут для входа пользователей
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        flash('Вы уже вошли в систему.', 'info')
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        with sqlite3.connect('database.db') as conn:
            cursor = conn.execute('SELECT id, password, is_admin FROM users WHERE username = ?', (username,))
            user_data = cursor.fetchone()
        
        if user_data and check_password_hash(user_data[1], password):
            user = User(user_data[0], bool(user_data[2]))
            login_user(user)
            # Если вам нужно отображать имя пользователя в flash-сообщении, его нужно получить здесь
            flash(f'Добро пожаловать, {username}!', 'success')
            
            # Если пользователь админ, перенаправляем в админку, иначе на главную
            if user.is_admin:
                return redirect(url_for('admin_panel'))
            else:
                return redirect(url_for('index'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    return render_template('login.html')

# Маршрут для выхода из системы
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы.', 'info')
    return redirect(url_for('index'))

# Маршрут для админ-панели (только админы)
@app.route('/admin_panel')
@login_required
def admin_panel():
    if not current_user.is_admin:
        flash('Доступ запрещен. Вы не администратор.', 'danger')
        return redirect(url_for('index'))
    
    with sqlite3.connect('database.db') as conn:
        songs = conn.execute('SELECT id, title, artist, filename FROM songs').fetchall()
    return render_template('admin.html', songs=songs)

# Маршрут для обработки действий админа (добавление/удаление)
@app.route('/admin_actions', methods=['POST'])
@login_required
def admin_actions():
    if not current_user.is_admin:
        flash('Доступ запрещен. Вы не администратор.', 'danger')
        return redirect(url_for('index'))

    if 'add_song' in request.form:
        title = request.form['title']
        artist = request.form['artist']
        file = request.files['file']
        
        if not title or not artist:
            flash('Заголовок и исполнитель не могут быть пустыми.', 'danger')
            return redirect(url_for('admin_panel'))

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            with sqlite3.connect('database.db') as conn:
                conn.execute('INSERT INTO songs (title, artist, filename) VALUES (?, ?, ?)',
                             (title, artist, filename))
                conn.commit()
            flash('Трек добавлен!', 'success')
        else:
            flash('Неверный файл (только MP3).', 'danger')
        
    elif 'delete_song' in request.form:
        song_id = request.form['song_id']
        with sqlite3.connect('database.db') as conn:
            cursor = conn.execute('SELECT filename FROM songs WHERE id = ?', (song_id,))
            song_filename = cursor.fetchone()
            if song_filename:
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], song_filename[0])
                if os.path.exists(file_path):
                    os.remove(file_path) # Удаляем файл с диска
            
            conn.execute('DELETE FROM songs WHERE id = ?', (song_id,))
            conn.commit()
        flash('Трек удален!', 'success')
        
    return redirect(url_for('admin_panel'))

# Запуск приложения
if __name__ == '__main__':
    app.run(debug=True)

