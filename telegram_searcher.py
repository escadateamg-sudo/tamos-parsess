#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ESCADA Telegram Groups & Channels Search Parser v2.0
Продвинутый поиск и фильтрация открытых групп и каналов Telegram
С красивым интерфейсом командной строки
"""

import asyncio
import os
import sys
import glob
import logging
from datetime import datetime, timedelta
from typing import Set, List, Optional
from pathlib import Path

# Импорт для цветного вывода и CLI
try:
    from colorama import init, Fore, Back, Style
    init(autoreset=True)
except ImportError:
    print("Установите colorama: pip install colorama")
    sys.exit(1)

try:
    from dotenv import load_dotenv
except ImportError:
    print("Установите python-dotenv: pip install python-dotenv")
    sys.exit(1)

try:
    from tabulate import tabulate
except ImportError:
    print("Установите tabulate: pip install tabulate")
    sys.exit(1)

try:
    from telethon import TelegramClient
    from telethon.tl.types import Channel, Chat
    from telethon.tl.functions.contacts import SearchRequest
    from telethon.errors import FloodWaitError, RPCError, SessionPasswordNeededError
except ImportError:
    print("Установите Telethon: pip install telethon")
    sys.exit(1)


class Config:
    """Класс для загрузки и управления конфигурацией"""

    def __init__(self):
        self.load_config()

    def load_config(self):
        """Загружает конфигурацию из .env файла"""
        load_dotenv()

        # API настройки - ИСПРАВЛЕНО: правильная обработка API_ID
        try:
            api_id_str = os.getenv('API_ID', '12345678')
            self.API_ID = int(api_id_str)
            
            # Проверяем, что API_ID в допустимых пределах для 32-битного int
            if self.API_ID > 2147483647 or self.API_ID < -2147483648:
                print(f"{Fore.RED}❌ Ошибка: API_ID ({self.API_ID}) слишком большой!")
                print(f"{Fore.YELLOW}💡 Проверьте правильность API_ID на https://my.telegram.org")
                print(f"{Fore.WHITE}API_ID должен быть меньше 2147483647")
                self.API_ID = 12345678
        except ValueError:
            print(f"{Fore.RED}❌ Ошибка: API_ID должен быть числом")
            self.API_ID = 12345678
        
        self.API_HASH = os.getenv('API_HASH', 'abcdef1234567890abcdef1234567890')

        # Фильтры участников
        try:
            self.MIN_MEMBERS = int(os.getenv('MIN_MEMBERS', '100'))
            self.MAX_MEMBERS = int(os.getenv('MAX_MEMBERS', '1000000'))
        except ValueError:
            self.MIN_MEMBERS = 100
            self.MAX_MEMBERS = 1000000
        
        # Фильтры активности  
        try:
            self.REQUIRE_ACTIVE_MESSAGES = int(os.getenv('REQUIRE_ACTIVE_MESSAGES', '200'))
            self.ACTIVITY_DAYS = int(os.getenv('ACTIVITY_DAYS', '7'))
        except ValueError:
            self.REQUIRE_ACTIVE_MESSAGES = 200
            self.ACTIVITY_DAYS = 7
        
        # Новые фильтры доступности участников
        self.REQUIRE_OPEN_MEMBERS = os.getenv('REQUIRE_OPEN_MEMBERS', 'True').lower() == 'true'
        self.REQUIRE_PARSABLE_MEMBERS = os.getenv('REQUIRE_PARSABLE_MEMBERS', 'True').lower() == 'true'
        
        # Фильтры по типу чата
        self.INCLUDE_CHANNELS = os.getenv('INCLUDE_CHANNELS', 'True').lower() == 'true'
        self.INCLUDE_GROUPS = os.getenv('INCLUDE_GROUPS', 'True').lower() == 'true'
        self.INCLUDE_SUPERGROUPS = os.getenv('INCLUDE_SUPERGROUPS', 'True').lower() == 'true'
        
        # Фильтры по статусу
        self.REQUIRE_PUBLIC = os.getenv('REQUIRE_PUBLIC', 'True').lower() == 'true'
        self.EXCLUDE_RESTRICTED = os.getenv('EXCLUDE_RESTRICTED', 'True').lower() == 'true'
        
        # Лимиты
        try:
            self.MAX_RESULTS = int(os.getenv('MAX_RESULTS', '1000'))
            self.REQUEST_DELAY = int(os.getenv('REQUEST_DELAY', '2'))
        except ValueError:
            self.MAX_RESULTS = 1000
            self.REQUEST_DELAY = 2

        # Файлы и папки
        self.SESSIONS_DIR = os.getenv('SESSIONS_DIR', 'sessions')
        self.SEARCH_FILE = os.getenv('SEARCH_FILE', 'search.txt')
        self.RESULTS_FILE = os.getenv('RESULTS_FILE', 'results.txt')
        self.LOG_FILE = os.getenv('LOG_FILE', 'search_parser.log')

        # Создаем папку sessions если её нет
        if not os.path.exists(self.SESSIONS_DIR):
            os.makedirs(self.SESSIONS_DIR)

    def create_sample_env(self):
        """Создает образец .env файла с инструкциями"""
        env_content = """# ESCADA Telegram Groups Search Parser Configuration
# Получите API данные на https://my.telegram.org

# Telegram API настройки (ОБЯЗАТЕЛЬНО ЗАМЕНИТЕ!)
# ВАЖНО: API_ID должен быть меньше 2147483647
API_ID=12345678
API_HASH=abcdef1234567890abcdef1234567890

# Фильтры по количеству участников
MIN_MEMBERS=100
MAX_MEMBERS=1000000

# Фильтры активности (0 = отключить проверку активности)
REQUIRE_ACTIVE_MESSAGES=200
ACTIVITY_DAYS=7

# Фильтры доступности участников для парсинга
# REQUIRE_OPEN_MEMBERS - только группы с открытым списком участников
REQUIRE_OPEN_MEMBERS=True
# REQUIRE_PARSABLE_MEMBERS - только те группы, где можно запарсить участников
REQUIRE_PARSABLE_MEMBERS=True

# Типы чатов для включения в поиск
INCLUDE_CHANNELS=True
INCLUDE_GROUPS=True
INCLUDE_SUPERGROUPS=True

# Фильтры по статусу
# REQUIRE_PUBLIC - только публичные чаты (с @username)
REQUIRE_PUBLIC=True
# EXCLUDE_RESTRICTED - исключить ограниченные/заблокированные чаты
EXCLUDE_RESTRICTED=True

# Лимиты и производительность
MAX_RESULTS=1000
REQUEST_DELAY=2

# Файлы
SESSIONS_DIR=sessions
SEARCH_FILE=search.txt
RESULTS_FILE=results.txt
LOG_FILE=search_parser.log
"""
        with open('.env', 'w', encoding='utf-8') as f:
            f.write(env_content)

    def is_valid(self):
        """Проверяет валидность конфигурации"""
        return (
            self.API_ID != 12345678 and
            self.API_ID <= 2147483647 and
            self.API_HASH != 'abcdef1234567890abcdef1234567890'
        )

    def get_available_sessions(self):
        """Возвращает список доступных .session файлов"""
        session_pattern = os.path.join(self.SESSIONS_DIR, "*.session")
        session_files = glob.glob(session_pattern)
        return [os.path.basename(f) for f in session_files]


class Logger:
    """Класс для настройки логирования"""

    def __init__(self, log_file: str = 'search_parser.log'):
        self.setup_logging(log_file)

    def setup_logging(self, log_file: str):
        """Настройка системы логирования"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file, encoding='utf-8'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)


class TelegramSearcher:
    """Класс для поиска групп и каналов Telegram"""

    def __init__(self, config: Config, session_name: str = None):
        self.config = config
        self.logger = Logger(config.LOG_FILE).logger
        
        # Определяем имя сессии
        if session_name:
            # Убираем расширение .session если оно есть
            session_base = session_name.replace('.session', '')
            session_path = os.path.join(config.SESSIONS_DIR, session_base)
        else:
            session_path = os.path.join(config.SESSIONS_DIR, 'search_session')
        
        self.session_name = session_name
        self.client = TelegramClient(session_path, config.API_ID, config.API_HASH)
        self.found_chats: Set[str] = set()
        
        # Статистика
        self.processed_queries = 0
        self.total_found = 0
        self.filtered_count = 0

    def print_success(self, message: str):
        """Выводит сообщение об успехе зеленым цветом"""
        print(f"{Fore.GREEN}✅ {message}")

    def print_error(self, message: str):
        """Выводит сообщение об ошибке красным цветом"""
        print(f"{Fore.RED}❌ {message}")
        self.logger.error(message)

    def print_warning(self, message: str):
        """Выводит предупреждение желтым цветом"""
        print(f"{Fore.YELLOW}⚠️  {message}")
        self.logger.warning(message)

    def print_info(self, message: str):
        """Выводит информационное сообщение"""
        print(f"{Fore.CYAN}ℹ️  {message}")

    def print_progress(self, message: str):
        """Выводит прогресс желтым цветом"""
        print(f"{Fore.YELLOW}📊 {message}")

    async def connect(self):
        """Подключение к Telegram только через готовые сессии"""
        try:
            if self.session_name:
                self.print_info(f"Подключение через сессию: {self.session_name}")
            else:
                self.print_info("Подключение к Telegram...")
            
            # Проверяем API_ID еще раз перед подключением
            if self.config.API_ID > 2147483647:
                self.print_error(f"API_ID ({self.config.API_ID}) слишком большой!")
                self.print_error("Получите правильный API_ID на https://my.telegram.org")
                return False
            
            await self.client.start()

            # Проверяем авторизацию - БЕЗ попыток авторизации
            if not await self.client.is_user_authorized():
                if self.session_name:
                    self.print_error(f"Сессия {self.session_name} недействительна или повреждена!")
                else:
                    self.print_error("Нет действительной сессии для подключения!")
                
                self.print_warning("Создайте действительную .session файл и поместите в папку sessions/")
                return False

            me = await self.client.get_me()
            self.print_success(f"Подключен как: {me.first_name} (@{me.username or 'без username'})")
            return True
            
        except Exception as e:
            self.print_error(f"Ошибка подключения: {e}")
            return False

    async def check_members_parsable(self, chat) -> bool:
        """Проверка возможности парсинга участников"""
        try:
            # Пробуем получить первых участников
            participants = await self.client.get_participants(chat, limit=1)
            return len(participants) > 0
        except Exception:
            # Если не можем получить участников - значит парсинг недоступен
            return False
    
    async def get_chat_activity(self, chat) -> int:
        """Подсчет активных сообщений за последние дни"""
        try:
            since_date = datetime.now() - timedelta(days=self.config.ACTIVITY_DAYS)
            messages_count = 0
            
            async for message in self.client.iter_messages(
                chat, 
                offset_date=since_date,
                limit=self.config.REQUIRE_ACTIVE_MESSAGES + 50
            ):
                if message.date >= since_date:
                    messages_count += 1
                else:
                    break
            
            return messages_count
        except:
            return 0
    
    def get_chat_type(self, chat) -> str:
        """Определение типа чата"""
        if hasattr(chat, 'broadcast') and chat.broadcast:
            return 'channel'
        elif hasattr(chat, 'megagroup') and chat.megagroup:
            return 'supergroup'
        elif isinstance(chat, Chat):
            return 'group'
        else:
            return 'unknown'
    
    async def passes_filters(self, chat, members_count: int) -> tuple[bool, str]:
        """
        Проверка фильтров чата
        Возвращает (прошел_фильтр, причина_отклонения)
        """
        
        # Фильтр по количеству участников
        if members_count < self.config.MIN_MEMBERS:
            return False, f"Мало участников: {members_count} < {self.config.MIN_MEMBERS}"
        if members_count > self.config.MAX_MEMBERS:
            return False, f"Много участников: {members_count} > {self.config.MAX_MEMBERS}"
        
        # Фильтр по публичности (наличию username)
        if self.config.REQUIRE_PUBLIC:
            if not hasattr(chat, 'username') or not chat.username:
                return False, "Нет публичного username"
        
        # Фильтр по типу чата
        chat_type = self.get_chat_type(chat)
        if chat_type == 'channel' and not self.config.INCLUDE_CHANNELS:
            return False, "Каналы исключены из поиска"
        elif chat_type == 'group' and not self.config.INCLUDE_GROUPS:
            return False, "Обычные группы исключены из поиска"
        elif chat_type == 'supergroup' and not self.config.INCLUDE_SUPERGROUPS:
            return False, "Супергруппы исключены из поиска"
        
        # Фильтр по ограничениям
        if self.config.EXCLUDE_RESTRICTED:
            if hasattr(chat, 'restricted') and chat.restricted:
                return False, "Чат ограничен/заблокирован"
        
        # Фильтр: только с открытыми участниками
        if self.config.REQUIRE_OPEN_MEMBERS:
            if hasattr(chat, 'participants_hidden') and chat.participants_hidden:
                return False, "Участники скрыты"
        
        # Фильтр: только парсируемые участники
        if self.config.REQUIRE_PARSABLE_MEMBERS:
            is_parsable = await self.check_members_parsable(chat)
            if not is_parsable:
                return False, "Участники не парсируются"
        
        # Фильтр по активности (если включен)
        if self.config.REQUIRE_ACTIVE_MESSAGES > 0:
            activity_count = await self.get_chat_activity(chat)
            if activity_count < self.config.REQUIRE_ACTIVE_MESSAGES:
                return False, f"Низкая активность: {activity_count} < {self.config.REQUIRE_ACTIVE_MESSAGES}"
        
        return True, "Прошел все фильтры"

    async def search_chats(self, query: str) -> List:
        """Поиск чатов по запросу"""
        try:
            self.print_info(f"Ищу: '{query}'")
            
            result = await self.client(SearchRequest(
                q=query,
                limit=50
            ))
            
            found_chats = []
            
            for chat in result.chats:
                if isinstance(chat, (Channel, Chat)):
                    try:
                        # Получаем полную информацию о чате
                        full_chat = await self.client.get_entity(chat)
                        participants_count = getattr(full_chat, 'participants_count', 0)
                        
                        self.total_found += 1
                        
                        # Применяем фильтры
                        passed, reason = await self.passes_filters(chat, participants_count)
                        
                        if passed:
                            chat_link = f"t.me/{chat.username}" if chat.username else f"ID: {chat.id}"
                            
                            if chat_link not in self.found_chats:
                                self.found_chats.add(chat_link)
                                chat_type = self.get_chat_type(chat)
                                
                                found_chats.append({
                                    'link': chat_link,
                                    'title': chat.title,
                                    'members': participants_count,
                                    'type': chat_type,
                                    'username': chat.username or 'Нет'
                                })
                                
                                self.filtered_count += 1
                                self.print_success(f"{chat.title} ({participants_count} участников, {chat_type})")
                        else:
                            print(f"  ❌ {chat.title}: {reason}")
                        
                    except Exception as e:
                        self.print_warning(f"Ошибка обработки чата: {e}")
                        continue
            
            return found_chats
            
        except FloodWaitError as e:
            self.print_warning(f"Ожидание {e.seconds} секунд из-за лимитов...")
            await asyncio.sleep(e.seconds)
            return []
        except RPCError as e:
            self.print_warning(f"Ошибка API: {e}")
            return []
        except Exception as e:
            self.print_error(f"Ошибка поиска: {e}")
            return []

    def save_results(self, all_results: List):
        """Сохранение результатов в файл"""
        self.print_info(f"Сохранение результатов в {self.config.RESULTS_FILE}...")
        
        with open(self.config.RESULTS_FILE, 'w', encoding='utf-8') as f:
            f.write(f"# Результаты поиска от {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# Всего найдено: {len(all_results)} ссылок\n\n")
            
            for result in all_results:
                f.write(f"{result['link']}\n")
        
        # Также создаем детальный отчет
        detailed_file = self.config.RESULTS_FILE.replace('.txt', '_detailed.txt')
        with open(detailed_file, 'w', encoding='utf-8') as f:
            f.write(f"# Детальный отчет от {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            for result in all_results:
                f.write(f"Ссылка: {result['link']}\n")
                f.write(f"Название: {result['title']}\n")
                f.write(f"Участников: {result['members']}\n")
                f.write(f"Тип: {result['type']}\n")
                f.write(f"Username: {result['username']}\n")
                f.write("-" * 50 + "\n")
        
        self.print_success(f"Сохранено {len(all_results)} ссылок")
        self.print_info(f"Детальный отчет: {detailed_file}")

    async def run_search(self):
        """Основной процесс поиска"""
        # Проверяем файл с запросами
        if not os.path.exists(self.config.SEARCH_FILE):
            self.print_error(f"Файл {self.config.SEARCH_FILE} не найден!")
            return False
        
        # Читаем поисковые запросы
        with open(self.config.SEARCH_FILE, 'r', encoding='utf-8') as f:
            queries = [line.strip() for line in f if line.strip() and not line.strip().startswith('#')]
        
        if not queries:
            self.print_error(f"Файл {self.config.SEARCH_FILE} пуст или содержит только комментарии!")
            return False
        
        self.print_info(f"Загружено {len(queries)} поисковых запросов")
        self.print_info(f"Цель: найти до {self.config.MAX_RESULTS} чатов")
        self.print_info(f"Задержка между запросами: {self.config.REQUEST_DELAY} сек")
        print("=" * 50)
        
        all_results = []
        
        # Обрабатываем каждый запрос
        for i, query in enumerate(queries, 1):
            if len(all_results) >= self.config.MAX_RESULTS:
                self.print_info(f"Достигнут лимит результатов: {self.config.MAX_RESULTS}")
                break
            
            self.processed_queries += 1
            
            # Поиск по запросу
            results = await self.search_chats(query)
            all_results.extend(results)
            
            # Выводим прогресс
            self.print_progress(f"Запрос {i}/{len(queries)} | "
                  f"Найдено: {self.total_found} | "
                  f"Прошло фильтр: {self.filtered_count}")
            
            # Пауза между запросами
            if i < len(queries) and self.config.REQUEST_DELAY > 0:
                await asyncio.sleep(self.config.REQUEST_DELAY)
        
        # Сохраняем результаты
        if all_results:
            self.save_results(all_results)
            
            # Финальный отчет
            files_table = [
                ["Файл", "Описание", "Записей"],
                [self.config.RESULTS_FILE, "Список ссылок", len(all_results)],
                [self.config.RESULTS_FILE.replace('.txt', '_detailed.txt'), "Детальная информация", len(all_results)]
            ]

            print(f"\n{Fore.GREEN}{Style.BRIGHT}🎉 ПОИСК ЗАВЕРШЕН УСПЕШНО!")
            print(f"{Fore.GREEN}📁 Сохраненные файлы:")
            print(tabulate(files_table, headers="firstrow", tablefmt="grid"))
        else:
            self.print_warning("Подходящие группы/каналы не найдены")

        # Итоговая статистика
        stats_table = [
            ["Параметр", "Значение"],
            ["Обработано запросов", self.processed_queries],
            ["Всего найдено чатов", self.total_found],
            ["Прошло фильтр", self.filtered_count],
            ["Сохранено ссылок", len(all_results)]
        ]

        print(f"\n{Fore.GREEN}{Style.BRIGHT}📊 ИТОГИ ПОИСКА:")
        print(tabulate(stats_table, headers="firstrow", tablefmt="grid"))

        return True


class CLI:
    """Интерфейс командной строки"""

    def __init__(self):
        self.config = Config()

    def print_banner(self):
        """Выводит красивый баннер программы"""
        banner = f"""
{Fore.GREEN}{Style.BRIGHT}
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║    ███████╗███████╗ ██████╗ █████╗ ██████╗  █████╗          ║
║    ██╔════╝██╔════╝██╔════╝██╔══██╗██╔══██╗██╔══██╗         ║
║    █████╗  ███████╗██║     ███████║██║  ██║███████║         ║
║    ██╔══╝  ╚════██║██║     ██╔══██║██║  ██║██╔══██║         ║
║    ███████╗███████║╚██████╗██║  ██║██████╔╝██║  ██║         ║
║    ╚══════╝╚══════╝ ╚═════╝╚═╝  ╚═╝╚═════╝ ╚═╝  ╚═╝         ║
║                                                              ║
║        {Fore.WHITE}Telegram Groups Search Parser v2.0{Fore.GREEN}              ║
║           {Fore.WHITE}Профессиональный поиск групп ТГ{Fore.GREEN}               ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""
        print(banner)

    def show_menu(self):
        """Показывает главное меню"""
        menu_options = [
            [f"{Fore.GREEN}1.", f"{Fore.WHITE}🔍 Начать поиск (новая сессия)"],
            [f"{Fore.GREEN}2.", f"{Fore.WHITE}📱 Поиск с существующей сессией"],
            [f"{Fore.GREEN}3.", f"{Fore.WHITE}⚙️  Настройки"],
            [f"{Fore.GREEN}4.", f"{Fore.WHITE}📊 Просмотр конфигурации"],
            [f"{Fore.GREEN}5.", f"{Fore.WHITE}📝 Создать .env файл"],
            [f"{Fore.GREEN}6.", f"{Fore.WHITE}📂 Управление сессиями"],
            [f"{Fore.GREEN}7.", f"{Fore.WHITE}📄 Создать search.txt"],
            [f"{Fore.GREEN}8.", f"{Fore.WHITE}❌ Выйти"]
        ]

        print(f"\n{Fore.GREEN}{Style.BRIGHT}📋 ГЛАВНОЕ МЕНЮ:")
        print(tabulate(menu_options, tablefmt="plain"))
        print()

    def show_config(self):
        """Показывает текущую конфигурацию"""
        config_status = "✅ Валидна" if self.config.is_valid() else "❌ Требует настройки"
        
        config_table = [
            ["Параметр", "Значение"],
            ["Статус конфигурации", config_status],
            ["API ID", str(self.config.API_ID)],
            ["API Hash", self.config.API_HASH[:10] + "..." if len(self.config.API_HASH) > 10 else self.config.API_HASH],
            ["Мин. участников", str(self.config.MIN_MEMBERS)],
            ["Макс. участников", str(self.config.MAX_MEMBERS)],
            ["Требуется активность", f"{self.config.REQUIRE_ACTIVE_MESSAGES} сообщ. за {self.config.ACTIVITY_DAYS} дн."],
            ["Только публичные", "Да" if self.config.REQUIRE_PUBLIC else "Нет"],
            ["Открытые участники", "Да" if self.config.REQUIRE_OPEN_MEMBERS else "Нет"],
            ["Парсируемые участники", "Да" if self.config.REQUIRE_PARSABLE_MEMBERS else "Нет"],
            ["Включать каналы", "Да" if self.config.INCLUDE_CHANNELS else "Нет"],
            ["Включать группы", "Да" if self.config.INCLUDE_GROUPS else "Нет"],
            ["Включать супергруппы", "Да" if self.config.INCLUDE_SUPERGROUPS else "Нет"],
            ["Макс. результатов", str(self.config.MAX_RESULTS)],
            ["Задержка запросов", f"{self.config.REQUEST_DELAY} сек"],
            ["Файл поиска", self.config.SEARCH_FILE],
            ["Файл результатов", self.config.RESULTS_FILE],
            ["Папка сессий", self.config.SESSIONS_DIR]
        ]

        print(f"\n{Fore.CYAN}{Style.BRIGHT}⚙️  ТЕКУЩАЯ КОНФИГУРАЦИЯ:")
        print(tabulate(config_table, headers="firstrow", tablefmt="grid"))
        
        if not self.config.is_valid():
            print(f"\n{Fore.YELLOW}💡 Для работы необходимо:")
            print(f"{Fore.WHITE}1. Получить API_ID и API_HASH на https://my.telegram.org")
            print(f"{Fore.WHITE}2. API_ID должен быть меньше 2147483647")

    def show_sessions(self):
        """Показывает доступные сессии"""
        sessions = self.config.get_available_sessions()
        
        if not sessions:
            print(f"\n{Fore.YELLOW}📂 В папке {self.config.SESSIONS_DIR} нет .session файлов")
            print(f"{Fore.WHITE}Поместите ваши .session файлы в эту папку")
            return None

        print(f"\n{Fore.CYAN}{Style.BRIGHT}📂 ДОСТУПНЫЕ СЕССИИ:")
        sessions_table = []
        for i, session in enumerate(sessions, 1):
            sessions_table.append([f"{Fore.GREEN}{i}.", f"{Fore.WHITE}{session}"])
        
        print(tabulate(sessions_table, tablefmt="plain"))
        print(f"\n{Fore.GREEN}0. {Fore.WHITE}Отмена")
        
        try:
            choice = int(input(f"{Fore.WHITE}Выберите сессию (0-{len(sessions)}): "))
            if choice == 0:
                return None
            elif 1 <= choice <= len(sessions):
                return sessions[choice - 1]
            else:
                print(f"{Fore.RED}❌ Неверный выбор!")
                return None
        except ValueError:
            print(f"{Fore.RED}❌ Введите число!")
            return None

    def edit_settings(self):
        """Редактирование настроек"""
        print(f"\n{Fore.YELLOW}{Style.BRIGHT}⚙️  РЕДАКТИРОВАНИЕ НАСТРОЕК")
        print(f"{Fore.WHITE}Отредактируйте файл .env")
        print(f"{Fore.WHITE}После изменений перезапустите программу")

        if not os.path.exists('.env'):
            create = input(f"{Fore.WHITE}Создать файл .env? (y/n): ").lower()
            if create == 'y':
                self.config.create_sample_env()
                print(f"{Fore.GREEN}✅ Файл .env создан! Отредактируйте его и перезапустите программу.")

    def create_search_file(self):
        """Создание файла с поисковыми запросами"""
        if os.path.exists(self.config.SEARCH_FILE):
            overwrite = input(f"{Fore.YELLOW}Файл {self.config.SEARCH_FILE} уже существует. Перезаписать? (y/n): ").lower()
            if overwrite != 'y':
                return

        sample_queries = [
            "# Образцы поисковых запросов для поиска групп",
            "# Строки с # игнорируются",
            "",
            "Оренда Харків без комісії",
            "Оренда без комісії", 
            "Київ Оренда",
            "Україна Оренда без рієлторів",
            "Недвижимость Харьков",
            "Квартиры без комиссии",
            "Аренда квартир",
            "Снять квартиру",
            "Жилье в аренду",
            "Харьков недвижимость"
        ]
        
        with open(self.config.SEARCH_FILE, 'w', encoding='utf-8') as f:
            for query in sample_queries:
                f.write(f"{query}\n")
        
        print(f"{Fore.GREEN}✅ Файл {self.config.SEARCH_FILE} создан с образцами запросов!")
        print(f"{Fore.WHITE}💡 Отредактируйте файл, добавив свои поисковые запросы")

    async def run(self):
        """Запуск CLI интерфейса"""
        self.print_banner()

        # Проверка наличия .env файла
        if not os.path.exists('.env'):
            print(f"{Fore.RED}❌ Файл .env не найден!")
            create = input(f"{Fore.WHITE}Создать образец .env файла? (y/n): ").lower()
            if create == 'y':
                self.config.create_sample_env()
                print(f"{Fore.GREEN}✅ Файл .env создан!")
                print(f"{Fore.WHITE}📝 Отредактируйте его и перезапустите программу.")
                print(f"{Fore.WHITE}💡 Получите API данные на https://my.telegram.org")
                return
            else:
                print(f"{Fore.RED}Программа не может работать без конфигурации!")
                return

        while True:
            self.show_menu()

            try:
                choice = input(f"{Fore.WHITE}Выберите действие (1-8): ").strip()

                if choice == '1':
                    # Начать поиск с новой сессией
                    if not self.config.is_valid():
                        print(f"{Fore.RED}❌ Конфигурация не завершена!")
                        print(f"{Fore.WHITE}📝 Отредактируйте файл .env с правильными данными.")
                        print(f"{Fore.WHITE}💡 Получите API данные на https://my.telegram.org")
                        continue

                    if not os.path.exists(self.config.SEARCH_FILE):
                        print(f"{Fore.RED}❌ Файл {self.config.SEARCH_FILE} не найден!")
                        create = input(f"{Fore.WHITE}Создать образец файла с запросами? (y/n): ").lower()
                        if create == 'y':
                            self.create_search_file()
                            print(f"{Fore.WHITE}📝 Отредактируйте файл и запустите поиск снова.")
                        continue

                    print(f"\n{Fore.GREEN}{Style.BRIGHT}🔍 ЗАПУСК ПОИСКА (новая сессия)...")
                    searcher = TelegramSearcher(self.config)
                    
                    if await searcher.connect():
                        await searcher.run_search()
                    
                    await searcher.client.disconnect()
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '2':
                    # Поиск с существующей сессией
                    if not self.config.is_valid():
                        print(f"{Fore.RED}❌ Конфигурация не завершена!")
                        print(f"{Fore.WHITE}📝 Отредактируйте файл .env с правильными данными.")
                        continue

                    if not os.path.exists(self.config.SEARCH_FILE):
                        print(f"{Fore.RED}❌ Файл {self.config.SEARCH_FILE} не найден!")
                        create = input(f"{Fore.WHITE}Создать образец файла с запросами? (y/n): ").lower()
                        if create == 'y':
                            self.create_search_file()
                            print(f"{Fore.WHITE}📝 Отредактируйте файл и запустите поиск снова.")
                        continue

                    session_name = self.show_sessions()
                    if session_name:
                        print(f"\n{Fore.GREEN}{Style.BRIGHT}🔍 ЗАПУСК ПОИСКА с сессией: {session_name}...")
                        searcher = TelegramSearcher(self.config, session_name)
                        
                        if await searcher.connect():
                            await searcher.run_search()
                        
                        await searcher.client.disconnect()

                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '3':
                    # Настройки
                    self.edit_settings()
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '4':
                    # Просмотр конфигурации
                    self.show_config()
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '5':
                    # Создать .env файл
                    if os.path.exists('.env'):
                        overwrite = input(f"{Fore.YELLOW}Файл .env уже существует. Перезаписать? (y/n): ").lower()
                        if overwrite != 'y':
                            continue

                    self.config.create_sample_env()
                    print(f"{Fore.GREEN}✅ Файл .env создан успешно!")
                    print(f"{Fore.WHITE}💡 Получите API данные на https://my.telegram.org")
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '6':
                    # Управление сессиями
                    sessions = self.config.get_available_sessions()
                    if sessions:
                        sessions_table = [["№", "Имя файла"]]
                        for i, session in enumerate(sessions, 1):
                            sessions_table.append([i, session])
                        print(f"\n{Fore.CYAN}{Style.BRIGHT}📂 СЕССИИ В ПАПКЕ {self.config.SESSIONS_DIR}:")
                        print(tabulate(sessions_table, headers="firstrow", tablefmt="grid"))
                    else:
                        print(f"\n{Fore.YELLOW}📂 В папке {self.config.SESSIONS_DIR} нет .session файлов")
                        print(f"{Fore.WHITE}Поместите ваши .session файлы в эту папку")
                    
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '7':
                    # Создать search.txt
                    self.create_search_file()
                    input(f"\n{Fore.WHITE}Нажмите Enter для возврата в меню...")

                elif choice == '8':
                    # Выход
                    print(f"{Fore.GREEN}👋 До свидания!")
                    break

                else:
                    print(f"{Fore.RED}❌ Неверный выбор! Попробуйте снова.")

            except KeyboardInterrupt:
                print(f"\n{Fore.GREEN}👋 Программа завершена пользователем.")
                break
            except Exception as e:
                print(f"{Fore.RED}❌ Ошибка: {e}")


async def main():
    """Главная функция программы"""
    cli = CLI()
    await cli.run()


if __name__ == "__main__":
    # Запуск асинхронной функции
    asyncio.run(main())