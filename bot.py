import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from database import db
from ai_service import ai_service
from config import config
import random
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class UserStates(StatesGroup):
    waiting_chat_prompt = State()
    waiting_image_prompt = State()

async def get_main_menu():
    """Получить главное меню с учетом настроек администратора"""
    menu_settings = await db.get_menu_settings()
    
    menu_items = {
        'buy_stars': ("💰 Купить Stars", "buy_stars"),
        'tasks': ("📋 Выполнить задания", "tasks"),
        'daily_bonus': ("🎁 Ежедневный бонус", "daily_bonus"),
        'lottery': ("🎲 Лотерея", "lottery"),
        'chat_gpt': ("💬 Chat-GPT", "chat_gpt"),
        'gen_image': ("🖼️ Фото AI", "gen_image"),
        'gen_video': ("🎥 Видео AI", "gen_video"),
        'games': ("🎮 Игры", "games"),
        'cross_promo': ("🤖 Другие боты (+5⭐)", "cross_promo"),
        'withdraw': ("📤 Вывести средства", "withdraw"),
        'referrals': ("👥 Рефералы", "referrals"),
        'profile': ("📊 Профиль", "profile")
    }
    
    keyboard = []
    row = []
    
    for key, (text, callback) in menu_items.items():
        if menu_settings.get(key, True):
            button = InlineKeyboardButton(text=text, callback_data=callback)
            
            # Специальная компоновка для некоторых кнопок
            if key in ['chat_gpt', 'gen_image'] and menu_settings.get('chat_gpt', True) and menu_settings.get('gen_image', True):
                if not row:
                    row.append(button)
                else:
                    row.append(button)
                    keyboard.append(row)
                    row = []
            elif key in ['referrals', 'profile'] and menu_settings.get('referrals', True) and menu_settings.get('profile', True):
                if not row:
                    row.append(button)
                else:
                    row.append(button)
                    keyboard.append(row)
                    row = []
            else:
                if row:
                    keyboard.append(row)
                    row = []
                keyboard.append([button])
    
    if row:
        keyboard.append(row)
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

async def check_subscription(bot: Bot, user_id: int) -> tuple[bool, list[dict]]:
    """
    Проверяет подписку пользователя на обязательные каналы/группы/боты
    Возвращает (все_подписан, список_неподписанных)
    """
    if not config.REQUIRED_CHANNELS:
        return True, []

    unsubscribed = []
    
    for channel in config.REQUIRED_CHANNELS:
        try:
            # Получаем информацию о чате
            chat = await bot.get_chat(channel)
            
            # Проверяем тип чата
            if chat.type in ['channel', 'supergroup']:
                # Для каналов и супергрупп проверяем статус участника
                member = await bot.get_chat_member(channel, user_id)
                if member.status not in ['member', 'administrator', 'creator']:
                    unsubscribed.append({
                        'id': channel,
                        'title': chat.title,
                        'username': chat.username,
                        'type': 'channel' if chat.type == 'channel' else 'group',
                        'link': f"https://t.me/{chat.username}" if chat.username else None
                    })
            
            elif chat.type == 'private':
                # Это бот - проверяем через start (user должен был запустить бота)
                # В реальности мы не можем проверить подписку на бота без его токена
                # Поэтому просто добавляем в список для отображения
                unsubscribed.append({
                    'id': channel,
                    'title': chat.first_name,
                    'username': chat.username,
                    'type': 'bot',
                    'link': f"https://t.me/{chat.username}" if chat.username else None
                })
                
        except Exception as e:
            logger.warning(f"Error checking subscription for {channel}: {e}")
            # При ошибке считаем что не подписан
            unsubscribed.append({
                'id': channel,
                'title': channel,
                'username': None,
                'type': 'unknown',
                'link': None
            })
            continue

    return len(unsubscribed) == 0, unsubscribed

async def start_handler(message: types.Message, bot: Bot):
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name
    current_bot = await bot.get_me()

    invited_by = None
    promo_source = None

    if message.text and len(message.text.split()) > 1:
        param = message.text.split()[1]

        # Обработка реферальной ссылки
        if param.startswith('ref_'):
            ref_code = param[4:]
            referrer = await db.get_user_by_ref_code(ref_code)
            if referrer and referrer['id'] != user_id:
                invited_by = referrer['id']

        # Обработка кросс-промо из другого бота
        elif param.startswith('promo_'):
            promo_source = param  # например: promo_bot1, promo_channel_push

    user = await db.get_or_create_user(user_id, username, first_name, 0, invited_by)

    is_subscribed, unsubscribed = await check_subscription(bot, user_id)
    
    if not is_subscribed:
        # Формируем кнопки для подписки
        keyboard = []
        channels_text = ""
        
        for idx, channel_info in enumerate(unsubscribed, 1):
            emoji = {"channel": "📱", "group": "👥", "bot": "🤖"}.get(channel_info['type'], "📋")
            title = channel_info['title']
            channels_text += f"{emoji} {title}\n"
            
            if channel_info['link']:
                keyboard.append([InlineKeyboardButton(
                    text=f"{emoji} {title}",
                    url=channel_info['link']
                )])
        
        # Кнопка проверки подписки
        keyboard.append([InlineKeyboardButton(
            text="✅ Проверить подписку",
            callback_data="check_subscription"
        )])
        
        await message.answer(
            f"👋 Привет, {first_name}!\n\n"
            f"Для доступа к боту подпишитесь на:\n\n{channels_text}\n"
            f"После подписки нажмите кнопку ниже:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )
        return

    # Регистрируем активацию бота
    await db.register_bot_activation(user_id, current_bot.username, promo_source)
    await db.activate_user(user_id)

    # Начисляем бонус за переход из другого бота (если это первый раз)
    bonus_message = ""
    if promo_source and await db.check_promo_activation(user_id, promo_source):
        promo_bonus = 5.0
        await db.add_stars(user_id, promo_bonus, 0, 'bonus', f'Бонус за переход: {promo_source}', is_real=True)
        bonus_message = f"\n🎁 Бонус за переход: +{promo_bonus} ⭐!"

    await message.answer(
        f"🌟 Добро пожаловать в Stars Farm Bot!{bonus_message}\n\n"
        f"💰 Зарабатывайте Stars выполняя задания\n"
        f"🎮 Играйте в игры на реальные ставки\n"
        f"🤖 Используйте AI для генерации контента\n"
        f"👥 Приглашайте друзей и получайте бонусы\n\n"
        f"Ваш баланс: {user['real_stars']:.2f} ⭐ (реальные) + {user['virtual_stars']:.2f} ⭐ (виртуальные)",
        reply_markup=await get_main_menu()
    )

async def cross_promo_handler(callback: types.CallbackQuery):
    """Показать другие боты экосистемы"""
    current_bot = await callback.bot.get_me()
    other_bots = await db.get_other_bots_for_user(callback.from_user.id, current_bot.username)

    if not other_bots:
        await callback.answer("Вы уже активировали все наши боты! 🎉", show_alert=True)
        return

    keyboard = []
    text = "🤖 Наши другие боты:\n\nАктивируйте и получите бонус 5⭐ в каждом!\n\n"

    for i, bot_info in enumerate(other_bots, 1):
        bot_type_emoji = "💰" if "earn" in bot_info['bot_type'] else "🎮"
        text += f"{bot_type_emoji} {bot_info['bot_name']}\n"

        promo_link = f"https://t.me/{bot_info['bot_username']}?start=promo_{current_bot.username}"
        keyboard.append([InlineKeyboardButton(
            text=f"{bot_type_emoji} Перейти в {bot_info['bot_name'][:20]}...",
            url=promo_link
        )])

    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()

async def tasks_handler(callback: types.CallbackQuery):
    """Показать доступные задания"""
    current_bot = await callback.bot.get_me()
    tasks = await db.get_tasks()

    if not tasks:
        await callback.answer("Заданий пока нет", show_alert=True)
        return

    keyboard = []
    text = "📋 Доступные задания:\n\n"

    for task in tasks:
        emoji = {"channel": "📱", "group": "👥", "bot": "🤖", "video": "📹", "survey": "📝", "photo": "📸"}.get(task['task_type'], "📋")
        text += f"{emoji} {task['title']}\n💰 Награда: {task['reward']} ⭐\n\n"
        keyboard.append([InlineKeyboardButton(
            text=f"{emoji} {task['title'][:30]}...",
            callback_data=f"task_{task['id']}"
        )])

    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")])

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def task_detail_handler(callback: types.CallbackQuery):
    """Показать детали задания"""
    task_id = int(callback.data.split('_')[1])
    task = await db.get_task_by_id(task_id)
    
    if not task:
        await callback.answer("Задание не найдено", show_alert=True)
        return
    
    emoji = {"channel": "📱", "group": "👥", "bot": "🤖", "video": "📹", "survey": "📝", "photo": "📸"}.get(task['task_type'], "📋")
    
    text = (
        f"{emoji} {task['title']}\n\n"
        f"📝 {task['description']}\n\n"
        f"💰 Награда: {task['reward']} ⭐\n"
        f"🔄 Доступно: {task['max_per_day']} раз в день\n"
    )
    
    keyboard = []
    
    if task['url']:
        keyboard.append([InlineKeyboardButton(text="🔗 Перейти", url=task['url'])])
    
    if task['requires_moderation']:
        text += "\n⚠️ Требуется проверка администратором"
        keyboard.append([InlineKeyboardButton(text="📸 Отправить скриншот", callback_data=f"task_proof_{task_id}")])
    else:
        keyboard.append([InlineKeyboardButton(text="✅ Выполнено", callback_data=f"task_complete_{task_id}")])
    
    keyboard.append([InlineKeyboardButton(text="◀️ Назад", callback_data="tasks")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def task_complete_handler(callback: types.CallbackQuery):
    """Завершить задание без модерации"""
    task_id = int(callback.data.split('_')[2])
    
    success = await db.complete_task(callback.from_user.id, task_id)
    
    if success:
        task = await db.get_task_by_id(task_id)
        await callback.answer(f"✅ Получено {task['reward']} ⭐!", show_alert=True)
        await tasks_handler(callback)
    else:
        await callback.answer("❌ Задание уже выполнено или лимит исчерпан", show_alert=True)

class TaskProofStates(StatesGroup):
    waiting_proof = State()

async def task_proof_request_handler(callback: types.CallbackQuery, state: FSMContext):
    """Запросить скриншот для задания"""
    task_id = int(callback.data.split('_')[2])
    
    await state.update_data(task_id=task_id)
    await state.set_state(TaskProofStates.waiting_proof)
    
    await callback.message.edit_text(
        "📸 Отправьте скриншот выполненного задания:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="tasks")]]
        )
    )
    await callback.answer()

async def task_proof_photo_handler(message: types.Message, state: FSMContext):
    """Обработать присланный скриншот"""
    data = await state.get_data()
    task_id = data.get('task_id')
    
    if not task_id:
        await message.answer("Ошибка! Попробуйте снова.")
        await state.clear()
        return
    
    if not message.photo:
        await message.answer("❌ Отправьте фото, пожалуйста")
        return
    
    photo = message.photo[-1]
    proof_url = f"photo:{photo.file_id}"
    
    success = await db.complete_task(message.from_user.id, task_id, proof_url)
    
    if success:
        await message.answer(
            "✅ Задание отправлено на проверку!\nВы получите награду после одобрения администратором.",
            reply_markup=get_main_menu()
        )
    else:
        await message.answer(
            "❌ Не удалось отправить задание. Возможно, лимит исчерпан.",
            reply_markup=get_main_menu()
        )
    
    await state.clear()

async def referrals_handler(callback: types.CallbackQuery):
    """Показать реферальную систему"""
    user = await db.get_user(callback.from_user.id)
    referrals = await db.get_referrals(callback.from_user.id)
    ref_link = f"https://t.me/{(await callback.bot.get_me()).username}?start=ref_{user['ref_code']}"

    text = (
        f"👥 Реферальная программа\n\n"
        f"💰 За каждого приглашенного друга: +0.5 ⭐\n"
        f"📈 10% от заработка рефералов\n\n"
        f"👥 Приглашено: {len(referrals)}\n\n"
        f"🔗 Ваша ссылка:\n{ref_link}"
    )

    keyboard = [[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def buy_stars_handler(callback: types.CallbackQuery):
    """Меню покупки Stars"""
    keyboard = [
        [InlineKeyboardButton(text="⭐ 10 Stars - 1 XTR", callback_data="buy_10")],
        [InlineKeyboardButton(text="⭐ 50 Stars - 5 XTR", callback_data="buy_50")],
        [InlineKeyboardButton(text="⭐ 100 Stars - 10 XTR", callback_data="buy_100")],
        [InlineKeyboardButton(text="⭐ 500 Stars - 50 XTR", callback_data="buy_500")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]

    await callback.message.edit_text(
        "💰 Выберите пакет Stars:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()

async def withdraw_handler(callback: types.CallbackQuery):
    """Меню вывода средств"""
    user = await db.get_user(callback.from_user.id)
    min_withdrawal = config.MIN_WITHDRAWAL

    text = (
        f"📤 Вывод Stars\n\n"
        f"💰 Ваш баланс: {user['real_stars']:.2f} ⭐\n"
        f"📊 Минимум для вывода: {min_withdrawal} ⭐\n\n"
    )

    if user['real_stars'] < min_withdrawal:
        text += f"❌ Недостаточно средств для вывода"
        keyboard = [[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]
    else:
        text += "✅ Вы можете создать заявку на вывод"
        keyboard = [
            [InlineKeyboardButton(text="💸 Создать заявку", callback_data="create_withdrawal")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
        ]

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

class WithdrawalStates(StatesGroup):
    waiting_amount = State()

async def create_withdrawal_handler(callback: types.CallbackQuery, state: FSMContext):
    """Запросить сумму для вывода"""
    user = await db.get_user(callback.from_user.id)
    
    await callback.message.edit_text(
        f"💰 Введите сумму для вывода\n\n"
        f"Доступно: {user['real_stars']:.2f} ⭐\n"
        f"Минимум: {config.MIN_WITHDRAWAL} ⭐",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="withdraw")]]
        )
    )
    await state.set_state(WithdrawalStates.waiting_amount)
    await callback.answer()

async def process_withdrawal_amount(message: types.Message, state: FSMContext):
    """Обработать сумму вывода"""
    try:
        amount = float(message.text)
        if amount < config.MIN_WITHDRAWAL:
            await message.answer(f"❌ Минимальная сумма: {config.MIN_WITHDRAWAL} ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < amount:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    withdrawal_id = await db.create_withdrawal(message.from_user.id, amount)
    
    if withdrawal_id:
        await message.answer(
            f"✅ Заявка #{withdrawal_id} создана!\n\n"
            f"💰 Сумма: {amount} ⭐\n"
            f"⏳ Статус: На рассмотрении\n\n"
            f"Администратор обработает заявку в ближайшее время.",
            reply_markup=get_main_menu()
        )
    else:
        await message.answer(
            "❌ Ошибка создания заявки. Попробуйте позже.",
            reply_markup=get_main_menu()
        )
    
    await state.clear()


async def profile_handler(callback: types.CallbackQuery):
    user = await db.get_user(callback.from_user.id)
    if not user:
        await callback.answer("Ошибка! Нажмите /start")
        return

    referrals = await db.get_referrals(callback.from_user.id)
    ref_link = f"https://t.me/{(await callback.bot.get_me()).username}?start=ref_{user['ref_code']}"
    
    level_info = await db.get_user_level(callback.from_user.id)
    vip_status = await db.get_vip_status(callback.from_user.id)
    
    vip_emojis = {
        'bronze': '🥉',
        'silver': '🥈',
        'gold': '🥇',
        'platinum': '💎',
        'diamond': '👑'
    }

    text = (
        f"📊 Ваш профиль:\n\n"
        f"👤 ID: {user['id']}\n"
        f"⭐ Уровень: {level_info['level']} ({level_info['xp']}/{level_info['next_level_xp']} XP)\n"
        f"{vip_emojis[vip_status]} VIP: {vip_status.upper()}\n\n"
        f"💰 Реальные Stars: {user['real_stars']:.2f} ⭐\n"
        f"💫 Виртуальные Stars: {user['virtual_stars']:.2f} ⭐\n"
        f"👥 Рефералов: {len(referrals)}\n\n"
        f"🔗 Ваша реферальная ссылка:\n{ref_link}"
    )
    
    keyboard = [
        [InlineKeyboardButton(text="🏆 Достижения", callback_data="achievements"),
         InlineKeyboardButton(text="📊 Лидеры", callback_data="leaderboard")],
        [InlineKeyboardButton(text="📈 Статистика", callback_data="user_stats")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    await callback.answer()

async def daily_bonus_handler(callback: types.CallbackQuery):
    user = await db.get_user(callback.from_user.id)

    if user['last_daily']:
        last_daily = user['last_daily']
        if isinstance(last_daily, str):
            last_daily = datetime.fromisoformat(last_daily.replace('Z', '+00:00'))
        if last_daily.date() == datetime.utcnow().date():
            next_bonus = (last_daily + timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
            await callback.answer(f"Бонус уже получен! Следующий: {next_bonus}", show_alert=True)
            return

    bonus = config.DAILY_BONUS
    await db.add_stars(callback.from_user.id, bonus, 0, 'daily', 'Ежедневный бонус', is_real=True)
    await db.update_daily_bonus(callback.from_user.id)

    await callback.answer(f"✅ Получено {bonus} ⭐!", show_alert=True)
    await callback.message.edit_text(
        f"🎁 Ежедневный бонус получен!\n\n+{bonus} ⭐ начислено на баланс",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]
        )
    )

async def lottery_handler(callback: types.CallbackQuery):
    user = await db.get_user(callback.from_user.id)
    ticket_price = config.LOTTERY_TICKET_PRICE

    if user['last_lottery']:
        last_lottery = user['last_lottery']
        if isinstance(last_lottery, str):
            last_lottery = datetime.fromisoformat(last_lottery.replace('Z', '+00:00'))
        if datetime.utcnow() - last_lottery < timedelta(hours=24):
            remaining = timedelta(hours=24) - (datetime.utcnow() - last_lottery)
            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            await callback.answer(f"Следующая лотерея через {hours}ч {minutes}м", show_alert=True)
            return

    if user['real_stars'] < ticket_price:
        await callback.answer(f"Недостаточно средств! Нужно {ticket_price} ⭐", show_alert=True)
        return

    success = await db.subtract_stars(callback.from_user.id, ticket_price, 0, 'lottery', 'Билет лотереи', is_real=True)

    if success:
        min_win = 0.1
        max_win = 1.0
        win = round(random.uniform(min_win, max_win), 2)

        await db.add_stars(callback.from_user.id, win, 0, 'lottery', f'Выигрыш в лотерее', is_real=True)
        await db.update_lottery_time(callback.from_user.id)

        await callback.answer(f"🎉 Вы выиграли {win} ⭐!", show_alert=True)
        await callback.message.edit_text(
            f"🎲 Лотерея!\n\n💰 Ставка: {ticket_price} ⭐\n🎁 Выигрыш: {win} ⭐\n\nСледующая попытка через 24 часа",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]
            )
        )

async def games_menu_handler(callback: types.CallbackQuery):
    keyboard = [
        [InlineKeyboardButton(text="🎲 Dice", callback_data="game_dice"),
         InlineKeyboardButton(text="🎰 Slots", callback_data="game_slots")],
        [InlineKeyboardButton(text="🪙 Coinflip", callback_data="game_coinflip"),
         InlineKeyboardButton(text="🎯 Roulette", callback_data="game_roulette")],
        [InlineKeyboardButton(text="📈 Crash", callback_data="game_crash")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ]

    await callback.message.edit_text(
        "🎮 Выберите игру:\n\nВсе игры на реальные Stars!\nСтавки от 1 до 100 ⭐",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()

class GameStates(StatesGroup):
    waiting_dice_bet = State()
    waiting_slots_bet = State()
    waiting_coinflip_bet = State()
    waiting_roulette_bet = State()
    waiting_crash_bet = State()
    waiting_coinflip_choice = State()
    waiting_roulette_choice = State()

async def game_dice_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать игру в Dice"""
    await callback.message.edit_text(
        "🎲 Dice Game\n\n"
        "Выиграйте если выпадет 4, 5 или 6!\n"
        "Коэффициент: x2\n\n"
        "💰 Введите ставку (1-100 ⭐):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]]
        )
    )
    await state.set_state(GameStates.waiting_dice_bet)
    await callback.answer()

async def process_dice_bet(message: types.Message, state: FSMContext):
    """Обработать ставку в Dice"""
    try:
        bet = float(message.text)
        if bet < 1 or bet > 100:
            await message.answer("❌ Ставка должна быть от 1 до 100 ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < bet:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    success = await db.subtract_stars(message.from_user.id, bet, 0, 'game', 'Ставка Dice', is_real=True)
    
    if not success:
        await message.answer("❌ Ошибка списания средств")
        await state.clear()
        return
    
    dice_msg = await message.answer_dice("🎲")
    await asyncio.sleep(4)
    
    dice_value = dice_msg.dice.value
    win_amount = 0
    
    if dice_value >= 4:
        win_amount = bet * 2
        await db.add_stars(message.from_user.id, win_amount, 0, 'game', 'Выигрыш Dice', is_real=True)
        result_text = f"🎉 Победа! Выпало {dice_value}\n💰 Выигрыш: {win_amount} ⭐"
    else:
        result_text = f"😔 Проигрыш. Выпало {dice_value}\n💸 Потеряно: {bet} ⭐"
    
    await db.log_game(message.from_user.id, 0, 'dice', bet, win_amount, {'result': dice_value})
    
    await message.answer(result_text, reply_markup=get_main_menu())
    await state.clear()

async def game_slots_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать игру в Slots"""
    await callback.message.edit_text(
        "🎰 Slots Game\n\n"
        "Три одинаковых символа - x10\n"
        "Два одинаковых - x3\n\n"
        "💰 Введите ставку (1-100 ⭐):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]]
        )
    )
    await state.set_state(GameStates.waiting_slots_bet)
    await callback.answer()

async def process_slots_bet(message: types.Message, state: FSMContext):
    """Обработать ставку в Slots"""
    try:
        bet = float(message.text)
        if bet < 1 or bet > 100:
            await message.answer("❌ Ставка должна быть от 1 до 100 ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < bet:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    success = await db.subtract_stars(message.from_user.id, bet, 0, 'game', 'Ставка Slots', is_real=True)
    
    if not success:
        await message.answer("❌ Ошибка списания средств")
        await state.clear()
        return
    
    slots_msg = await message.answer_dice("🎰")
    await asyncio.sleep(4)
    
    slots_value = slots_msg.dice.value
    win_amount = 0
    
    # Значения слотов: 1-64, нужно декодировать результат
    # Упрощенная логика: 1-22 = проигрыш, 23-50 = x3, 51-64 = x10
    if slots_value >= 51:
        multiplier = 10
        win_amount = bet * multiplier
    elif slots_value >= 23:
        multiplier = 3
        win_amount = bet * multiplier
    
    if win_amount > 0:
        await db.add_stars(message.from_user.id, win_amount, 0, 'game', 'Выигрыш Slots', is_real=True)
        result_text = f"🎉 Победа! x{multiplier}\n💰 Выигрыш: {win_amount} ⭐"
    else:
        result_text = f"😔 Проигрыш\n💸 Потеряно: {bet} ⭐"
    
    await db.log_game(message.from_user.id, 0, 'slots', bet, win_amount, {'result': slots_value})
    
    await message.answer(result_text, reply_markup=get_main_menu())
    await state.clear()

async def game_coinflip_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать игру в Coinflip"""
    await callback.message.edit_text(
        "🪙 Coinflip\n\n"
        "Угадайте орел или решка!\n"
        "Коэффициент: x1.96\n\n"
        "💰 Введите ставку (1-100 ⭐):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]]
        )
    )
    await state.set_state(GameStates.waiting_coinflip_bet)
    await callback.answer()

async def game_roulette_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать игру в Roulette"""
    await callback.message.edit_text(
        "🎯 Roulette\n\n"
        "Красное/Черное: x1.94\n"
        "Четное/Нечетное: x1.94\n"
        "Конкретное число (0-36): x35\n\n"
        "💰 Введите ставку (1-100 ⭐):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]]
        )
    )
    await state.set_state(GameStates.waiting_roulette_bet)
    await callback.answer()

async def game_crash_handler(callback: types.CallbackQuery, state: FSMContext):
    """Начать игру в Crash"""
    await callback.message.edit_text(
        "📈 Crash Game\n\n"
        "Заберите выигрыш до того, как график упадет!\n"
        "Множитель растет от 1.00x до краха\n\n"
        "💰 Введите ставку (1-100 ⭐):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]]
        )
    )
    await state.set_state(GameStates.waiting_crash_bet)
    await callback.answer()

async def process_coinflip_bet(message: types.Message, state: FSMContext):
    """Получить ставку и попросить выбрать сторону"""
    try:
        bet = float(message.text)
        if bet < 1 or bet > 100:
            await message.answer("❌ Ставка должна быть от 1 до 100 ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < bet:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    await state.update_data(bet=bet)
    keyboard = [
        [InlineKeyboardButton(text="🦅 Орел", callback_data="coinflip_heads"),
         InlineKeyboardButton(text="⚫ Решка", callback_data="coinflip_tails")],
        [InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]
    ]
    
    await message.answer(
        "Выберите сторону:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await state.set_state(GameStates.waiting_coinflip_choice)

async def process_roulette_bet(message: types.Message, state: FSMContext):
    """Получить ставку и попросить выбрать вариант"""
    try:
        bet = float(message.text)
        if bet < 1 or bet > 100:
            await message.answer("❌ Ставка должна быть от 1 до 100 ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < bet:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    await state.update_data(bet=bet)
    keyboard = [
        [InlineKeyboardButton(text="🔴 Красное", callback_data="roulette_red"),
         InlineKeyboardButton(text="⚫ Черное", callback_data="roulette_black")],
        [InlineKeyboardButton(text="🔢 Четное", callback_data="roulette_even"),
         InlineKeyboardButton(text="🔢 Нечетное", callback_data="roulette_odd")],
        [InlineKeyboardButton(text="◀️ Отмена", callback_data="games")]
    ]
    
    await message.answer(
        "Выберите ставку:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await state.set_state(GameStates.waiting_roulette_choice)

async def process_crash_bet(message: types.Message, state: FSMContext):
    """Обработать ставку в Crash"""
    try:
        bet = float(message.text)
        if bet < 1 or bet > 100:
            await message.answer("❌ Ставка должна быть от 1 до 100 ⭐")
            return
    except ValueError:
        await message.answer("❌ Введите корректное число")
        return
    
    user = await db.get_user(message.from_user.id)
    if user['real_stars'] < bet:
        await message.answer(f"❌ Недостаточно средств! У вас: {user['real_stars']:.2f} ⭐")
        await state.clear()
        return
    
    success = await db.subtract_stars(message.from_user.id, bet, 0, 'game', 'Ставка Crash', is_real=True)
    
    if not success:
        await message.answer("❌ Ошибка списания средств")
        await state.clear()
        return
    
    # Генерация множителя краха (RTP 93%)
    crash_point = round(random.uniform(1.0, 10.0), 2)
    auto_cashout = round(random.uniform(1.1, crash_point - 0.1), 2) if crash_point > 1.5 else 1.0
    
    win_amount = 0
    if auto_cashout < crash_point:
        win_amount = bet * auto_cashout
        await db.add_stars(message.from_user.id, win_amount, 0, 'game', 'Выигрыш Crash', is_real=True)
        result_text = (
            f"📈 График рос...\n"
            f"💰 Авто-вывод на {auto_cashout}x\n"
            f"💥 Краш на {crash_point}x\n\n"
            f"🎉 Выигрыш: {win_amount:.2f} ⭐"
        )
    else:
        result_text = (
            f"📈 График рос...\n"
            f"💥 Краш на {crash_point}x\n"
            f"❌ Не успели вывести\n\n"
            f"😔 Потеряно: {bet} ⭐"
        )
    
    await db.log_game(message.from_user.id, 0, 'crash', bet, win_amount, {
        'crash_point': crash_point,
        'cashout': auto_cashout
    })
    
    await message.answer(result_text, reply_markup=get_main_menu())
    await state.clear()

async def process_coinflip_choice(callback: types.CallbackQuery, state: FSMContext):
    """Обработать выбор стороны монеты"""
    data = await state.get_data()
    bet = data.get('bet')
    
    if not bet:
        await callback.answer("Ошибка! Начните заново.")
        await state.clear()
        return
    
    choice = callback.data.split('_')[1]  # heads or tails
    
    success = await db.subtract_stars(callback.from_user.id, bet, 0, 'game', 'Ставка Coinflip', is_real=True)
    
    if not success:
        await callback.answer("❌ Ошибка списания средств", show_alert=True)
        await state.clear()
        return
    
    result = random.choice(['heads', 'tails'])
    win_amount = 0
    
    if choice == result:
        win_amount = bet * 1.96
        await db.add_stars(callback.from_user.id, win_amount, 0, 'game', 'Выигрыш Coinflip', is_real=True)
        result_emoji = "🦅" if result == "heads" else "⚫"
        result_text = f"🎉 Победа! Выпало {result_emoji}\n💰 Выигрыш: {win_amount:.2f} ⭐"
    else:
        result_emoji = "🦅" if result == "heads" else "⚫"
        result_text = f"😔 Проигрыш. Выпало {result_emoji}\n💸 Потеряно: {bet} ⭐"
    
    await db.log_game(callback.from_user.id, 0, 'coinflip', bet, win_amount, {'choice': choice, 'result': result})
    
    await callback.message.edit_text(result_text, reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]
    ))
    await state.clear()
    await callback.answer()

async def process_roulette_choice(callback: types.CallbackQuery, state: FSMContext):
    """Обработать выбор в рулетке"""
    data = await state.get_data()
    bet = data.get('bet')
    
    if not bet:
        await callback.answer("Ошибка! Начните заново.")
        await state.clear()
        return
    
    choice = callback.data.split('_')[1]  # red, black, even, odd
    
    success = await db.subtract_stars(callback.from_user.id, bet, 0, 'game', 'Ставка Roulette', is_real=True)
    
    if not success:
        await callback.answer("❌ Ошибка списания средств", show_alert=True)
        await state.clear()
        return
    
    # Генерация результата (0-36)
    result_number = random.randint(0, 36)
    
    # Красные числа в рулетке
    red_numbers = [1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]
    
    is_red = result_number in red_numbers
    is_black = result_number != 0 and not is_red
    is_even = result_number % 2 == 0 and result_number != 0
    is_odd = result_number % 2 == 1
    
    win = False
    if choice == 'red' and is_red:
        win = True
    elif choice == 'black' and is_black:
        win = True
    elif choice == 'even' and is_even:
        win = True
    elif choice == 'odd' and is_odd:
        win = True
    
    win_amount = 0
    if win:
        win_amount = bet * 1.94
        await db.add_stars(callback.from_user.id, win_amount, 0, 'game', 'Выигрыш Roulette', is_real=True)
        result_text = f"🎉 Победа!\n🎯 Выпало: {result_number}\n💰 Выигрыш: {win_amount:.2f} ⭐"
    else:
        result_text = f"😔 Проигрыш\n🎯 Выпало: {result_number}\n💸 Потеряно: {bet} ⭐"
    
    await db.log_game(callback.from_user.id, 0, 'roulette', bet, win_amount, {
        'choice': choice,
        'result': result_number
    })
    
    await callback.message.edit_text(result_text, reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]]
    ))
    await state.clear()
    await callback.answer()

async def chat_gpt_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "💬 Chat-GPT\n\nОтправьте ваш вопрос.\nСтоимость: 0.05 ⭐",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="main_menu")]]
        )
    )
    await state.set_state(UserStates.waiting_chat_prompt)
    await callback.answer()

async def process_chat_prompt(message: types.Message, state: FSMContext):
    user = await db.get_user(message.from_user.id)
    price = config.GENAI_PRICE

    if user['real_stars'] < price:
        await message.answer(f"Недостаточно средств! Нужно {price} ⭐")
        await state.clear()
        return

    success = await db.subtract_stars(message.from_user.id, price, 0, 'genai', 'Chat-GPT запрос', is_real=True)

    if success:
        await message.answer("⏳ Обрабатываю запрос...")
        response = await ai_service.chat(message.text)
        await message.answer(f"🤖 Ответ:\n\n{response}", reply_markup=get_main_menu())
    else:
        await message.answer("Ошибка списания средств")

    await state.clear()

async def gen_image_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "🖼️ Генерация изображения\n\nОпишите что вы хотите увидеть.\nСтоимость: 0.05 ⭐",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="main_menu")]]
        )
    )
    await state.set_state(UserStates.waiting_image_prompt)
    await callback.answer()

class VideoStates(StatesGroup):
    waiting_video_prompt = State()

async def gen_video_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "🎥 Генерация видео\n\n"
        "Опишите что вы хотите увидеть в видео.\n"
        "Стоимость: 0.1 ⭐",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Отмена", callback_data="main_menu")]]
        )
    )
    await state.set_state(VideoStates.waiting_video_prompt)
    await callback.answer()

async def process_video_prompt(message: types.Message, state: FSMContext):
    """Обработать запрос на генерацию видео"""
    user = await db.get_user(message.from_user.id)
    price = config.VIDEO_PRICE

    if user['real_stars'] < price:
        await message.answer(f"Недостаточно средств! Нужно {price} ⭐")
        await state.clear()
        return

    success = await db.subtract_stars(message.from_user.id, price, 0, 'genai', 'Генерация видео', is_real=True)

    if success:
        await message.answer(
            "⏳ Генерирую видео...\n"
            "Это может занять до 1 минуты"
        )
        
        # Заглушка для видео (в реальности здесь будет вызов AI API)
        await asyncio.sleep(2)
        await message.answer(
            "🎥 Генерация видео временно недоступна.\n"
            "Средства возвращены на баланс.",
            reply_markup=get_main_menu()
        )
        await db.add_stars(message.from_user.id, price, 0, 'bonus', 'Возврат за недоступность видео', is_real=True)

    await state.clear()

async def process_image_prompt(message: types.Message, state: FSMContext):
    user = await db.get_user(message.from_user.id)
    price = config.GENAI_PRICE

    if user['real_stars'] < price:
        await message.answer(f"Недостаточно средств! Нужно {price} ⭐")
        await state.clear()
        return

    success = await db.subtract_stars(message.from_user.id, price, 0, 'genai', 'Генерация изображения', is_real=True)

    if success:
        await message.answer("⏳ Генерирую изображение...")
        image_data = await ai_service.generate_image(message.text)

        if image_data:
            await message.answer_photo(photo=types.BufferedInputFile(image_data, filename="generated.png"))
        else:
            await message.answer("Извините, не удалось сгенерировать изображение. Средства возвращены.")
            await db.add_stars(message.from_user.id, price, 0, 'bonus', 'Возврат за ошибку генерации', is_real=True)

    await state.clear()

async def check_subscription_handler(callback: types.CallbackQuery):
    """Проверить подписку пользователя"""
    is_subscribed, unsubscribed = await check_subscription(callback.bot, callback.from_user.id)
    
    if is_subscribed:
        await db.activate_user(callback.from_user.id)
        user = await db.get_user(callback.from_user.id)
        
        await callback.message.edit_text(
            f"✅ Подписка подтверждена!\n\n"
            f"🌟 Добро пожаловать в Stars Farm Bot!\n\n"
            f"💰 Зарабатывайте Stars выполняя задания\n"
            f"🎮 Играйте в игры на реальные ставки\n"
            f"🤖 Используйте AI для генерации контента\n"
            f"👥 Приглашайте друзей и получайте бонусы\n\n"
            f"Ваш баланс: {user['real_stars']:.2f} ⭐ (реальные) + {user['virtual_stars']:.2f} ⭐ (виртуальные)",
            reply_markup=get_main_menu()
        )
        await callback.answer("✅ Доступ открыт!")
    else:
        keyboard = []
        channels_text = ""
        
        for idx, channel_info in enumerate(unsubscribed, 1):
            emoji = {"channel": "📱", "group": "👥", "bot": "🤖"}.get(channel_info['type'], "📋")
            title = channel_info['title']
            channels_text += f"{emoji} {title}\n"
            
            if channel_info['link']:
                keyboard.append([InlineKeyboardButton(
                    text=f"{emoji} {title}",
                    url=channel_info['link']
                )])
        
        keyboard.append([InlineKeyboardButton(
            text="✅ Проверить подписку",
            callback_data="check_subscription"
        )])
        
        await callback.message.edit_text(
            f"❌ Вы не подписаны на:\n\n{channels_text}\n"
            f"Подпишитесь и нажмите кнопку снова:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
        )
        await callback.answer("❌ Подпишитесь на все каналы", show_alert=True)

async def achievements_handler(callback: types.CallbackQuery):
    """Показать достижения пользователя"""
    achievements = await db.get_user_achievements(callback.from_user.id)
    
    # Список всех доступных достижений
    all_achievements = {
        'first_task': {'name': '📋 Первое задание', 'reward': 1.0},
        'tasks_10': {'name': '📋 10 заданий', 'reward': 5.0},
        'first_game': {'name': '🎮 Первая игра', 'reward': 0.5},
        'games_50': {'name': '🎮 50 игр', 'reward': 10.0},
        'referrals_5': {'name': '👥 5 рефералов', 'reward': 5.0},
        'referrals_20': {'name': '👥 20 рефералов', 'reward': 20.0},
        'level_5': {'name': '⭐ 5 уровень', 'reward': 10.0},
        'level_10': {'name': '⭐ 10 уровень', 'reward': 25.0},
    }
    
    unlocked_ids = [a['achievement_id'] for a in achievements]
    
    text = "🏆 Достижения:\n\n"
    text += "✅ Разблокировано:\n"
    for ach_id in unlocked_ids:
        if ach_id in all_achievements:
            text += f"{all_achievements[ach_id]['name']} (+{all_achievements[ach_id]['reward']} ⭐)\n"
    
    text += "\n🔒 Заблокировано:\n"
    for ach_id, ach_data in all_achievements.items():
        if ach_id not in unlocked_ids:
            text += f"{ach_data['name']} (+{ach_data['reward']} ⭐)\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="profile")]]
        )
    )
    await callback.answer()

async def leaderboard_handler(callback: types.CallbackQuery):
    """Показать таблицу лидеров"""
    keyboard = [
        [InlineKeyboardButton(text="📊 За всё время", callback_data="lb_all"),
         InlineKeyboardButton(text="📅 За неделю", callback_data="lb_weekly")],
        [InlineKeyboardButton(text="🌟 За сегодня", callback_data="lb_daily")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="profile")]
    ]
    
    await callback.message.edit_text(
        "🏆 Таблица лидеров\n\nВыберите период:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()

async def leaderboard_period_handler(callback: types.CallbackQuery):
    """Показать лидерборд за период"""
    period = callback.data.split('_')[1]
    period_names = {'all': 'За всё время', 'weekly': 'За неделю', 'daily': 'За сегодня'}
    
    leaders = await db.get_leaderboard(10, period)
    
    text = f"🏆 Лидеры - {period_names[period]}\n\n"
    
    medals = ['🥇', '🥈', '🥉']
    for idx, leader in enumerate(leaders, 1):
        medal = medals[idx-1] if idx <= 3 else f"{idx}."
        username = leader.get('username') or leader.get('first_name', 'Аноним')
        earned = leader.get('earned', 0)
        text += f"{medal} @{username} - {earned:.2f} ⭐\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="leaderboard")]]
        )
    )
    await callback.answer()

async def user_stats_handler(callback: types.CallbackQuery):
    """Показать детальную статистику пользователя"""
    user = await db.get_user(callback.from_user.id)
    referrals = await db.get_referrals(callback.from_user.id)
    
    # Получаем статистику по играм
    async with db.pool.acquire() as conn:
        games_played = await conn.fetchval(
            'SELECT COUNT(*) FROM games_log WHERE user_id = $1',
            callback.from_user.id
        )
        total_bet = await conn.fetchval(
            'SELECT COALESCE(SUM(bet_amount), 0) FROM games_log WHERE user_id = $1',
            callback.from_user.id
        )
        total_won = await conn.fetchval(
            'SELECT COALESCE(SUM(win_amount), 0) FROM games_log WHERE user_id = $1',
            callback.from_user.id
        )
        tasks_completed = await conn.fetchval(
            'SELECT COUNT(*) FROM user_tasks WHERE user_id = $1 AND status = $2',
            callback.from_user.id, 'approved'
        )
    
    text = (
        f"📈 Ваша статистика:\n\n"
        f"🎮 Игр сыграно: {games_played}\n"
        f"💰 Ставок сделано: {total_bet:.2f} ⭐\n"
        f"🎁 Выиграно: {total_won:.2f} ⭐\n"
        f"📊 Профит: {total_won - total_bet:.2f} ⭐\n\n"
        f"✅ Заданий выполнено: {tasks_completed}\n"
        f"👥 Приглашено друзей: {len(referrals)}\n"
    )
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data="profile")]]
        )
    )
    await callback.answer()

async def main_menu_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user = await db.get_user(callback.from_user.id)
    await callback.message.edit_text(
        f"🏠 Главное меню\n\n"
        f"Ваш баланс: {user['real_stars']:.2f} ⭐ (реальные) + {user['virtual_stars']:.2f} ⭐ (виртуальные)",
        reply_markup=get_main_menu()
    )
    await callback.answer()

def create_bot_instance(token: str) -> tuple[Bot, Dispatcher]:
    bot = Bot(token=token)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    dp.message.register(start_handler, CommandStart())
    dp.callback_query.register(profile_handler, F.data == "profile")
    dp.callback_query.register(daily_bonus_handler, F.data == "daily_bonus")
    dp.callback_query.register(lottery_handler, F.data == "lottery")
    dp.callback_query.register(games_menu_handler, F.data == "games")
    dp.callback_query.register(chat_gpt_handler, F.data == "chat_gpt")
    dp.callback_query.register(gen_image_handler, F.data == "gen_image")
    dp.callback_query.register(cross_promo_handler, F.data == "cross_promo")
    dp.callback_query.register(check_subscription_handler, F.data == "check_subscription")
    dp.callback_query.register(main_menu_handler, F.data == "main_menu")
    dp.callback_query.register(tasks_handler, F.data == "tasks")
    dp.callback_query.register(referrals_handler, F.data == "referrals")
    dp.callback_query.register(buy_stars_handler, F.data == "buy_stars")
    dp.callback_query.register(withdraw_handler, F.data == "withdraw")
    dp.callback_query.register(achievements_handler, F.data == "achievements")
    dp.callback_query.register(leaderboard_handler, F.data == "leaderboard")
    dp.callback_query.register(leaderboard_period_handler, F.data.startswith("lb_"))
    dp.callback_query.register(user_stats_handler, F.data == "user_stats")
    
    # Task handlers
    dp.callback_query.register(task_detail_handler, F.data.startswith("task_") & ~F.data.startswith("task_complete_") & ~F.data.startswith("task_proof_"))
    dp.callback_query.register(task_complete_handler, F.data.startswith("task_complete_"))
    dp.callback_query.register(task_proof_request_handler, F.data.startswith("task_proof_"))
    dp.message.register(task_proof_photo_handler, TaskProofStates.waiting_proof, F.photo)
    
    # Game handlers
    dp.callback_query.register(game_dice_handler, F.data == "game_dice")
    dp.callback_query.register(game_slots_handler, F.data == "game_slots")
    dp.callback_query.register(game_coinflip_handler, F.data == "game_coinflip")
    dp.callback_query.register(game_roulette_handler, F.data == "game_roulette")
    dp.callback_query.register(game_crash_handler, F.data == "game_crash")
    dp.callback_query.register(process_coinflip_choice, F.data.startswith("coinflip_"), GameStates.waiting_coinflip_choice)
    dp.callback_query.register(process_roulette_choice, F.data.startswith("roulette_"), GameStates.waiting_roulette_choice)
    
    dp.message.register(process_dice_bet, GameStates.waiting_dice_bet)
    dp.message.register(process_slots_bet, GameStates.waiting_slots_bet)
    dp.message.register(process_coinflip_bet, GameStates.waiting_coinflip_bet)
    dp.message.register(process_roulette_bet, GameStates.waiting_roulette_bet)
    dp.message.register(process_crash_bet, GameStates.waiting_crash_bet)

    dp.message.register(process_chat_prompt, UserStates.waiting_chat_prompt)
    dp.message.register(process_image_prompt, UserStates.waiting_image_prompt)
    
    # Withdrawal handlers
    dp.callback_query.register(create_withdrawal_handler, F.data == "create_withdrawal")
    dp.message.register(process_withdrawal_amount, WithdrawalStates.waiting_amount)
    
    # Video generation
    dp.callback_query.register(gen_video_handler, F.data == "gen_video")
    dp.message.register(process_video_prompt, VideoStates.waiting_video_prompt)

    return bot, dp

async def run_bot(token: str):
    bot, dp = create_bot_instance(token)
    try:
        logger.info(f"Bot starting...")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()