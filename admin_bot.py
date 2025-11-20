
import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from database import db
from config import config
from bot import get_main_menu

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS

def get_admin_menu():
    keyboard = [
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="✅ Модерация заданий", callback_data="admin_moderate_tasks")],
        [InlineKeyboardButton(text="💸 Выплаты", callback_data="admin_withdrawals")],
        [InlineKeyboardButton(text="📋 Управление заданиями", callback_data="admin_tasks_manage")],
        [InlineKeyboardButton(text="📨 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data="admin_settings")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

async def admin_start_handler(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа к админ-панели")
        return
    
    await message.answer(
        "👨‍💼 Админ-панель Stars Farm\n\n"
        "Выберите действие:",
        reply_markup=get_admin_menu()
    )

async def admin_stats_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    stats = await db.get_stats()
    detailed_stats = await db.get_detailed_stats()
    
    # Генерация ASCII графика
    def generate_bar_chart(data, max_width=20):
        if not data:
            return ""
        max_val = max(data.values()) if data else 1
        chart = ""
        for label, value in data.items():
            bar_length = int((value / max_val) * max_width) if max_val > 0 else 0
            bar = "█" * bar_length + "░" * (max_width - bar_length)
            chart += f"{label}: {bar} {value}\n"
        return chart
    
    text = (
        f"📊 Статистика системы\n\n"
        f"👥 Всего пользователей: {stats['total_users']}\n"
        f"✅ Активных: {stats['active_users']}\n"
        f"💰 Заработано: {stats['total_earned']:.2f} ⭐\n"
        f"💸 Выплачено: {stats['total_paid']:.2f} ⭐\n"
        f"📈 Прибыль: {stats['profit']:.2f} ⭐\n\n"
        f"⏳ Заявок на вывод: {stats['pending_withdrawals_count']}\n"
        f"💵 Сумма заявок: {stats['pending_withdrawals_amount']:.2f} ⭐\n\n"
        f"📊 Активность по ботам:\n{generate_bar_chart(detailed_stats['bots_activity'])}\n"
        f"🎮 Популярные игры:\n{generate_bar_chart(detailed_stats['games_popularity'])}"
    )
    
    keyboard = [
        [InlineKeyboardButton(text="📈 Детальная статистика", callback_data="stats_detailed")],
        [InlineKeyboardButton(text="📊 График за неделю", callback_data="stats_week")],
        [InlineKeyboardButton(text="📉 График за месяц", callback_data="stats_month")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
    ]
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def admin_moderate_tasks_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    pending_tasks = await db.get_pending_task_moderations()
    
    if not pending_tasks:
        await callback.answer("Нет заданий на модерации", show_alert=True)
        return
    
    text = "✅ Задания на модерации:\n\n"
    keyboard = []
    
    for task in pending_tasks[:5]:  # Показываем первые 5
        text += f"📋 {task['title']}\n👤 @{task['username'] or task['first_name']}\n\n"
        keyboard.append([
            InlineKeyboardButton(text=f"✅ {task['id']}", callback_data=f"mod_approve_{task['id']}"),
            InlineKeyboardButton(text=f"❌ {task['id']}", callback_data=f"mod_reject_{task['id']}")
        ])
    
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def admin_moderate_approve_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    task_id = int(callback.data.split('_')[2])
    success = await db.moderate_task(task_id, True, "Одобрено администратором")
    
    if success:
        await callback.answer("✅ Задание одобрено", show_alert=True)
        await admin_moderate_tasks_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def admin_moderate_reject_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    task_id = int(callback.data.split('_')[2])
    success = await db.moderate_task(task_id, False, "Отклонено администратором")
    
    if success:
        await callback.answer("❌ Задание отклонено", show_alert=True)
        await admin_moderate_tasks_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def admin_withdrawals_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    withdrawals = await db.get_pending_withdrawals()
    
    if not withdrawals:
        await callback.answer("Нет заявок на вывод", show_alert=True)
        return
    
    text = "💸 Заявки на вывод:\n\n"
    keyboard = []
    
    for w in withdrawals[:5]:
        text += f"#{w['id']} - {w['stars']:.2f} ⭐\n👤 @{w['username'] or w['first_name']}\n\n"
        keyboard.append([
            InlineKeyboardButton(text=f"✅ #{w['id']}", callback_data=f"pay_approve_{w['id']}"),
            InlineKeyboardButton(text=f"❌ #{w['id']}", callback_data=f"pay_reject_{w['id']}")
        ])
    
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def admin_pay_approve_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    withdrawal_id = int(callback.data.split('_')[2])
    success = await db.process_withdrawal(withdrawal_id, True, "Выплачено")
    
    if success:
        await callback.answer("✅ Выплата подтверждена", show_alert=True)
        await admin_withdrawals_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def admin_pay_reject_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    withdrawal_id = int(callback.data.split('_')[2])
    success = await db.process_withdrawal(withdrawal_id, False, "Отклонено")
    
    if success:
        await callback.answer("❌ Заявка отклонена", show_alert=True)
        await admin_withdrawals_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def admin_tasks_manage_handler(callback: types.CallbackQuery):
    """Управление заданиями"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    tasks = await db.get_tasks()
    
    text = "📋 Управление заданиями\n\n"
    keyboard = []
    
    if tasks:
        for task in tasks[:10]:
            status_emoji = "✅" if task['enabled'] else "❌"
            text += f"{status_emoji} {task['title']} - {task['reward']} ⭐\n"
            keyboard.append([
                InlineKeyboardButton(text=f"✏️ {task['title'][:20]}", callback_data=f"task_edit_{task['id']}"),
                InlineKeyboardButton(text="🔄" if task['enabled'] else "✅", callback_data=f"task_toggle_{task['id']}"),
                InlineKeyboardButton(text="🗑️", callback_data=f"task_delete_{task['id']}")
            ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Создать задание", callback_data="task_create")])
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def task_toggle_handler(callback: types.CallbackQuery):
    """Включить/выключить задание"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    task_id = int(callback.data.split('_')[2])
    success = await db.toggle_task(task_id)
    
    if success:
        await callback.answer("✅ Статус изменен", show_alert=True)
        await admin_tasks_manage_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def task_delete_handler(callback: types.CallbackQuery):
    """Удалить задание"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    task_id = int(callback.data.split('_')[2])
    success = await db.delete_task(task_id)
    
    if success:
        await callback.answer("✅ Задание удалено", show_alert=True)
        await admin_tasks_manage_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

class BroadcastStates(StatesGroup):
    waiting_message = State()

async def admin_broadcast_handler(callback: types.CallbackQuery, state: FSMContext):
    """Запустить массовую рассылку"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    stats = await db.get_stats()
    
    await callback.message.edit_text(
        f"📨 Массовая рассылка\n\n"
        f"👥 Активных пользователей: {stats['active_users']}\n\n"
        f"Отправьте текст сообщения для рассылки:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_menu")]]
        )
    )
    await state.set_state(BroadcastStates.waiting_message)
    await callback.answer()

async def process_broadcast_message(message: types.Message, state: FSMContext, bot: Bot):
    """Обработать текст рассылки и запустить её"""
    if not is_admin(message.from_user.id):
        return
    
    broadcast_text = message.text
    users = await db.get_all_users()
    
    success_count = 0
    failed_count = 0
    
    status_msg = await message.answer(
        f"📨 Начинаю рассылку...\n"
        f"Всего пользователей: {len(users)}"
    )
    
    for user in users:
        try:
            await bot.send_message(user['id'], broadcast_text, reply_markup=get_main_menu())
            success_count += 1
            
            # Обновляем статус каждые 50 пользователей
            if success_count % 50 == 0:
                await status_msg.edit_text(
                    f"📨 Рассылка в процессе...\n"
                    f"✅ Отправлено: {success_count}\n"
                    f"❌ Ошибок: {failed_count}"
                )
            
            # Задержка чтобы не словить лимит
            await asyncio.sleep(0.05)
            
        except Exception as e:
            failed_count += 1
            logger.warning(f"Failed to send broadcast to {user['id']}: {e}")
    
    await status_msg.edit_text(
        f"✅ Рассылка завершена!\n\n"
        f"✅ Отправлено: {success_count}\n"
        f"❌ Ошибок: {failed_count}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ В меню", callback_data="admin_menu")]]
        )
    )
    
    await state.clear()

class TaskCreateStates(StatesGroup):
    waiting_type = State()
    waiting_title = State()
    waiting_description = State()
    waiting_url = State()
    waiting_reward = State()
    waiting_max_per_day = State()

async def task_create_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать создание задания"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    keyboard = [
        [InlineKeyboardButton(text="📱 Подписка на канал", callback_data="tasktype_channel")],
        [InlineKeyboardButton(text="👥 Вступление в группу", callback_data="tasktype_group")],
        [InlineKeyboardButton(text="🤖 Запуск бота", callback_data="tasktype_bot")],
        [InlineKeyboardButton(text="📹 Просмотр видео", callback_data="tasktype_video")],
        [InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_tasks_manage")]
    ]
    
    await callback.message.edit_text(
        "➕ Создание задания\n\nВыберите тип задания:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()

async def task_type_selected(callback: types.CallbackQuery, state: FSMContext):
    """Обработать выбор типа задания"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    task_type = callback.data.split('_')[1]
    await state.update_data(task_type=task_type)
    
    await callback.message.edit_text(
        f"➕ Создание задания: {task_type}\n\n"
        f"Введите название задания:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="admin_tasks_manage")]]
        )
    )
    await state.set_state(TaskCreateStates.waiting_title)
    await callback.answer()

async def process_task_title(message: types.Message, state: FSMContext):
    """Получить название задания"""
    if not is_admin(message.from_user.id):
        return
    
    await state.update_data(title=message.text)
    await message.answer("Введите описание задания:")
    await state.set_state(TaskCreateStates.waiting_description)

async def process_task_description(message: types.Message, state: FSMContext):
    """Получить описание задания"""
    if not is_admin(message.from_user.id):
        return
    
    await state.update_data(description=message.text)
    await message.answer("Введите URL (ссылку на канал/группу/бота/видео):")
    await state.set_state(TaskCreateStates.waiting_url)

async def process_task_url(message: types.Message, state: FSMContext):
    """Получить URL задания"""
    if not is_admin(message.from_user.id):
        return
    
    await state.update_data(url=message.text)
    await message.answer("Введите награду в Stars (например: 0.5):")
    await state.set_state(TaskCreateStates.waiting_reward)

async def process_task_reward(message: types.Message, state: FSMContext):
    """Получить награду задания"""
    if not is_admin(message.from_user.id):
        return
    
    try:
        reward = float(message.text)
        await state.update_data(reward=reward)
        await message.answer("Сколько раз можно выполнить в день? (например: 1):")
        await state.set_state(TaskCreateStates.waiting_max_per_day)
    except ValueError:
        await message.answer("❌ Введите корректное число")

async def process_task_max_per_day(message: types.Message, state: FSMContext):
    """Получить лимит выполнений и создать задание"""
    if not is_admin(message.from_user.id):
        return
    
    try:
        max_per_day = int(message.text)
        data = await state.get_data()
        
        # Создаем задание
        task_id = await db.add_task(
            bot_id=0,  # Задание доступно во всех ботах
            task_type=data['task_type'],
            title=data['title'],
            description=data['description'],
            url=data['url'],
            reward=data['reward'],
            max_per_day=max_per_day,
            requires_moderation=data['task_type'] in ['video', 'survey']
        )
        
        await message.answer(
            f"✅ Задание #{task_id} создано!\n\n"
            f"📋 {data['title']}\n"
            f"💰 Награда: {data['reward']} ⭐\n"
            f"🔄 Лимит: {max_per_day} раз/день",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="◀️ К заданиям", callback_data="admin_tasks_manage")]]
            )
        )
        await state.clear()
        
    except ValueError:
        await message.answer("❌ Введите корректное целое число")

async def admin_menu_handler(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await callback.message.edit_text(
        "👨‍💼 Админ-панель Stars Farm\n\nВыберите действие:",
        reply_markup=get_admin_menu()
    )
    await callback.answer()

async def admin_settings_handler(callback: types.CallbackQuery):
    """Настройки системы"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    keyboard = [
        [InlineKeyboardButton(text="🤖 Управление ботами", callback_data="setting_bots")],
        [InlineKeyboardButton(text="📢 Push-уведомления", callback_data="setting_push")],
        [InlineKeyboardButton(text="🎨 Главное меню ботов", callback_data="setting_menu")],
        [InlineKeyboardButton(text="💰 Минимальный вывод", callback_data="setting_min_withdrawal")],
        [InlineKeyboardButton(text="🎁 Ежедневный бонус", callback_data="setting_daily_bonus")],
        [InlineKeyboardButton(text="🎲 Цена лотереи", callback_data="setting_lottery_price")],
        [InlineKeyboardButton(text="🤖 Цена AI запросов", callback_data="setting_ai_price")],
        [InlineKeyboardButton(text="📢 Каналы для подписки", callback_data="setting_channels")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
    ]
    
    text = (
        f"⚙️ Настройки системы\n\n"
        f"💰 Минимум вывода: {config.MIN_WITHDRAWAL} ⭐\n"
        f"🎁 Ежедневный бонус: {config.DAILY_BONUS} ⭐\n"
        f"🎲 Билет лотереи: {config.LOTTERY_TICKET_PRICE} ⭐\n"
        f"🤖 AI запрос: {config.GENAI_PRICE} ⭐\n"
        f"📢 Каналов: {len(config.REQUIRED_CHANNELS)}\n"
    )
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def setting_bots_handler(callback: types.CallbackQuery):
    """Управление токенами ботов"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    all_bots = await db.get_all_bots_info()
    
    text = "🤖 Управление ботами:\n\n"
    keyboard = []
    
    for bot in all_bots:
        status = "✅" if bot['enabled'] else "❌"
        text += f"{status} @{bot['bot_username']} ({bot['bot_type']})\n"
        keyboard.append([
            InlineKeyboardButton(text=f"⚙️ {bot['bot_username'][:20]}", callback_data=f"bot_manage_{bot['id']}"),
            InlineKeyboardButton(text="🔄" if bot['enabled'] else "✅", callback_data=f"bot_toggle_{bot['id']}")
        ])
    
    keyboard.append([InlineKeyboardButton(text="➕ Добавить бота", callback_data="bot_add")])
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_settings")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def setting_push_handler(callback: types.CallbackQuery):
    """Настройки push-уведомлений"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    push_settings = await db.get_push_settings()
    
    text = (
        f"📢 Push-уведомления\n\n"
        f"Режим: {push_settings.get('mode', 'manual')}\n"
        f"Бонусы: {'✅' if push_settings.get('bonus_enabled') else '❌'}\n"
        f"Задания: {'✅' if push_settings.get('tasks_enabled') else '❌'}\n"
        f"Кросс-промо: {'✅' if push_settings.get('crosspromo_enabled') else '❌'}\n\n"
        f"Автоматические времена:\n"
        f"Утро: {push_settings.get('morning_time', '09:00')}\n"
        f"Вечер: {push_settings.get('evening_time', '20:00')}\n"
    )
    
    keyboard = [
        [InlineKeyboardButton(text="🔄 Режим", callback_data="push_mode")],
        [InlineKeyboardButton(text="🎁 Бонусы", callback_data="push_toggle_bonus"),
         InlineKeyboardButton(text="📋 Задания", callback_data="push_toggle_tasks")],
        [InlineKeyboardButton(text="🤖 Кросс-промо", callback_data="push_toggle_crosspromo")],
        [InlineKeyboardButton(text="⏰ Времена", callback_data="push_times")],
        [InlineKeyboardButton(text="📤 Отправить сейчас", callback_data="push_send_now")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_settings")]
    ]
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def setting_menu_handler(callback: types.CallbackQuery):
    """Настройка главного меню ботов"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    menu_settings = await db.get_menu_settings()
    
    text = "🎨 Настройка главного меню:\n\n"
    
    menu_items = {
        'buy_stars': '💰 Купить Stars',
        'tasks': '📋 Задания',
        'daily_bonus': '🎁 Ежедневный бонус',
        'lottery': '🎲 Лотерея',
        'chat_gpt': '💬 Chat-GPT',
        'gen_image': '🖼️ Фото AI',
        'gen_video': '🎥 Видео AI',
        'games': '🎮 Игры',
        'cross_promo': '🤖 Другие боты',
        'withdraw': '📤 Вывод',
        'referrals': '👥 Рефералы',
        'profile': '📊 Профиль'
    }
    
    keyboard = []
    for key, label in menu_items.items():
        enabled = menu_settings.get(key, True)
        status = "✅" if enabled else "❌"
        text += f"{status} {label}\n"
        keyboard.append([InlineKeyboardButton(
            text=f"{status} {label}",
            callback_data=f"menu_toggle_{key}"
        )])
    
    keyboard.append([InlineKeyboardButton(text="🔄 Сбросить по умолчанию", callback_data="menu_reset")])
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_settings")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

class SettingsStates(StatesGroup):
    waiting_min_withdrawal = State()
    waiting_daily_bonus = State()
    waiting_lottery_price = State()
    waiting_ai_price = State()
    waiting_channel = State()

async def setting_channels_handler(callback: types.CallbackQuery):
    """Управление обязательными каналами"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    text = "📢 Обязательные каналы:\n\n"
    keyboard = []
    
    for i, channel in enumerate(config.REQUIRED_CHANNELS, 1):
        text += f"{i}. {channel}\n"
        keyboard.append([InlineKeyboardButton(text=f"🗑️ {channel}", callback_data=f"channel_remove_{i-1}")])

async def bot_toggle_handler(callback: types.CallbackQuery):
    """Переключить статус бота"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    bot_id = int(callback.data.split('_')[2])
    await db.toggle_bot_status(bot_id)
    await callback.answer("✅ Статус изменен", show_alert=True)
    await setting_bots_handler(callback)

async def menu_toggle_handler(callback: types.CallbackQuery):
    """Переключить видимость пункта меню"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    item_key = callback.data.split('_', 2)[2]
    await db.toggle_menu_item(item_key)
    await callback.answer("✅ Настройка изменена", show_alert=True)
    await setting_menu_handler(callback)

async def push_toggle_handler(callback: types.CallbackQuery):
    """Переключить настройку push-уведомлений"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    setting_key = callback.data.split('_', 2)[2]
    current = await db.get_push_settings()
    new_value = not current.get(setting_key, False)
    await db.set_setting(f'{setting_key}_enabled', str(new_value))
    await callback.answer("✅ Настройка изменена", show_alert=True)
    await setting_push_handler(callback)

async def stats_detailed_handler(callback: types.CallbackQuery):
    """Детальная статистика"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    async with db.pool.acquire() as conn:
        total_tasks = await conn.fetchval('SELECT COUNT(*) FROM user_tasks WHERE status = $1', 'approved')
        total_games = await conn.fetchval('SELECT COUNT(*) FROM games_log')
        total_refs = await conn.fetchval('SELECT COUNT(*) FROM users WHERE invited_by IS NOT NULL')
        avg_balance = await conn.fetchval('SELECT AVG(real_stars + virtual_stars) FROM users')
    
    text = (
        f"📊 Детальная статистика\n\n"
        f"✅ Выполнено заданий: {total_tasks}\n"
        f"🎮 Сыграно игр: {total_games}\n"
        f"👥 Приглашено рефералов: {total_refs}\n"
        f"💰 Средний баланс: {avg_balance:.2f} ⭐\n"
    )
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="admin_stats")]]
        )
    )
    await callback.answer()

    
    keyboard.append([InlineKeyboardButton(text="➕ Добавить канал", callback_data="channel_add")])
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_settings")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def channel_add_handler(callback: types.CallbackQuery, state: FSMContext):
    """Добавить обязательный канал"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await callback.message.edit_text(
        "➕ Добавление канала\n\n"
        "Введите username канала (например: @mychannel) или ID:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="setting_channels")]]
        )
    )
    await state.set_state(SettingsStates.waiting_channel)
    await callback.answer()

async def process_channel_add(message: types.Message, state: FSMContext):
    """Обработать добавление канала"""
    if not is_admin(message.from_user.id):
        return
    
    channel = message.text.strip()
    if channel not in config.REQUIRED_CHANNELS:
        config.REQUIRED_CHANNELS.append(channel)
        await db.set_setting('required_channels', ','.join(config.REQUIRED_CHANNELS))
        await message.answer(
            f"✅ Канал {channel} добавлен!",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="◀️ К каналам", callback_data="setting_channels")]]
            )
        )
    else:
        await message.answer("❌ Канал уже добавлен")
    
    await state.clear()

async def channel_remove_handler(callback: types.CallbackQuery):
    """Удалить обязательный канал"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    index = int(callback.data.split('_')[2])
    if 0 <= index < len(config.REQUIRED_CHANNELS):
        removed = config.REQUIRED_CHANNELS.pop(index)
        await db.set_setting('required_channels', ','.join(config.REQUIRED_CHANNELS))
        await callback.answer(f"✅ Канал {removed} удален", show_alert=True)
        await setting_channels_handler(callback)
    else:
        await callback.answer("❌ Ошибка", show_alert=True)

async def admin_users_handler(callback: types.CallbackQuery):
    """Управление пользователями"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    stats = await db.get_stats()
    
    keyboard = [
        [InlineKeyboardButton(text="📋 Список пользователей", callback_data="users_list")],
        [InlineKeyboardButton(text="🔍 Поиск пользователя", callback_data="users_search")],
        [InlineKeyboardButton(text="🚫 Заблокированные", callback_data="users_blocked")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
    ]
    
    text = (
        f"👥 Управление пользователями\n\n"
        f"Всего: {stats['total_users']}\n"
        f"Активных: {stats['active_users']}\n"
    )
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def users_list_handler(callback: types.CallbackQuery):
    """Список пользователей"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    users = await db.get_all_users()
    
    text = "📋 Последние пользователи:\n\n"
    keyboard = []
    
    for user in users[:10]:
        username = user.get('username') or user.get('first_name', 'Аноним')
        status = "✅" if user['is_active'] else "❌"
        text += f"{status} @{username} - {user['real_stars']:.2f} ⭐\n"
        keyboard.append([
            InlineKeyboardButton(text=f"👤 {username[:20]}", callback_data=f"user_info_{user['id']}")
        ])
    
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def user_info_handler(callback: types.CallbackQuery):
    """Информация о пользователе"""
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split('_')[2])
    user = await db.get_user(user_id)
    
    if not user:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    referrals = await db.get_referrals(user_id)
    
    text = (
        f"👤 Информация о пользователе\n\n"
        f"ID: {user['id']}\n"
        f"Username: @{user.get('username', 'нет')}\n"
        f"Имя: {user.get('first_name', 'Аноним')}\n"
        f"Статус: {'✅ Активен' if user['is_active'] else '❌ Неактивен'}\n\n"
        f"💰 Баланс:\n"
        f"Реальные: {user['real_stars']:.2f} ⭐\n"
        f"Виртуальные: {user['virtual_stars']:.2f} ⭐\n\n"
        f"👥 Рефералов: {len(referrals)}\n"
        f"📅 Регистрация: {user['created_at']}\n"
    )
    
    keyboard = [
        [InlineKeyboardButton(text="💰 Начислить Stars", callback_data=f"user_add_stars_{user_id}"),
         InlineKeyboardButton(text="💸 Списать Stars", callback_data=f"user_sub_stars_{user_id}")],
        [InlineKeyboardButton(text="🚫 Заблокировать", callback_data=f"user_block_{user_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="users_list")]
    ]
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

def create_admin_bot(token: str) -> tuple[Bot, Dispatcher]:
    bot = Bot(token=token)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)
    
    dp.message.register(admin_start_handler, Command("start"))
    dp.callback_query.register(admin_stats_handler, F.data == "admin_stats")
    dp.callback_query.register(admin_moderate_tasks_handler, F.data == "admin_moderate_tasks")
    dp.callback_query.register(admin_withdrawals_handler, F.data == "admin_withdrawals")
    dp.callback_query.register(admin_moderate_approve_handler, F.data.startswith("mod_approve_"))
    dp.callback_query.register(admin_moderate_reject_handler, F.data.startswith("mod_reject_"))
    dp.callback_query.register(admin_pay_approve_handler, F.data.startswith("pay_approve_"))
    dp.callback_query.register(admin_pay_reject_handler, F.data.startswith("pay_reject_"))
    dp.callback_query.register(admin_tasks_manage_handler, F.data == "admin_tasks_manage")
    dp.callback_query.register(admin_broadcast_handler, F.data == "admin_broadcast")
    dp.callback_query.register(task_create_handler, F.data == "task_create")
    dp.callback_query.register(task_type_selected, F.data.startswith("tasktype_"))
    dp.callback_query.register(task_toggle_handler, F.data.startswith("task_toggle_"))
    dp.callback_query.register(task_delete_handler, F.data.startswith("task_delete_"))
    dp.callback_query.register(admin_settings_handler, F.data == "admin_settings")
    dp.callback_query.register(setting_channels_handler, F.data == "setting_channels")
    dp.callback_query.register(channel_add_handler, F.data == "channel_add")
    dp.callback_query.register(channel_remove_handler, F.data.startswith("channel_remove_"))
    dp.callback_query.register(admin_users_handler, F.data == "admin_users")
    dp.callback_query.register(users_list_handler, F.data == "users_list")
    dp.callback_query.register(user_info_handler, F.data.startswith("user_info_"))
    dp.callback_query.register(admin_menu_handler, F.data == "admin_menu")
    
    # Новые обработчики настроек
    dp.callback_query.register(setting_bots_handler, F.data == "setting_bots")
    dp.callback_query.register(setting_push_handler, F.data == "setting_push")
    dp.callback_query.register(setting_menu_handler, F.data == "setting_menu")
    dp.callback_query.register(bot_toggle_handler, F.data.startswith("bot_toggle_"))
    dp.callback_query.register(menu_toggle_handler, F.data.startswith("menu_toggle_"))
    dp.callback_query.register(push_toggle_handler, F.data.startswith("push_toggle_"))
    
    # FSM handlers для создания заданий
    dp.message.register(process_task_title, TaskCreateStates.waiting_title)
    dp.message.register(process_task_description, TaskCreateStates.waiting_description)
    dp.message.register(process_task_url, TaskCreateStates.waiting_url)
    dp.message.register(process_task_reward, TaskCreateStates.waiting_reward)
    dp.message.register(process_task_max_per_day, TaskCreateStates.waiting_max_per_day)
    
    # FSM handlers для настроек
    dp.message.register(process_channel_add, SettingsStates.waiting_channel)
    
    # Рассылка
    dp.message.register(lambda m, s: process_broadcast_message(m, s, bot), BroadcastStates.waiting_message)
    
    return bot, dp

async def run_admin_bot(token: str):
    bot, dp = create_admin_bot(token)
    try:
        logger.info("Admin bot starting...")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
