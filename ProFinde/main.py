import flet as ft
import sqlite3
from typing import Dict, List, Optional, Callable, Tuple
import datetime
import threading

class ProFindApp:
    def __init__(self):
        self.db_path = "profind.db"
        self.db_lock = threading.Lock()
        self._init_database()
        self.current_user: Optional[str] = None
        self.user_profile: Optional[Dict] = None
        self.selected_category: Optional[str] = None
        self.category_dropdown_open: bool = False
        self.burger_menu_open: bool = False
        self.date_picker = None
        self.profile_edit_mode = False
        self.profile_edit_field = None
        self.profile_edit_type = None
        self.current_chat_user: Optional[str] = None
        self.notifications_filter = "all"

    def _init_database(self):
        """Создаёт/обновляет структуру базы данных при запуске"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE NOT NULL,
                        password TEXT NOT NULL
                    )
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS profiles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE NOT NULL,
                        tasks_created INTEGER DEFAULT 0,
                        about TEXT DEFAULT '',
                        reviews INTEGER DEFAULT 0,
                        verified BOOLEAN DEFAULT 0,
                        phone TEXT DEFAULT '',
                        is_executor BOOLEAN DEFAULT 0,
                        FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
                    )
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS categories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE NOT NULL
                    )
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tasks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        description TEXT NOT NULL,
                        deadline TEXT NOT NULL,
                        payment TEXT NOT NULL,
                        category_id INTEGER NOT NULL,
                        author_username TEXT NOT NULL,
                        status TEXT DEFAULT 'active',
                        FOREIGN KEY (category_id) REFERENCES categories(id)
                    )
                """)
                
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sender_username TEXT NOT NULL,
                        receiver_username TEXT NOT NULL,
                        message_text TEXT NOT NULL,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        is_read BOOLEAN DEFAULT 0,
                        FOREIGN KEY (sender_username) REFERENCES users(username),
                        FOREIGN KEY (receiver_username) REFERENCES users(username)
                    )
                """)
                
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS notifications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_username TEXT NOT NULL,
                        notification_type TEXT NOT NULL,
                        title TEXT NOT NULL,
                        message TEXT NOT NULL,
                        related_id INTEGER,
                        is_read BOOLEAN DEFAULT 0,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_username) REFERENCES users(username)
                    )
                """)

                cursor.execute("PRAGMA table_info(tasks)")
                cols = [c[1] for c in cursor.fetchall()]
                if "executor_username" not in cols:
                    cursor.execute("ALTER TABLE tasks ADD COLUMN executor_username TEXT DEFAULT NULL")

                self._initialize_test_data(cursor)

    def _initialize_test_data(self, cursor):
        """Инициализирует тестовые данные"""
        cursor.execute("SELECT COUNT(*) FROM categories")
        if cursor.fetchone()[0] == 0:
            default_categories = [
                "Ремонт и строительство", "IT и технологии", "Красота и здоровье",
                "Образование и репетиторство", "Транспорт и перевозки", "Уборка и клининг",
                "Фото и видео", "Ремонт техники", "Юридические услуги", "Маркетинг и дизайн"
            ]
            cursor.executemany("INSERT INTO categories (name) VALUES (?)", [(cat,) for cat in default_categories])
        
        # Проверяем и создаем только если таблица users пустая
        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] == 0:
            cursor.executemany("INSERT INTO users (username, password) VALUES (?, ?)",
                               [("AAMMH", "1"), ("user", "2"), ("testuser", "3")])
            
            # Создаем профили для существующих пользователей
            cursor.executemany("""
                INSERT INTO profiles 
                (username, tasks_created, about, reviews, verified, phone, is_executor)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, [
                ("AAMMH", 12, "Администратор платформы. Отвечаю за модерацию.", 47, 1, "", True),
                ("user", 5, "Пользователь, ищу специалистов по ремонту.", 18, True, "", False),
                ("testuser", 0, "Тестовый пользователь", 0, False, "", False)
            ])
        
        cursor.execute("SELECT COUNT(*) FROM tasks")
        if cursor.fetchone()[0] == 0:
            cursor.execute("SELECT id, name FROM categories")
            categories = {name: id for id, name in cursor.fetchall()}
            
            test_tasks = [
                ("Починить кран на кухне", "2024-12-15", "1500", categories["Ремонт и строительство"], "AAMMH", "active", None),
                ("Создать сайт-визитку", "2024-12-20", "5000", categories["IT и технологии"], "user", "active", None),
                ("Маникюр на дому", "2024-12-10", "1200", categories["Красота и здоровье"], "AAMMH", "completed", "AAMMH"),
                ("Перевезти мебель", "2024-12-18", "3000", categories["Транспорт и перевозки"], "user", "in_progress", "AAMMH"),
                ("Убрать квартиру", "2024-12-12", "2000", categories["Уборка и клининг"], "user", "canceled", "user"),
            ]
            
            for desc, deadline, payment, cat_id, author, status, executor in test_tasks:
                cursor.execute("""
                    INSERT INTO tasks 
                    (description, deadline, payment, category_id, author_username, status, executor_username)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (desc, deadline, payment, cat_id, author, status, executor))

    def _create_notification(self, username: str, notification_type: str, title: str, message: str, related_id: int = None):
        """Создает новое уведомление для пользователя"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO notifications (user_username, notification_type, title, message, related_id)
                    VALUES (?, ?, ?, ?, ?)
                """, (username, notification_type, title, message, related_id))

    def _get_user_notifications(self, username: str, filter_type: str = "all") -> List[Dict]:
        """Получает уведомления пользователя с фильтрацией"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                query = """
                    SELECT id, notification_type, title, message, is_read, related_id,
                           strftime('%d.%m.%Y %H:%M', timestamp) as formatted_time
                    FROM notifications
                    WHERE user_username = ?
                """
                params = [username]
                
                if filter_type == "unread":
                    query += " AND is_read = 0"
                elif filter_type == "messages":
                    query += " AND notification_type IN ('new_message')"
                elif filter_type == "tasks":
                    query += " AND notification_type IN ('task_taken', 'task_completed')"
                
                query += " ORDER BY timestamp DESC LIMIT 50"
                
                cursor.execute(query, params)
                
                notifications = []
                for row in cursor.fetchall():
                    notifications.append({
                        "id": row[0],
                        "type": row[1],
                        "title": row[2],
                        "message": row[3],
                        "is_read": bool(row[4]),
                        "related_id": row[5],
                        "time": row[6]
                    })
                return notifications

    def _get_unread_notifications_count(self, username: str) -> int:
        """Получает количество непрочитанных уведомлений"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT COUNT(*) FROM notifications 
                    WHERE user_username = ? AND is_read = 0
                """, (username,))
                return cursor.fetchone()[0]

    def _mark_notification_read(self, notification_id: int):
        """Отмечает уведомление как прочитанное"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE notifications SET is_read = 1 WHERE id = ?
                """, (notification_id,))

    def _mark_all_notifications_read(self):
        """Отмечает все уведомления пользователя как прочитанные"""
        if not self.current_user:
            return
        
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE notifications SET is_read = 1 
                    WHERE user_username = ? AND is_read = 0
                """, (self.current_user,))
        
        self._show_snackbar("Все уведомления отмечены как прочитанные")
        self._show_notifications_screen()

    def _delete_notification(self, notification_id: int):
        """Удаляет уведомление"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM notifications WHERE id = ?", (notification_id,))
        
        self._show_snackbar("Уведомление удалено")
        self._show_notifications_screen()

    def _clear_all_notifications(self):
        """Удаляет все уведомления пользователя"""
        if not self.current_user:
            return
        
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM notifications WHERE user_username = ?", (self.current_user,))
        
        self._show_snackbar("Все уведомления удалены")
        self._show_notifications_screen()

    def _search_users(self, search_query: str) -> List[Tuple[str, str]]:
        """Ищет пользователей по имени"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT u.username, p.about 
                    FROM users u
                    LEFT JOIN profiles p ON u.username = p.username
                    WHERE u.username LIKE ? AND u.username != ?
                    ORDER BY u.username
                    LIMIT 10
                """, (f"%{search_query}%", self.current_user))
                return cursor.fetchall()

    def _get_all_users(self) -> List[Tuple[str, str]]:
        """Получает всех пользователей из базы данных"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT u.username, COALESCE(p.about, '') as about 
                    FROM users u
                    LEFT JOIN profiles p ON u.username = p.username
                    ORDER BY u.username
                """)
                return cursor.fetchall()

    def _send_message(self, receiver: str, message_text: str):
        """Отправляет сообщение пользователю и создает уведомление"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO messages (sender_username, receiver_username, message_text)
                    VALUES (?, ?, ?)
                """, (self.current_user, receiver, message_text))
                
                cursor.execute("""
                    INSERT INTO notifications (user_username, notification_type, title, message)
                    VALUES (?, 'new_message', ?, ?)
                """, (receiver, "Новое сообщение", 
                      f"Пользователь {self.current_user} отправил вам сообщение"))

    def _get_messages_with_user(self, other_user: str) -> List[Tuple[str, str, str, str]]:
        """Получает переписку с другим пользователем"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT sender_username, receiver_username, message_text, 
                           strftime('%d.%m.%Y %H:%M', timestamp) as formatted_time
                    FROM messages
                    WHERE (sender_username = ? AND receiver_username = ?)
                       OR (sender_username = ? AND receiver_username = ?)
                    ORDER BY timestamp ASC
                """, (self.current_user, other_user, other_user, self.current_user))
                return cursor.fetchall()

    def _get_conversation_partners(self) -> List[str]:
        """Получает список пользователей, с которыми есть переписка"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT DISTINCT 
                        CASE 
                            WHEN sender_username = ? THEN receiver_username
                            ELSE sender_username
                        END as partner
                    FROM messages
                    WHERE sender_username = ? OR receiver_username = ?
                    ORDER BY partner
                """, (self.current_user, self.current_user, self.current_user))
                return [row[0] for row in cursor.fetchall()]

    def _get_user_profile(self, username: str) -> Dict:
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT tasks_created, about, reviews, verified, phone, is_executor
                    FROM profiles WHERE username = ?
                """, (username,))
                row = cursor.fetchone()
                if row:
                    return {
                        "tasks_created": row[0],
                        "about": row[1],
                        "reviews": row[2],
                        "verified": bool(row[3]),
                        "phone": row[4],
                        "is_executor": bool(row[5])
                    }
                else:
                    # Создаем пустой профиль для нового пользователя
                    try:
                        cursor.execute("INSERT INTO profiles (username) VALUES (?)", (username,))
                        conn.commit()
                        # Получаем только что созданный профиль
                        cursor.execute("""
                            SELECT tasks_created, about, reviews, verified, phone, is_executor
                            FROM profiles WHERE username = ?
                        """, (username,))
                        row = cursor.fetchone()
                        return {
                            "tasks_created": row[0],
                            "about": row[1],
                            "reviews": row[2],
                            "verified": bool(row[3]),
                            "phone": row[4],
                            "is_executor": bool(row[5])
                        }
                    except sqlite3.IntegrityError:
                        # Если произошла ошибка, пытаемся получить профиль снова
                        cursor.execute("""
                            SELECT tasks_created, about, reviews, verified, phone, is_executor
                            FROM profiles WHERE username = ?
                        """, (username,))
                        row = cursor.fetchone()
                        if row:
                            return {
                                "tasks_created": row[0],
                                "about": row[1],
                                "reviews": row[2],
                                "verified": bool(row[3]),
                                "phone": row[4],
                                "is_executor": bool(row[5])
                            }
                        else:
                            # Возвращаем пустой профиль
                            return {
                                "tasks_created": 0,
                                "about": "",
                                "reviews": 0,
                                "verified": False,
                                "phone": "",
                                "is_executor": False
                            }

    def _update_user_profile(self, updates: Dict):
        if not self.current_user:
            return
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
                values = list(updates.values()) + [self.current_user]
                cursor.execute(f"UPDATE profiles SET {set_clause} WHERE username = ?", values)
                conn.commit()

    def _get_categories(self) -> List[str]:
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM categories ORDER BY name")
                return [row[0] for row in cursor.fetchall()]

    def _get_tasks_by_category(self, category_name: str) -> List[tuple]:
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT t.id, t.description, t.payment, t.author_username
                    FROM tasks t
                    JOIN categories c ON t.category_id = c.id
                    WHERE c.name = ? AND t.status = 'active'
                """, (category_name,))
                return cursor.fetchall()

    def _publish_task(self, description: str, deadline: str, payment: str, category_name: str):
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM categories WHERE name = ?", (category_name,))
                row = cursor.fetchone()
                if not row:
                    raise ValueError("Категория не найдена")
                category_id = row[0]
                cursor.execute("""
                    INSERT INTO tasks 
                    (description, deadline, payment, category_id, author_username, status)
                    VALUES (?, ?, ?, ?, ?, 'active')
                """, (description, deadline, payment, category_id, self.current_user))
                conn.commit()

    def _update_task_status(self, task_id: int, new_status: str):
        """Обновляет статус задачи и создает уведомления"""
        task = self._get_task_by_id(task_id)
        if not task:
            return
        
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE tasks 
                    SET status = ? 
                    WHERE id = ?
                """, (new_status, task_id))
                conn.commit()
        
        if new_status == "completed":
            self._create_notification(
                username=task['author_username'],
                notification_type="task_completed",
                title="Задание завершено",
                message=f"Исполнитель завершил задание '{task['description'][:50]}...'",
                related_id=task_id
            )
            
            if task['executor_username']:
                self._create_notification(
                    username=task['executor_username'],
                    notification_type="task_completed",
                    title="Вы завершили задание",
                    message=f"Вы успешно завершили задание '{task['description'][:50]}...'",
                    related_id=task_id
                )

    def _get_task_by_id(self, task_id: int) -> Optional[Dict]:
        """Получает задачу по ID"""
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT id, description, deadline, payment, category_id, 
                           author_username, status, executor_username
                    FROM tasks 
                    WHERE id = ?
                """, (task_id,))
                row = cursor.fetchone()
                if row:
                    return {
                        "id": row[0],
                        "description": row[1],
                        "deadline": row[2],
                        "payment": row[3],
                        "category_id": row[4],
                        "author_username": row[5],
                        "status": row[6],
                        "executor_username": row[7]
                    }
                return None

    def main(self, page: ft.Page):
        self.page = page
        self._setup_page()
        self._show_login_screen()

    def _setup_page(self):
        self.page.title = "ProFind"
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.padding = 0
        self.page.bgcolor = "#9DAFA1"
        self.page.vertical_alignment = ft.MainAxisAlignment.CENTER
        self.page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    def _on_date_selected(self, e):
        """Сохраняет выбранную дату в UI и ISO для БД"""
        if hasattr(self, 'deadline_display') and e.control.value:
            selected_date = e.control.value
            self.deadline_display.value = selected_date.strftime("%d.%m.%Y")
            self.deadline_iso = selected_date.strftime("%Y-%m-%d")
            self.page.update()

    def _navigate_to(self, screen_method: Callable, *args):
        screen_method(*args)

    def _create_back_button(self, target_screen: Callable, text: str = "Назад", width: int = 300) -> ft.ElevatedButton:
        return ft.ElevatedButton(
            text=text,
            icon=ft.Icons.ARROW_BACK,
            width=width,
            height=55,
            bgcolor="#364238",
            color="#9B8368",
            style=ft.ButtonStyle(text_style=ft.TextStyle(size=17)),
            on_click=lambda e: self._navigate_to(target_screen)
        )

    def _show_snackbar(self, message: str, color: str = "#352E26"):
        is_error = any(word in message.lower() for word in [
            "ошибка", "неверное", "не совпадают", "не существует", 
            "уже существует", "заполните", "минимум"
        ])
        
        if is_error:
            def close_dialog(e):
                dialog.open = False
                self.page.update()
            
            dialog = ft.AlertDialog(
                modal=True,
                title=ft.Row([
                    ft.Icon(ft.Icons.ERROR, color="#FF6B6B", size=24),
                    ft.Text("Ошибка", size=18, color="#352E26", weight=ft.FontWeight.BOLD),
                ], spacing=10),
                content=ft.Text(message, size=16, color="#352E26"),
                actions=[
                    ft.TextButton(
                        "OK",
                        on_click=close_dialog,
                        style=ft.ButtonStyle(color="#364238"),
                    ),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            self.page.dialog = dialog
            dialog.open = True
            self.page.update()
        else:
            if hasattr(self.page, 'snack_bar') and self.page.snack_bar:
                try:
                    self.page.snack_bar.open = False
                except:
                    pass
            
            snackbar = ft.SnackBar(
                content=ft.Row([
                    ft.Icon(ft.Icons.INFO, color=color),
                    ft.Text(message, size=16, color=color),
                ], spacing=10),
                bgcolor="#9DAFA1",
                duration=4000,
                show_close_icon=True,
            )
            self.page.snack_bar = snackbar
            snackbar.open = True
            self.page.update()

    def _toggle_burger_menu(self, e=None):
        self.burger_menu_open = not self.burger_menu_open
        self._update_burger_menu()

    def _close_burger_menu(self, e=None):
        if self.burger_menu_open:
            self.burger_menu_open = False
            self._update_burger_menu()

    def _update_burger_menu(self):
        if hasattr(self, 'burger_menu_content'):
            self.burger_menu_content.visible = self.burger_menu_open
            self.page.update()

    def _create_burger_menu(self) -> tuple[ft.Container, ft.Container]:
        unread_count = 0
        if self.current_user:
            unread_count = self._get_unread_notifications_count(self.current_user)
        
        notifications_text = "Уведомления"
        if unread_count > 0:
            notifications_text = f"Уведомления ({unread_count})"
        
        burger_button = ft.Container(
            content=ft.Icon(ft.Icons.MENU, size=30, color="#352E26"),
            padding=10,
            on_click=self._toggle_burger_menu,
            top=20,
            left=20,
        )
        menu_items = [
            (ft.Icons.SEARCH, "Найти задания", self._show_categories_screen),
            (ft.Icons.ADD_TASK, "Создать задание", self._show_create_task_screen),
            (ft.Icons.NOTIFICATIONS, notifications_text, self._show_notifications_screen),
            (ft.Icons.MESSAGE, "Сообщения", self._show_messages_screen),
            (ft.Icons.WORK, "Мои проекты", self._show_my_projects_screen),
            (ft.Icons.PERSON, "Профиль", self._show_profile_screen),
            (ft.Icons.INFO, "О приложении", self._show_about_screen),
        ]
        menu_controls = [
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.PERSON, size=24, color="#352E26"),
                    ft.Column([
                        ft.Text(self.current_user or "Гость", size=16, color="#352E26", weight=ft.FontWeight.BOLD),
                        ft.Text("Мой профиль", size=12, color="#352E26"),
                    ], spacing=0),
                ], spacing=10),
                padding=15,
                bgcolor="#7C7154",
                border_radius=10,
                width=250
            ),
            ft.Container(height=10)
        ]
        for icon, text, action in menu_items:
            menu_controls.extend([
                ft.Container(
                    content=ft.Row([
                        ft.Icon(icon, size=20, color="#352E26"),
                        ft.Text(text, size=16, color="#352E26"),
                    ], spacing=15),
                    padding=12,
                    border_radius=8,
                    bgcolor="#7C7154",
                    width=250,
                    on_click=lambda e, act=action: [act(), self._close_burger_menu()]
                ),
                ft.Container(height=5)
            ])
        menu_controls.extend([
            ft.Container(height=10),
            ft.Divider(color="#7C7154", height=2),
            ft.Container(height=10),
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.LOGOUT, size=20, color="#9B8368"),
                    ft.Text("Выйти", size=16, color="#9B8368"),
                ], spacing=15),
                padding=12,
                border_radius=8,
                bgcolor="#364238",
                width=250,
                on_click=lambda e: [self._logout(), self._close_burger_menu()]
            ),
            ft.Container(height=10),
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.APPS, size=16, color="#352E26"),
                    ft.Text("ProFind v2.0.0", size=12, color="#352E26"),
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=5),
                padding=8,
                width=250
            ),
        ])
        burger_menu_content = ft.Container(
            content=ft.Column(controls=menu_controls),
            bgcolor="#9DAFA1",
            padding=15,
            border_radius=12,
            border=ft.border.all(2, "#7C7154"),
            width=280,
            top=60,
            left=20,
            visible=False
        )
        return burger_button, burger_menu_content

    def _logout(self):
        self.current_user = None
        self.user_profile = None
        self.current_chat_user = None
        self._show_login_screen()

    def _validate_credentials(self, username: str, password: str) -> bool:
        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM users WHERE username = ? AND password = ?", (username, password))
                return cursor.fetchone() is not None

    def _login(self, e):
        username = self.login_username_field.value.strip()
        password = self.login_password_field.value
        if not username or not password:
            self._show_snackbar("Заполните все поля")
            return
        
        # Используем отдельное подключение для проверки логина
        try:
            if self._validate_credentials(username, password):
                self.current_user = username
                self.user_profile = self._get_user_profile(username)
                self._show_snackbar(f"Добро пожаловать, {username}!")
                self._show_main_screen()
            else:
                self._show_snackbar("Неверное имя пользователя или пароль")
        except Exception as ex:
            self._show_snackbar(f"Ошибка при входе: {str(ex)}")
            print("Login error:", ex)

    def _register(self, e):
        username = self.reg_username_field.value.strip()
        password = self.reg_password_field.value
        confirm_password = self.reg_confirm_password_field.value
        if not all([username, password, confirm_password]):
            self._show_snackbar("Заполните все поля")
            return
        if len(password) < 6:
            self._show_snackbar("Пароль должен содержать минимум 6 символов")
            return
        if password != confirm_password:
            self._show_snackbar("Пароли не совпадают")
            return
        try:
            with self.db_lock:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
                    cursor.execute("INSERT INTO profiles (username) VALUES (?)", (username,))
                    conn.commit()
            self._show_snackbar("Регистрация успешна! Теперь вы можете войти.")
            self._show_login_screen()
        except sqlite3.IntegrityError:
            self._show_snackbar("Пользователь с таким именем уже существует")
        except Exception as ex:
            self._show_snackbar(f"Ошибка при регистрации: {str(ex)}")
            print("Register error:", ex)

    def _toggle_category_dropdown(self, e=None):
        self.category_dropdown_open = not self.category_dropdown_open
        self._update_category_dropdown()

    def _select_category(self, category: str):
        self.selected_category = category
        self.category_dropdown_open = False
        self._update_category_dropdown()

    def _update_category_dropdown(self):
        if hasattr(self, 'category_button') and hasattr(self, 'dropdown_list'):
            button_text = self.selected_category if self.selected_category else "Категории"
            arrow_icon = ft.Icons.KEYBOARD_ARROW_UP if self.category_dropdown_open else ft.Icons.KEYBOARD_ARROW_DOWN
            self.category_button.content = ft.Row(
                controls=[
                    ft.Icon(ft.Icons.CATEGORY, size=20, color="#352E26"),
                    ft.Text(button_text, size=17, color="#352E26", width=420),
                    ft.Icon(arrow_icon, size=20, color="#352E26")
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
            )
            self.dropdown_list.visible = self.category_dropdown_open
            self.page.update()

    def _create_category_dropdown(self):
        category_icons = {
            "Ремонт и строительство": ft.Icons.BUILD,
            "IT и технологии": ft.Icons.COMPUTER,
            "Красота и здоровье": ft.Icons.SPA,
            "Образование и репетиторство": ft.Icons.SCHOOL,
            "Транспорт и перевозки": ft.Icons.DIRECTIONS_CAR,
            "Уборка и клининг": ft.Icons.CLEANING_SERVICES,
            "Фото и видео": ft.Icons.CAMERA_ALT,
            "Ремонт техники": ft.Icons.BUILD_CIRCLE,
            "Юридические услуги": ft.Icons.GAVEL,
            "Маркетинг и дизайн": ft.Icons.DESIGN_SERVICES
        }
        self.category_button = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.CATEGORY, size=20, color="#352E26"),
                    ft.Text("Категории", size=17, color="#352E26", width=420),
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=20, color="#352E26")
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN
            ),
            padding=12,
            bgcolor="#7C7154",
            border_radius=10,
            on_click=self._toggle_category_dropdown,
            height=45,
            width=500
        )
        dropdown_items = []
        for category in self._get_categories():
            icon = category_icons.get(category, ft.Icons.FOLDER)
            item = ft.Container(
                content=ft.Row([
                    ft.Icon(icon, size=18, color="#352E26"),
                    ft.Text(category, size=15, color="#352E26", width=410),
                ], spacing=10),
                padding=10,
                bgcolor="#7C7154",
                border_radius=8,
                on_click=lambda e, cat=category: self._select_category(cat),
                height=40,
                alignment=ft.alignment.center_left,
                margin=ft.margin.symmetric(vertical=3)
            )
            dropdown_items.append(item)
        self.dropdown_list = ft.Container(
            content=ft.Column(
                controls=dropdown_items,
                spacing=6,
                scroll=ft.ScrollMode.ADAPTIVE,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor="#9DAFA1",
            padding=8,
            border_radius=8,
            border=ft.border.all(2, "#7C7154"),
            width=500,
            height=200,
            visible=False,
            alignment=ft.alignment.center,
        )
        return self.category_button, self.dropdown_list

    def _create_base_screen(self, content: ft.Control):
        self.page.clean()
        self.burger_menu_open = False
        burger_button, burger_menu_content = self._create_burger_menu()
        self.burger_button = burger_button
        self.burger_menu_content = burger_menu_content
        main_content = ft.Container(content=content, alignment=ft.alignment.center, expand=True)
        full_stack = ft.Stack([main_content, self.burger_button, self.burger_menu_content], expand=True)

        def _global_click_handler(e):
            if self.category_dropdown_open:
                self.category_dropdown_open = False
                self._update_category_dropdown()
            if self.burger_menu_open:
                self.burger_menu_open = False
                self._update_burger_menu()

        self.page.on_click = _global_click_handler
        self.page.add(full_stack)

    def _show_login_screen(self):
        self.page.clean()
        style_args = {
            "border_color": "#7C7154",
            "bgcolor": "#7C7154",
            "color": "#FFFFFF",
            "border_radius": 10,
            "width": 380,
            "height": 55,
            "label_style": ft.TextStyle(size=14),
            "text_size": 14
        }
        self.login_username_field = ft.TextField(label="Имя или Почта", **style_args)
        self.login_password_field = ft.TextField(label="Пароль", password=True, can_reveal_password=True, **style_args)
        login_content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=40, color="#352E26"),
                ft.Text("ProFind", size=34, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Text("Вход", size=26, color="#352E26"),
            ft.Container(height=25),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.PERSON, size=24, color="#352E26"), ft.Text("Имя или Почта", size=14, color="#352E26")]), padding=ft.padding.only(left=15), width=380),
            self.login_username_field,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.LOCK, size=24, color="#352E26"), ft.Text("Пароль", size=14, color="#352E26")]), padding=ft.padding.only(left=15), width=380),
            self.login_password_field,
            ft.Container(height=25),
            ft.ElevatedButton("Войти", width=380, height=55, bgcolor="#364238", color="#9B8368", icon=ft.Icons.LOGIN,
                              style=ft.ButtonStyle(text_style=ft.TextStyle(size=16)), on_click=self._login),
            ft.Container(height=20),
            ft.Row([
                ft.Text("Нет профиля? ", size=14, color="#352E26"),
                ft.TextButton("Регистрация", icon=ft.Icons.PERSON_ADD,
                              on_click=lambda e: self._show_register_screen(),
                              style=ft.ButtonStyle(color="#352E26", text_style=ft.TextStyle(size=14)))
            ], alignment=ft.MainAxisAlignment.CENTER)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER)
        self.page.add(ft.Container(content=login_content, alignment=ft.alignment.center, expand=True))

    def _show_register_screen(self):
        self.page.clean()
        style_args = {
            "border_color": "#7C7154",
            "bgcolor": "#7C7154",
            "color": "#FFFFFF",
            "border_radius": 10,
            "width": 380,
            "height": 55,
            "label_style": ft.TextStyle(size=14),
            "text_size": 14
        }
        self.reg_username_field = ft.TextField(label="Имя/Почта", **style_args)
        self.reg_password_field = ft.TextField(label="Придумайте пароль", password=True, can_reveal_password=True,
                                               **style_args)
        self.reg_confirm_password_field = ft.TextField(label="Повторите пароль", password=True,
                                                        can_reveal_password=True, **style_args)
        register_content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=40, color="#352E26"),
                ft.Text("ProFind", size=34, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Text("Регистрация", size=26, color="#352E26"),
            ft.Container(height=25),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.PERSON, size=24, color="#352E26"), ft.Text("Имя/Почта", size=14, color="#352E26")]), padding=ft.padding.only(left=15), width=380),
            self.reg_username_field,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.LOCK, size=24, color="#352E26"), ft.Text("Придумайте пароль", size=14, color="#352E26")]), padding=ft.padding.only(left=15), width=380),
            self.reg_password_field,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.LOCK_OUTLINE, size=24, color="#352E26"), ft.Text("Повторите пароль", size=14, color="#352E26")]), padding=ft.padding.only(left=15), width=380),
            self.reg_confirm_password_field,
            ft.Container(height=25),
            ft.ElevatedButton("Регистрация", width=380, height=55, bgcolor="#364238", color="#9B8368",
                              icon=ft.Icons.APP_REGISTRATION, style=ft.ButtonStyle(text_style=ft.TextStyle(size=16)),
                              on_click=self._register),
            ft.Container(height=20),
            self._create_back_button(self._show_login_screen)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER)
        self.page.add(ft.Container(content=register_content, alignment=ft.alignment.center, expand=True))

    def _show_main_screen(self):
        content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=40, color="#352E26"),
                ft.Text("ProFind", size=34, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Text("С чем вам помочь?", size=28, color="#352E26"),
            ft.Text("Выберите следующий шаг", size=20, color="#352E26"),
            ft.Container(height=40),
            ft.Container(
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.ADD_TASK, size=28, color="#352E26"),
                            ft.Text("Создать задание", size=22, color="#352E26")], spacing=10,
                           alignment=ft.MainAxisAlignment.CENTER),
                    ft.Text("Заказать услугу и найти специалиста", size=14, color="#352E26"),
                ], spacing=8),
                width=400,
                height=100,
                bgcolor="#7C7154",
                border_radius=12,
                padding=20,
                alignment=ft.alignment.center,
                ink=True,
                on_click=lambda e: self._show_create_task_screen()
            ),
            ft.Container(height=30),
            ft.Container(
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.WORK, size=28, color="#352E26"),
                            ft.Text("Стать исполнителем", size=22, color="#352E26")], spacing=10,
                           alignment=ft.MainAxisAlignment.CENTER),
                    ft.Text("Найти заказы и начать зарабатывать", size=14, color="#352E26"),
                ], spacing=8),
                width=400,
                height=100,
                bgcolor="#7C7154",
                border_radius=12,
                padding=20,
                alignment=ft.alignment.center,
                ink=True,
                on_click=lambda e: self._show_categories_screen()
            ),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER)
        self._create_base_screen(content)

    def _show_create_task_screen(self):
        if self.date_picker is None:
            self.date_picker = ft.DatePicker(
                on_change=self._on_date_selected,
                first_date=datetime.datetime.now(),
                last_date=datetime.datetime(2030, 12, 31)
            )
            self.page.overlay.append(self.date_picker)
            self.page.update()

        self.selected_category = None
        self.category_dropdown_open = False
        style_args = {
            "border_color": "#7C7154",
            "bgcolor": "#7C7154",
            "color": "#FFFFFF",
            "border_radius": 10,
            "width": 500
        }
        self.task_description_field = ft.TextField(label="Описание задачи", multiline=True, min_lines=3, max_lines=4,
                                                   height=90, **style_args)
        self.task_payment_field = ft.TextField(label="Оплата (руб)", **style_args)

        self.deadline_display = ft.Text("Выберите дату", size=16, color="#FFFFFF", weight=ft.FontWeight.W_500)
        self.deadline_iso = None
        
        def open_date_picker(e):
            self.page.open(self.date_picker)
        
        self.deadline_container = ft.Container(
            content=ft.Row([
                ft.Icon(ft.Icons.CALENDAR_TODAY, size=20, color="#FFFFFF"),
                self.deadline_display,
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            padding=15,
            bgcolor="#7C7154",
            border_radius=10,
            width=500,
            height=55,
            on_click=open_date_picker,
            ink=True,
        )

        category_button, dropdown_list = self._create_category_dropdown()
        self.dropdown_list = dropdown_list

        main_column = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=36, color="#352E26"),
                ft.Text("ProFind", size=32, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Row([
                ft.Icon(ft.Icons.ADD_TASK, size=28, color="#352E26"),
                ft.Text("Создать задание", size=24, color="#352E26"),
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("Опишите вашу задачу", size=18, color="#352E26"),
            ft.Container(height=20),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.CATEGORY, size=22, color="#352E26"),
                                         ft.Text("Категория", size=18, color="#352E26")], spacing=10),
                        padding=ft.padding.only(left=10), width=500),
            category_button,
            self.dropdown_list,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.DESCRIPTION, size=22, color="#352E26"),
                                         ft.Text("Описание задачи", size=18, color="#352E26")], spacing=10),
                        padding=ft.padding.only(left=10), width=500),
            self.task_description_field,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.CALENDAR_TODAY, size=22, color="#352E26"),
                                         ft.Text("Дедлайн", size=18, color="#352E26")], spacing=10),
                        padding=ft.padding.only(left=10), width=500),
            self.deadline_container,
            ft.Container(height=15),
            ft.Container(content=ft.Row([ft.Icon(ft.Icons.ATTACH_MONEY, size=22, color="#352E26"),
                                         ft.Text("Оплата", size=18, color="#352E26")], spacing=10),
                        padding=ft.padding.only(left=10), width=500),
            self.task_payment_field,
            ft.Container(height=25),
            ft.ElevatedButton("Опубликовать", width=500, height=55, bgcolor="#364238", color="#9B8368",
                              icon=ft.Icons.PUBLISH, style=ft.ButtonStyle(text_style=ft.TextStyle(size=17)),
                              on_click=self._handle_publish_task),
            ft.Container(height=15),
            self._create_back_button(self._show_main_screen, "Назад", 400)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
            scroll=ft.ScrollMode.ADAPTIVE)

        self._create_base_screen(ft.Container(content=main_column, alignment=ft.alignment.center, expand=True))

    def _handle_publish_task(self, e):
        description = self.task_description_field.value.strip()
        deadline = getattr(self, 'deadline_iso', None)
        payment = self.task_payment_field.value.strip()

        if not deadline or not description or not payment:
            self._show_snackbar("Заполните все поля")
            return
        if not self.selected_category:
            self._show_snackbar("Выберите категорию")
            return

        try:
            self._publish_task(description, deadline, payment, self.selected_category)
            new_count = self.user_profile["tasks_created"] + 1
            self._update_user_profile({"tasks_created": new_count})
            self.user_profile["tasks_created"] = new_count
            self._show_snackbar(f"Задание опубликовано в '{self.selected_category}'!")
            self._show_main_screen()
        except Exception as ex:
            self._show_snackbar("Ошибка при сохранении задания")
            print("DB error:", ex)

    def _show_categories_screen(self):
        category_icons = {
            "Ремонт и строительство": ft.Icons.BUILD,
            "IT и технологии": ft.Icons.COMPUTER,
            "Красота и здоровье": ft.Icons.SPA,
            "Образование и репетиторство": ft.Icons.SCHOOL,
            "Транспорт и перевозки": ft.Icons.DIRECTIONS_CAR,
            "Уборка и клининг": ft.Icons.CLEANING_SERVICES,
            "Фото и видео": ft.Icons.CAMERA_ALT,
            "Ремонт техники": ft.Icons.BUILD_CIRCLE,
            "Юридические услуги": ft.Icons.GAVEL,
            "Маркетинг и дизайн": ft.Icons.DESIGN_SERVICES
        }
        category_buttons = []
        for category in self._get_categories():
            icon = category_icons.get(category, ft.Icons.FOLDER)
            btn = ft.Container(
                content=ft.Column([
                    ft.Row([ft.Icon(icon, size=22, color="#352E26"), ft.Text(category, size=18, color="#352E26", text_align=ft.TextAlign.CENTER)], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
                    ft.Text("Выбрать категорию", size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
                ], spacing=5),
                width=350,
                height=70,
                bgcolor="#7C7154",
                border_radius=12,
                padding=15,
                alignment=ft.alignment.center,
                ink=True,
                on_click=lambda e, cat=category: self._show_works_screen(cat),
                margin=ft.margin.symmetric(vertical=5)
            )
            category_buttons.append(btn)
        category_grid = []
        for i in range(0, len(category_buttons), 2):
            row = ft.Row(category_buttons[i:i + 2], alignment=ft.MainAxisAlignment.CENTER, spacing=20)
            category_grid.append(row)
            category_grid.append(ft.Container(height=10))
        content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=32, color="#352E26"),
                ft.Text("ProFind", size=28, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Text("Выберите категорию", size=24, color="#352E26"),
            ft.Text("В какой области вы хотите работать?", size=16, color="#352E26"),
            ft.Container(height=30),
            *category_grid,
            ft.Container(height=30),
            self._create_back_button(self._show_main_screen)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, scroll=ft.ScrollMode.ADAPTIVE)
        self._create_base_screen(content)

    def _show_works_screen(self, category: str):
        tasks = self._get_tasks_by_category(category)
        works = [f"{task_id}__{desc} — {payment} руб." for task_id, desc, payment, author in tasks] or [
            "Пока нет созданных заданий в этой категории"]
        
        work_cards = []
        for work in works:
            if work == "Пока нет созданных заданий в этой категории":
                work_card = ft.Container(
                    content=ft.Column([
                        ft.Row([ft.Icon(ft.Icons.ASSIGNMENT, size=22, color="#352E26"),
                                ft.Text(work, size=18, color="#352E26", width=300)], spacing=10),
                    ], spacing=10),
                    width=400,
                    padding=20,
                    bgcolor="#7C7154",
                    border_radius=12,
                    margin=ft.margin.only(bottom=15)
                )
            else:
                parts = work.split("__")
                if len(parts) == 2:
                    task_id = parts[0]
                    work_info = parts[1]
                    work_card = ft.Container(
                        content=ft.Column([
                            ft.Row([ft.Icon(ft.Icons.ASSIGNMENT, size=22, color="#352E26"),
                                    ft.Text(work_info, size=18, color="#352E26", width=300)], spacing=10),
                            ft.ElevatedButton("Выбрать", width=200, height=50, bgcolor="#364238", color="#9B8368",
                                            icon=ft.Icons.CHECK_CIRCLE, on_click=lambda e, tid=task_id: self._work_selected(tid))
                        ], spacing=10),
                        width=400,
                        padding=20,
                        bgcolor="#7C7154",
                        border_radius=12,
                        margin=ft.margin.only(bottom=15)
                    )
                else:
                    continue
            work_cards.append(work_card)
        
        content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=32, color="#352E26"),
                ft.Text("ProFind", size=28, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Row([
                ft.Icon(ft.Icons.FOLDER, size=28, color="#352E26"),
                ft.Text(f"Категория: {category}", size=24, color="#352E26"),
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ft.Container(height=20),
            *work_cards,
            ft.Container(height=20),
            self._create_back_button(self._show_categories_screen, "Назад к категориям", 300)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
            scroll=ft.ScrollMode.ADAPTIVE)
        self._create_base_screen(content)

    def _work_selected(self, task_id_str: str):
        try:
            task_id = int(task_id_str)
            
            task = self._get_task_by_id(task_id)
            if not task:
                self._show_snackbar("Задание не найдено")
                return
            
            if task['status'] != 'active':
                self._show_snackbar("Задание уже занято или не активно")
                return

            if task['author_username'] == self.current_user:
                self._show_snackbar("Вы не можете взять свое же задание")
                return

            with self.db_lock:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE tasks
                        SET executor_username = ?, status = 'in_progress'
                        WHERE id = ?
                    """, (self.current_user, task_id))

                    cursor.execute("""
                        UPDATE profiles
                        SET is_executor = 1
                        WHERE username = ?
                    """, (self.current_user,))
                    conn.commit()

            self._create_notification(
                username=task['author_username'],
                notification_type="task_taken",
                title="Ваше задание взяли",
                message=f"Пользователь {self.current_user} взял ваше задание '{task['description'][:50]}...'",
                related_id=task_id
            )

            self.user_profile["is_executor"] = True

            self._show_snackbar(f"Вы взяли задание: {task['description']}")
            self._show_my_projects_screen()

        except ValueError:
            self._show_snackbar("Ошибка формата ID задания")
        except Exception as ex:
            self._show_snackbar("Ошибка при взятии задания")
            print("Work select error:", ex)

    def _format_phone_display(self, phone):
        """Форматирует номер телефона для отображения"""
        if not phone:
            return "Нажмите, чтобы добавить номер телефона"
        
        # Убираем +7 для отображения
        if phone.startswith("+7"):
            digits = phone[2:]
            if len(digits) == 10:
                return f"+7 ({digits[0:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:10]}"
        
        return phone

    def _show_profile_screen(self):
        self.profile_edit_mode = False
        
        profile = self.user_profile
        
        # Контейнер "О себе"
        about_view = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.INFO, size=22, color="#352E26"),
                ft.Text("О себе", size=18, color="#352E26", weight=ft.FontWeight.BOLD)
            ], spacing=10),
            ft.Text(profile['about'] or "Нажмите, чтобы добавить информацию о себе", 
                   size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
        ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        
        about_container = ft.Container(
            content=ft.Stack([
                ft.Container(
                    content=about_view,
                    padding=15,
                    width=350,
                ),
                ft.Container(
                    content=ft.Icon(
                        ft.Icons.EDIT,
                        size=20,
                        color="#352E26"
                    ),
                    bottom=5,
                    right=5,
                    padding=5,
                )
            ]),
            width=350,
            height=150,
            bgcolor="#7C7154",
            border_radius=12,
            margin=ft.margin.only(bottom=15),
            ink=True,
            on_click=lambda e: self._enter_edit_mode("about")
        )
        
        # Контейнер "Телефон"
        phone_view = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.PHONE, size=22, color="#352E26"),
                ft.Text("Телефон", size=18, color="#352E26", weight=ft.FontWeight.BOLD)
            ], spacing=10),
            ft.Text(self._format_phone_display(profile['phone']), 
                   size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
        ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        
        phone_container = ft.Container(
            content=ft.Stack([
                ft.Container(
                    content=phone_view,
                    padding=15,
                    width=350,
                ),
                ft.Container(
                    content=ft.Icon(
                        ft.Icons.EDIT,
                        size=20,
                        color="#352E26"
                    ),
                    bottom=5,
                    right=5,
                    padding=5,
                )
            ]),
            width=350,
            height=150,
            bgcolor="#7C7154",
            border_radius=12,
            margin=ft.margin.only(bottom=15),
            ink=True,
            on_click=lambda e: self._enter_edit_mode("phone")
        )
        
        content = ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Icon(ft.Icons.APPS, size=28, color="#352E26"),
                            ft.Text("ProFind", size=24, color="#352E26", weight=ft.FontWeight.BOLD)
                        ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
                        ft.Container(height=20),
                        ft.Container(
                            content=ft.Column([
                                ft.Row([
                                    ft.Icon(ft.Icons.TASK_ALT, size=32, color="#352E26"),
                                    ft.Text(f"{profile['tasks_created']}", size=32, color="#352E26", weight=ft.FontWeight.BOLD)
                                ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
                                ft.Text("Заданий создано", size=16, color="#352E26", text_align=ft.TextAlign.CENTER),
                            ], spacing=5, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                            width=350,
                            padding=20,
                            bgcolor="#7C7154",
                            border_radius=12,
                            margin=ft.margin.only(bottom=15)
                        ),
                        about_container,
                        phone_container,
                        ft.Row([
                            ft.Container(
                                content=ft.Column([
                                    ft.Row([
                                        ft.Icon(ft.Icons.STAR, size=28, color="#352E26"),
                                        ft.Text(f"{profile['reviews']}", size=24, color="#352E26", weight=ft.FontWeight.BOLD)
                                    ], spacing=5, alignment=ft.MainAxisAlignment.CENTER),
                                    ft.Text("Отзывы", size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
                                ], spacing=5, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                width=170,
                                padding=15,
                                bgcolor="#7C7154",
                                border_radius=12,
                            ),
                        ], alignment=ft.MainAxisAlignment.CENTER, spacing=20, width=350),
                        ft.Container(height=15),
                        ft.Container(
                            content=ft.ElevatedButton(
                                text="Стать исполнителем" if not profile['is_executor'] else "Вы — исполнитель",
                                width=350,
                                height=55,
                                bgcolor="#364238" if not profile['is_executor'] else "#7C7154",
                                color="#9B8368" if not profile['is_executor'] else "#352E26",
                                icon=ft.Icons.WORK if not profile['is_executor'] else ft.Icons.VERIFIED_USER,
                                style=ft.ButtonStyle(text_style=ft.TextStyle(size=17, weight=ft.FontWeight.BOLD)),
                                on_click=self._become_executor if not profile['is_executor'] else None
                            ),
                            margin=ft.margin.only(bottom=20)
                        ),
                        ft.Container(
                            content=self._create_back_button(self._show_main_screen, "Назад", 350),
                            margin=ft.margin.only(bottom=10)
                        ),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15, scroll=ft.ScrollMode.ADAPTIVE),
                    alignment=ft.alignment.center,
                    expand=True
                )
            ], alignment=ft.MainAxisAlignment.CENTER, expand=True),
            alignment=ft.alignment.center,
            expand=True
        )
        self._create_base_screen(content)
    
    def _enter_edit_mode(self, field_type: str):
        """Включает режим редактирования для выбранного поля"""
        self.profile_edit_mode = True
        self.profile_edit_type = field_type  # 'about' или 'phone'
        self._show_profile_edit_screen()
    
    def _show_profile_edit_screen(self):
        """Показывает экран редактирования информации"""
        profile = self.user_profile
        
        if self.profile_edit_type == "about":
            title = "Редактирование информации о себе"
            hint_text = "Напишите о себе..."
            field_label = "О себе"
            icon = ft.Icons.INFO
            current_value = profile['about'] or ""
            
            self.profile_edit_field = ft.TextField(
                value=current_value,
                multiline=True,
                min_lines=3,
                max_lines=5,
                bgcolor="#7C7154",
                color="#FFFFFF",
                border_color="#9DAFA1",
                border_radius=10,
                width=350,
                text_size=14,
                hint_text=hint_text
            )
            
        elif self.profile_edit_type == "phone":
            title = "Редактирование номера телефона"
            field_label = "Телефон"
            icon = ft.Icons.PHONE
            
            # Получаем текущий номер (без +7, если он уже есть)
            current_phone = profile['phone'] or ""
            if current_phone.startswith("+7"):
                digits_only = current_phone[2:]  # Убираем +7
            elif current_phone.startswith("8"):
                digits_only = current_phone[1:]  # Убираем 8
            elif current_phone.startswith("7"):
                digits_only = current_phone[1:]  # Убираем 7
            else:
                digits_only = current_phone
            
            # Убираем все нецифровые символы
            digits_only = ''.join(filter(str.isdigit, digits_only))
            
            # Ограничиваем до 10 цифр
            if len(digits_only) > 10:
                digits_only = digits_only[:10]
            
            self.profile_edit_field = ft.TextField(
                value=digits_only,
                multiline=False,
                bgcolor="#7C7154",
                color="#FFFFFF",
                border_color="#9DAFA1",
                border_radius=10,
                width=350,
                text_size=14,
                hint_text="Введите 10 цифр номера",
                prefix_text="+7",
                prefix_style=ft.TextStyle(color="#FFFFFF", size=14),
                counter_text=f"{len(digits_only)}/10 цифр",
                counter_style=ft.TextStyle(color="#FFFFFF", size=12),
                max_length=10,  # Максимум 10 цифр (без +7)
                keyboard_type=ft.KeyboardType.NUMBER,
                input_filter=ft.InputFilter(
                    regex_string=r"[0-9]",  # Только цифры
                    allow=True
                ),
                on_change=self._validate_phone_input
            )
            
            # Дополнительный текст с примером
            example_text = ft.Text(
                "Пример: +7 999 123 45 67",
                size=12,
                color="#352E26",
                italic=True
            )
        else:
            return
        
        content = ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Icon(ft.Icons.APPS, size=28, color="#352E26"),
                            ft.Text("ProFind", size=24, color="#352E26", weight=ft.FontWeight.BOLD)
                        ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
                        ft.Container(height=20),
                        ft.Text(title, size=20, color="#352E26", weight=ft.FontWeight.BOLD),
                        ft.Container(height=15),
                        ft.Container(
                            content=ft.Column([
                                ft.Row([
                                    ft.Icon(icon, size=22, color="#352E26"),
                                    ft.Text(field_label, size=18, color="#352E26", weight=ft.FontWeight.BOLD)
                                ], spacing=10),
                                self.profile_edit_field,
                                example_text if self.profile_edit_type == "phone" else ft.Container(height=0),
                            ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                            width=350,
                            padding=20,
                            bgcolor="#7C7154",
                            border_radius=12,
                            margin=ft.margin.only(bottom=15)
                        ),
                        ft.Container(height=15),
                        ft.Row([
                            ft.ElevatedButton(
                                "Сохранить",
                                width=160,
                                height=50,
                                bgcolor="#4CAF50",
                                color="#FFFFFF",
                                icon=ft.Icons.SAVE,
                                style=ft.ButtonStyle(text_style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD)),
                                on_click=self._save_profile_info
                            ),
                            ft.ElevatedButton(
                                "Отмена",
                                width=160,
                                height=50,
                                bgcolor="#F44336",
                                color="#FFFFFF",
                                icon=ft.Icons.CANCEL,
                                style=ft.ButtonStyle(text_style=ft.TextStyle(size=16, weight=ft.FontWeight.BOLD)),
                                on_click=self._cancel_edit_profile
                            ),
                        ], spacing=20, alignment=ft.MainAxisAlignment.CENTER),
                        ft.Container(height=20),
                        self._create_back_button(self._show_profile_screen, "Назад к профилю", 350),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15, scroll=ft.ScrollMode.ADAPTIVE),
                    alignment=ft.alignment.center,
                    expand=True
                )
            ], alignment=ft.MainAxisAlignment.CENTER, expand=True),
            alignment=ft.alignment.center,
            expand=True
        )
        self._create_base_screen(content)
    
    def _validate_phone_input(self, e):
        """Валидация ввода номера телефона"""
        value = e.control.value
        
        # Удаляем все нецифровые символы
        digits = ''.join(filter(str.isdigit, value))
        
        # Ограничиваем до 10 цифр
        if len(digits) > 10:
            digits = digits[:10]
        
        # Обновляем значение поля
        e.control.value = digits
        
        # Обновляем счетчик
        e.control.counter_text = f"{len(digits)}/10 цифр"
        
        # Если введены все 10 цифр, показываем отформатированный номер
        if len(digits) == 10:
            formatted = self._format_phone_number(digits)
            e.control.suffix_text = f"  →  {formatted}"
            e.control.suffix_style = ft.TextStyle(color="#9B8368", size=12)
        else:
            e.control.suffix_text = ""
        
        self.page.update()
    
    def _format_phone_number(self, digits: str) -> str:
        """Форматирует номер телефона в читаемый вид"""
        if len(digits) != 10:
            return digits
        
        # Формат: +7 (999) 123-45-67
        return f"+7 ({digits[0:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:10]}"
    
    def _save_profile_info(self, e):
        """Сохраняет информацию в базу данных"""
        if not self.profile_edit_type or not self.profile_edit_field:
            return
        
        new_value = self.profile_edit_field.value.strip()
        
        try:
            if self.profile_edit_type == "about":
                self._update_user_profile({"about": new_value})
                self.user_profile["about"] = new_value
                message = "Информация о себе сохранена!"
                
            elif self.profile_edit_type == "phone":
                # Обрабатываем номер телефона
                if new_value:
                    # Удаляем все нецифровые символы
                    digits = ''.join(filter(str.isdigit, new_value))
                    
                    # Проверяем длину
                    if len(digits) == 10:
                        # Сохраняем как +7XXXXXXXXXX
                        phone_with_prefix = f"+7{digits}"
                        self._update_user_profile({"phone": phone_with_prefix})
                        self.user_profile["phone"] = phone_with_prefix
                        message = "Номер телефона сохранен!"
                    elif len(digits) > 0:
                        self._show_snackbar("Номер должен содержать ровно 10 цифр")
                        return
                    else:
                        # Пустой номер
                        self._update_user_profile({"phone": ""})
                        self.user_profile["phone"] = ""
                        message = "Номер телефона удален"
                else:
                    # Пустой номер
                    self._update_user_profile({"phone": ""})
                    self.user_profile["phone"] = ""
                    message = "Номер телефона удален"
            else:
                return
            
            self._show_snackbar(message)
            
            self.profile_edit_mode = False
            self.profile_edit_type = None
            self.profile_edit_field = None
            
            self._show_profile_screen()
            
        except Exception as ex:
            self._show_snackbar("Ошибка при сохранении")
            print("Save profile info error:", ex)
    
    def _cancel_edit_profile(self, e):
        """Отменяет редактирование и возвращает к обычному виду профиля"""
        self.profile_edit_mode = False
        self.profile_edit_type = None
        self.profile_edit_field = None
        self._show_profile_screen()

    def _become_executor(self, e):
        self.user_profile["is_executor"] = True
        self._update_user_profile({"is_executor": True})
        self._show_snackbar("Поздравляем! Теперь вы исполнитель.")
        self._show_profile_screen()

    def _show_notifications_screen(self):
        notifications = self._get_user_notifications(self.current_user, self.notifications_filter)
        
        unread_count = sum(1 for n in notifications if not n["is_read"])
        total_count = len(notifications)
        
        notification_icons = {
            "new_message": ft.Icons.MESSAGE,
            "task_taken": ft.Icons.CHECK_CIRCLE,
            "task_completed": ft.Icons.DONE_ALL,
        }
        
        notification_colors = {
            "new_message": "#2196F3",  # Синий
            "task_taken": "#4CAF50",   # Зеленый
            "task_completed": "#8BC34A",
        }
        
        filter_buttons = ft.Row([
            ft.ElevatedButton(
                "Все", 
                width=100, 
                bgcolor="#364238" if self.notifications_filter == "all" else "#7C7154",
                on_click=lambda e: self._filter_notifications("all")
            ),
            ft.ElevatedButton(
                "Непрочитанные", 
                width=120, 
                bgcolor="#364238" if self.notifications_filter == "unread" else "#7C7154",
                on_click=lambda e: self._filter_notifications("unread")
            ),
            ft.ElevatedButton(
                "Сообщения", 
                width=120, 
                bgcolor="#364238" if self.notifications_filter == "messages" else "#7C7154",
                on_click=lambda e: self._filter_notifications("messages")
            ),
            ft.ElevatedButton(
                "Задания", 
                width=120, 
                bgcolor="#364238" if self.notifications_filter == "tasks" else "#7C7154",
                on_click=lambda e: self._filter_notifications("tasks")
            ),
        ], alignment=ft.MainAxisAlignment.CENTER, spacing=10)
        
        notification_items = []
        
        if notifications:
            for notif in notifications:
                icon = notification_icons.get(notif["type"], ft.Icons.NOTIFICATIONS)
                color = notification_colors.get(notif["type"], "#7C7154")
                
                notification_item = ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Container(
                                content=ft.Icon(icon, size=20, color="#FFFFFF"),
                                bgcolor=color,
                                padding=5,
                                border_radius=20,
                            ),
                            ft.Column([
                                ft.Text(notif["title"], 
                                       size=16, 
                                       color="#352E26", 
                                       weight=ft.FontWeight.BOLD if not notif["is_read"] else None),
                                ft.Text(notif["message"], size=14, color="#352E26"),
                            ], spacing=2, width=350),
                            ft.Column([
                                ft.Text(notif["time"], size=12, color="#352E26"),
                                ft.Container(
                                    content=ft.Text("●", size=16, color="#F44336"),
                                    visible=not notif["is_read"]
                                ) if not notif["is_read"] else ft.Container(width=0, height=0),
                            ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.END),
                        ], spacing=15, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ft.Container(height=10),
                        ft.Row([
                            ft.TextButton("Прочитано", 
                                        on_click=lambda e, nid=notif["id"]: self._mark_notification_read_and_refresh(nid)),
                            ft.TextButton("Удалить", 
                                        on_click=lambda e, nid=notif["id"]: self._delete_notification(nid)),
                        ], spacing=10)
                    ], spacing=5),
                    bgcolor="#7C7154" if notif["is_read"] else "#9DAFA1",
                    padding=15,
                    border_radius=10,
                    margin=ft.margin.only(bottom=10),
                    border=ft.border.all(2, color) if not notif["is_read"] else None,
                )
                notification_items.append(notification_item)
        else:
            notification_items.append(
                ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.NOTIFICATIONS_NONE, size=60, color="#7C7154"),
                        ft.Text("У вас пока нет уведомлений", size=20, color="#352E26"),
                        ft.Text("Здесь будут отображаться важные события", size=14, color="#352E26"),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15),
                    padding=40,
                    alignment=ft.alignment.center
                )
            )
        
        content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=36, color="#352E26"),
                ft.Text("ProFind", size=32, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            
            ft.Row([
                ft.Icon(ft.Icons.NOTIFICATIONS, size=32, color="#352E26"),
                ft.Column([
                    ft.Text("Уведомления", size=28, color="#352E26"),
                    ft.Text(f"{unread_count} новых из {total_count}", size=14, color="#352E26"),
                ], spacing=0),
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            
            ft.Container(height=20),
            
            ft.Row([
                ft.ElevatedButton(
                    "Отметить все прочитанными",
                    icon=ft.Icons.DONE_ALL,
                    on_click=self._mark_all_notifications_read
                ),
                ft.ElevatedButton(
                    "Очистить все",
                    icon=ft.Icons.DELETE,
                    bgcolor="#F44336",
                    on_click=self._clear_all_notifications
                ),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=20),
            
            ft.Container(height=20),
            filter_buttons,
            ft.Container(height=20),
            
            ft.Container(
                content=ft.Column(notification_items, scroll=ft.ScrollMode.ADAPTIVE),
                bgcolor="#9DAFA1",
                padding=15,
                border_radius=10,
                width=550,
                height=400
            ),
            
            ft.Container(height=20),
            self._create_back_button(self._show_main_screen, "Назад", 450)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
           scroll=ft.ScrollMode.ADAPTIVE)
        
        self._create_base_screen(ft.Container(content=content, alignment=ft.alignment.center, expand=True))
    
    def _filter_notifications(self, filter_type: str):
        """Фильтрует уведомления по типу"""
        self.notifications_filter = filter_type
        self._show_notifications_screen()
    
    def _mark_notification_read_and_refresh(self, notification_id: int):
        """Отмечает уведомление как прочитанное и обновляет экран"""
        self._mark_notification_read(notification_id)
        self._show_notifications_screen()

    def _show_messages_screen(self):
        self.message_search_field = ft.TextField(
            label="Поиск пользователя",
            prefix_icon=ft.Icons.SEARCH,
            bgcolor="#7C7154",
            color="#FFFFFF",
            border_color="#9DAFA1",
            border_radius=10,
            width=450,
            height=50,
            text_size=14,
            on_change=self._on_search_user_changed
        )
        
        self.search_results_container = ft.Container(
            content=ft.Column([], spacing=5),
            bgcolor="#9DAFA1",
            padding=10,
            border_radius=10,
            width=450,
            visible=False
        )
        
        chat_partners = self._get_conversation_partners()
        
        if chat_partners:
            chat_list_items = []
            for partner in chat_partners:
                messages = self._get_messages_with_user(partner)
                last_message = messages[-1][2] if messages else "Нет сообщений"
                last_message_time = messages[-1][3] if messages else ""
                time_part = last_message_time.split()[1] if ' ' in last_message_time else last_message_time
                
                chat_item = ft.Container(
                    content=ft.Row([
                        ft.Container(
                            content=ft.Icon(ft.Icons.PERSON, size=24, color="#9B8368"),
                            bgcolor="#364238",
                            padding=8,
                            border_radius=20,
                        ),
                        ft.Column([
                            ft.Text(partner, size=16, color="#352E26", weight=ft.FontWeight.BOLD),
                            ft.Text(last_message[:50] + ("..." if len(last_message) > 50 else ""), 
                                   size=14, color="#352E26"),
                        ], spacing=2, width=320),
                        ft.Column([
                            ft.Text(last_message_time.split()[0] if last_message_time else "", 
                                   size=12, color="#352E26"),
                            ft.Text(time_part, size=12, color="#352E26"),
                        ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                    ], spacing=15, alignment=ft.MainAxisAlignment.START),
                    bgcolor="#7C7154",
                    padding=12,
                    border_radius=12,
                    margin=ft.margin.only(bottom=8),
                    ink=True,
                    on_click=lambda e, p=partner: self._open_chat_with_user(p)
                )
                chat_list_items.append(chat_item)
            
            chat_list = ft.Container(
                content=ft.Column(chat_list_items, scroll=ft.ScrollMode.ADAPTIVE),
                bgcolor="#9DAFA1",
                padding=10,
                border_radius=10,
                width=450,
                height=300
            )
            
            chat_section = ft.Column([
                ft.Text("Мои переписки", size=20, color="#352E26", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                ft.Container(height=10),
                chat_list
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        else:
            # Убрал раздел с доступными пользователями, теперь показываем только заглушку
            chat_section = ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.CHAT_BUBBLE_OUTLINE, size=60, color="#7C7154"),
                    ft.Text("У вас пока нет переписок", size=20, color="#352E26"),
                    ft.Text("Найдите пользователя через поиск выше", 
                           size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=15),
                padding=40,
                alignment=ft.alignment.center
            )
        
        content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=36, color="#352E26"),
                ft.Text("ProFind", size=32, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Row([
                ft.Icon(ft.Icons.MESSAGE, size=32, color="#352E26"),
                ft.Text("Сообщения", size=28, color="#352E26"),
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("Начните новую переписку с пользователем", 
                   size=16, color="#352E26", text_align=ft.TextAlign.CENTER),
            ft.Container(height=20),
            ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.SEARCH, size=24, color="#352E26"),
                    ft.Text("Найдите пользователя по имени:", size=16, color="#352E26"),
                ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ),
            self.message_search_field,
            self.search_results_container,
            ft.Container(height=20),
            chat_section,
            ft.Container(height=20),
            self._create_back_button(self._show_main_screen, "Назад", 450)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
           scroll=ft.ScrollMode.ADAPTIVE)
        
        self._create_base_screen(ft.Container(content=content, alignment=ft.alignment.center, expand=True))
    
    def _on_search_user_changed(self, e):
        """Обработчик изменения текста в поиске пользователей"""
        search_query = e.control.value.strip()
        
        if not search_query:
            self.search_results_container.visible = False
            self.page.update()
            return
        
        search_results = self._search_users(search_query)
        
        result_items = []
        for username, about in search_results:
            has_chat = username in self._get_conversation_partners()
            
            icon_to_show = ft.Icons.CHAT if has_chat else ft.Icons.ADD_COMMENT
            icon_tooltip = "Открыть чат" if has_chat else "Начать переписку"
            
            result_item = ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.PERSON, size=24, color="#352E26"),
                    ft.Column([
                        ft.Text(username, size=16, color="#352E26", weight=ft.FontWeight.BOLD),
                        ft.Text(about[:60] + "..." if about and len(about) > 60 else (about or "Нет информации"), 
                               size=12, color="#352E26"),
                    ], spacing=2, width=320),
                    ft.IconButton(
                        icon=icon_to_show,
                        icon_size=20,
                        icon_color="#352E26",
                        tooltip=icon_tooltip,
                        on_click=lambda e, u=username: self._open_chat_with_user(u)
                    )
                ], spacing=10, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                bgcolor="#7C7154",
                padding=10,
                border_radius=8,
                margin=ft.margin.only(bottom=5),
                ink=True,
                on_click=lambda e, u=username: self._open_chat_with_user(u)
            )
            result_items.append(result_item)
        
        if not result_items:
            result_items.append(
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.SEARCH_OFF, size=24, color="#352E26"),
                        ft.Text("Пользователь не найден", size=16, color="#352E26"),
                    ], spacing=10),
                    padding=15,
                    alignment=ft.alignment.center
                )
            )
        
        self.search_results_container.content = ft.Column(result_items, spacing=5)
        self.search_results_container.visible = True
        self.page.update()
    
    def _open_chat_with_user(self, username: str):
        """Открывает чат с выбранным пользователем (начинает новую переписку)"""
        self.current_chat_user = username
        self._show_chat_screen()
    
    def _show_chat_screen(self):
        if not self.current_chat_user:
            self._show_messages_screen()
            return
        
        messages = self._get_messages_with_user(self.current_chat_user)
        
        message_widgets = []
        
        if messages:
            for sender, receiver, text, timestamp in messages:
                is_my_message = (sender == self.current_user)
                time_part = timestamp.split()[1] if ' ' in timestamp else timestamp
                
                message_content = ft.Column([
                    ft.Container(
                        content=ft.Text(text, size=14, color="#FFFFFF"),
                        bgcolor="#364238" if is_my_message else "#7C7154",
                        padding=ft.padding.symmetric(horizontal=12, vertical=8),
                        border_radius=15,
                        border=ft.border.all(1, "#9DAFA1"),
                    ),
                    ft.Text(time_part, size=10, color="#352E26", italic=True, 
                           text_align=ft.TextAlign.RIGHT if is_my_message else ft.TextAlign.LEFT),
                ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.END if is_my_message else ft.CrossAxisAlignment.START)
                
                message_row = ft.Row(
                    controls=[message_content],
                    alignment=ft.MainAxisAlignment.END if is_my_message else ft.MainAxisAlignment.START,
                    width=500  # Фиксированная ширина для выравнивания
                )
                
                message_widgets.append(message_row)
                message_widgets.append(ft.Container(height=8))
        else:
            welcome_message = ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.CHAT, size=40, color="#7C7154"),
                    ft.Text(f"Начало переписки с {self.current_chat_user}", 
                           size=18, color="#352E26", weight=ft.FontWeight.BOLD),
                    ft.Text("Напишите первое сообщение ниже", 
                           size=14, color="#352E26", text_align=ft.TextAlign.CENTER),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                padding=30,
                alignment=ft.alignment.center
            )
            message_widgets.append(welcome_message)
        
        messages_container = ft.Container(
            content=ft.Column(message_widgets, scroll=ft.ScrollMode.ADAPTIVE),
            bgcolor="#9DAFA1",
            padding=15,
            border_radius=10,
            width=500,
            height=400
        )
        
        self.new_message_field = ft.TextField(
            hint_text=f"Введите сообщение для {self.current_chat_user}...",
            multiline=True,
            min_lines=1,
            max_lines=3,
            bgcolor="#7C7154",
            color="#FFFFFF",
            border_color="#9DAFA1",
            border_radius=10,
            width=400,
            text_size=14,
            on_submit=lambda e: self._send_new_message()
        )
        
        send_button = ft.IconButton(
            icon=ft.Icons.SEND,
            icon_color="#352E26",
            icon_size=30,
            tooltip="Отправить сообщение",
            on_click=lambda e: self._send_new_message()
        )
        
        user_profile = self._get_user_profile(self.current_chat_user)
        
        content = ft.Column([
            ft.Row([
                ft.IconButton(
                    icon=ft.Icons.ARROW_BACK,
                    icon_color="#352E26",
                    icon_size=24,
                    on_click=lambda e: self._show_messages_screen()
                ),
                ft.Column([
                    ft.Text(f"Чат с {self.current_chat_user}", 
                           size=20, color="#352E26", weight=ft.FontWeight.BOLD),
                    ft.Text(user_profile['about'] or "Нет информации", 
                           size=12, color="#352E26", max_lines=1),
                ], spacing=0),
                ft.Container(width=24)
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, width=500),
            ft.Container(height=20),
            messages_container,
            ft.Container(height=20),
            ft.Row([
                self.new_message_field,
                send_button
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ft.Container(height=20),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
           scroll=ft.ScrollMode.ADAPTIVE)
        
        self._create_base_screen(ft.Container(content=content, alignment=ft.alignment.center, expand=True))
        
        if messages_container.content.controls:
            messages_container.content.scroll_to(offset=-1, duration=300)
    
    def _send_new_message(self):
        """Отправляет новое сообщение"""
        message_text = self.new_message_field.value.strip()
        
        if not message_text:
            self._show_snackbar("Введите текст сообщения")
            return
        
        if not self.current_chat_user:
            self._show_snackbar("Выберите пользователя для отправки сообщения")
            return
        
        try:
            self._send_message(self.current_chat_user, message_text)
            
            self.new_message_field.value = ""
            
            self._show_chat_screen()
            
            self._show_snackbar("Сообщение отправлено")
            
        except Exception as ex:
            self._show_snackbar("Ошибка при отправке сообщения")
            print("Send message error:", ex)

    def _show_about_screen(self):
        inner_content = ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=36, color="#352E26"),
                ft.Text("ProFind", size=32, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Row([
                ft.Icon(ft.Icons.INFO, size=32, color="#352E26"),
                ft.Text("О приложении", size=28, color="#352E26"),
            ], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("ProFind — платформа для поиска исполнителей", size=18, color="#352E26"),
            ft.Text("Версия 2.0.0", size=16, color="#352E26"),
            ft.Container(height=30),
            self._create_back_button(self._show_main_screen)
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER)
        self._create_base_screen(ft.Container(content=inner_content, alignment=ft.alignment.center, expand=True))

    def _show_my_projects_screen(self):
        if not self.current_user:
            self._show_login_screen()
            return

        with self.db_lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, name FROM categories")
                cat_map = {r[0]: r[1] for r in cursor.fetchall()}

                cursor.execute("""
                    SELECT id, description, deadline, payment, status, category_id, executor_username
                    FROM tasks
                    WHERE author_username = ?
                    ORDER BY id DESC
                """, (self.current_user,))
                author_tasks = cursor.fetchall()

                cursor.execute("""
                    SELECT id, description, deadline, payment, status, category_id, author_username
                    FROM tasks
                    WHERE executor_username = ?
                    ORDER BY id DESC
                """, (self.current_user,))
                executor_tasks = cursor.fetchall()

        status_labels = {
            "active": ("Активно", "#4CAF50"),
            "in_progress": ("В работе", "#2196F3"),
            "completed": ("Завершено", "#8BC34A"),
            "canceled": ("Отменено", "#F44336"),
        }

        def format_date(d):
            try:
                return datetime.datetime.strptime(d, "%Y-%m-%d").strftime("%d.%m.%Y")
            except:
                return d

        def build_author_card(task):
            task_id, desc, deadline, payment, status, cat_id, executor = task
            status_text, color = status_labels.get(status, ("?", "#9E9E9E"))
            
            actions = []
            if status == "active":
                actions.append(ft.ElevatedButton("Отменить", 
                    width=120, height=40, bgcolor="#F44336", color="#FFFFFF",
                    on_click=lambda e, tid=task_id: self._change_task_status(tid, "canceled"),
                    icon=ft.Icons.CANCEL))
            elif status == "in_progress":
                actions.append(ft.ElevatedButton("Завершить", 
                    width=120, height=40, bgcolor="#4CAF50", color="#FFFFFF",
                    on_click=lambda e, tid=task_id: self._change_task_status(tid, "completed"),
                    icon=ft.Icons.CHECK_CIRCLE))
            
            return ft.Container(
                content=ft.Column([
                    ft.Text(f"{desc[:70]}...", size=16, weight=ft.FontWeight.W_500),
                    ft.Row([
                        ft.Text(f"Категория: {cat_map.get(cat_id, '—')}", size=12),
                        ft.Text(f"До: {format_date(deadline)}", size=12),
                        ft.Text(f"{payment} ₽", size=14, weight=ft.FontWeight.BOLD),
                    ], spacing=10),
                    ft.Row([
                        ft.Container(
                            content=ft.Text(status_text, size=12, color="#FFFFFF"),
                            bgcolor=color,
                            padding=ft.padding.symmetric(horizontal=8, vertical=2),
                            border_radius=6,
                        ),
                        ft.Text(f"Исполнитель: {executor or 'не назначен'}", size=11, italic=True, color="#352E26"),
                    ], spacing=10, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.Text("Вы — автор (заказчик)", size=11, italic=True, color="#352E26"),
                    ft.Row(actions, spacing=10) if actions else ft.Container(height=0),
                ], spacing=5),
                padding=15,
                bgcolor="#7C7154",
                border_radius=10,
                width=500,
                margin=ft.margin.only(bottom=10),
            )

        def build_executor_card(task):
            task_id, desc, deadline, payment, status, cat_id, author = task
            status_text, color = status_labels.get(status, ("?", "#9E9E9E"))
            
            actions = []
            if status == "in_progress":
                actions.append(ft.ElevatedButton("Завершить", 
                    width=120, height=40, bgcolor="#4CAF50", color="#FFFFFF",
                    on_click=lambda e, tid=task_id: self._change_task_status(tid, "completed"),
                    icon=ft.Icons.CHECK_CIRCLE))
                actions.append(ft.ElevatedButton("Отказаться", 
                    width=120, height=40, bgcolor="#FF9800", color="#FFFFFF",
                    on_click=lambda e, tid=task_id: self._cancel_executor_task(tid),
                    icon=ft.Icons.CANCEL))
            
            return ft.Container(
                content=ft.Column([
                    ft.Text(f"{desc[:70]}...", size=16, weight=ft.FontWeight.W_500),
                    ft.Row([
                        ft.Text(f"Категория: {cat_map.get(cat_id, '—')}", size=12),
                        ft.Text(f"До: {format_date(deadline)}", size=12),
                        ft.Text(f"{payment} ₽", size=14, weight=ft.FontWeight.BOLD),
                    ], spacing=10),
                    ft.Row([
                        ft.Container(
                            content=ft.Text(status_text, size=12, color="#FFFFFF"),
                            bgcolor=color,
                            padding=ft.padding.symmetric(horizontal=8, vertical=2),
                            border_radius=6,
                        ),
                        ft.Text(f"Заказчик: {author}", size=11, italic=True, color="#352E26"),
                    ], spacing=10, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    ft.Text("Вы — исполнитель", size=11, italic=True, color="#352E26"),
                    ft.Row(actions, spacing=10) if actions else ft.Container(height=0),
                ], spacing=5),
                padding=15,
                bgcolor="#7C7154",
                border_radius=10,
                width=500,
                margin=ft.margin.only(bottom=10),
            )

        content_controls = [
            ft.Row([
                ft.Icon(ft.Icons.APPS, size=36, color="#352E26"),
                ft.Text("ProFind", size=32, color="#352E26"),
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
            ft.Text("Мои проекты", size=28, color="#352E26"),
            ft.Container(height=20),
        ]

        if author_tasks:
            content_controls.append(ft.Text("Ваши задания (как заказчик)", size=20, color="#352E26"))
            
            for status in ["active", "in_progress", "completed", "canceled"]:
                status_tasks = [t for t in author_tasks if t[4] == status]
                if status_tasks:
                    label, color = status_labels[status]
                    content_controls.append(
                        ft.Container(
                            content=ft.Row([
                                ft.Icon(ft.Icons.BOOKMARK, size=20, color=color),
                                ft.Text(f"{label} ({len(status_tasks)})", size=16, color="#352E26"),
                            ], spacing=5),
                            padding=8,
                            bgcolor="#7C7154",
                            border_radius=8,
                            width=500,
                        )
                    )
                    for task in status_tasks:
                        content_controls.append(build_author_card(task))
            content_controls.append(ft.Container(height=20))

        if executor_tasks:
            content_controls.append(ft.Text("Ваши задания (как исполнитель)", size=20, color="#352E26"))
            
            for status in ["in_progress", "completed", "canceled"]:
                status_tasks = [t for t in executor_tasks if t[4] == status]
                if status_tasks:
                    label, color = status_labels[status]
                    content_controls.append(
                        ft.Container(
                            content=ft.Row([
                                ft.Icon(ft.Icons.HANDYMAN, size=20, color=color),
                                ft.Text(f"{label} ({len(status_tasks)})", size=16, color="#352E26"),
                            ], spacing=5),
                            padding=8,
                            bgcolor="#7C7154",
                            border_radius=8,
                            width=500,
                        )
                    )
                    for task in status_tasks:
                        content_controls.append(build_executor_card(task))
            content_controls.append(ft.Container(height=20))

        if not author_tasks and not executor_tasks:
            content_controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.WORK_OUTLINED, size=60, color="#7C7154"),
                        ft.Text("У вас пока нет проектов", size=20, color="#352E26"),
                        ft.Text("Создайте задание или возьмите одно в работе", size=16, color="#352E26"),
                    ], alignment=ft.MainAxisAlignment.CENTER, spacing=10),
                    alignment=ft.alignment.center,
                    padding=40,
                    width=500,
                )
            )

        content_controls.append(self._create_back_button(self._show_main_screen))

        inner_content = ft.Column(
            content_controls,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            scroll=ft.ScrollMode.ADAPTIVE,
        )
        self._create_base_screen(ft.Container(content=inner_content, alignment=ft.alignment.center, expand=True))

    def _change_task_status(self, task_id: int, new_status: str):
        """Изменяет статус задачи"""
        try:
            self._update_task_status(task_id, new_status)
            self._show_snackbar(f"Статус задания обновлен на '{new_status}'")
            self._show_my_projects_screen()  # Обновляем экран
        except Exception as ex:
            self._show_snackbar("Ошибка при обновлении статуса")
            print("Status change error:", ex)

    def _cancel_executor_task(self, task_id: int):
        """Исполнитель отказывается от задания"""
        try:
            with self.db_lock:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE tasks 
                        SET status = 'active', executor_username = NULL
                        WHERE id = ?
                    """, (task_id,))
                    conn.commit()
            self._show_snackbar("Вы отказались от задания")
            self._show_my_projects_screen()  # Обновляем экран
        except Exception as ex:
            self._show_snackbar("Ошибка при отказе от задания")
            print("Cancel task error:", ex)



def main(page: ft.Page):
    app = ProFindApp()
    app.main(page)


if __name__ == "__main__":
    ft.app(target=main, view=ft.AppView.WEB_BROWSER)