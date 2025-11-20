
import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database import db
from config import config

logger = logging.getLogger(__name__)

class ReminderService:
    def __init__(self):
        self.running = False
    
    async def send_cross_promo_reminders(self):
        """Отправить напоминания о неактивированных ботах"""
        try:
            users = await db.get_users_for_reminder(24)
            
            for user in users:
                try:
                    # Получаем активированные боты пользователя
                    activated_bots = await db.get_user_activated_bots(user['id'])
                    activated_usernames = [ab['bot_username'] for ab in activated_bots]
                    
                    # Получаем все боты
                    all_bots = await db.get_all_bots_info()
                    
                    # Находим неактивированные
                    unactivated_bots = [
                        b for b in all_bots 
                        if b['bot_username'] not in activated_usernames
                    ]
                    
                    if not unactivated_bots:
                        continue
                    
                    # Определяем, из какого бота отправить напоминание
                    if activated_bots:
                        sender_bot_username = activated_bots[0]['bot_username']
                        sender_bot_info = next((b for b in all_bots if b['bot_username'] == sender_bot_username), None)
                        
                        if sender_bot_info and sender_bot_info['bot_token']:
                            bot = Bot(token=sender_bot_info['bot_token'])
                            
                            text = (
                                f"🤖 Активируйте остальные боты и получите бонусы!\n\n"
                                f"✅ Активировано: {len(activated_bots)}/{len(all_bots)} ботов\n"
                                f"🎁 За каждый новый бот: +5 ⭐\n\n"
                                f"Осталось активировать:"
                            )
                            
                            keyboard = []
                            for bot_info in unactivated_bots[:3]:  # Максимум 3 бота
                                bot_emoji = "💰" if "earn" in bot_info['bot_type'] else "🎮"
                                promo_link = f"https://t.me/{bot_info['bot_username']}?start=promo_{sender_bot_username}"
                                keyboard.append([InlineKeyboardButton(
                                    text=f"{bot_emoji} {bot_info['bot_name'][:25]}...",
                                    url=promo_link
                                )])
                            
                            try:
                                await bot.send_message(
                                    user['id'],
                                    text,
                                    reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
                                )
                                await db.update_reminder_time(user['id'])
                                logger.info(f"Sent reminder to user {user['id']}")
                            except Exception as e:
                                logger.warning(f"Failed to send reminder to {user['id']}: {e}")
                            finally:
                                await bot.session.close()
                    
                    await asyncio.sleep(0.1)  # Задержка между отправками
                    
                except Exception as e:
                    logger.error(f"Error processing user {user['id']}: {e}")
                    continue
        
        except Exception as e:
            logger.error(f"Error in send_cross_promo_reminders: {e}")
    
    async def run(self):
        """Запустить периодическую отправку напоминаний"""
        self.running = True
        logger.info("Reminder service started")
        
        while self.running:
            try:
                await self.send_cross_promo_reminders()
                # Ждем 6 часов до следующей проверки
                await asyncio.sleep(6 * 3600)
            except Exception as e:
                logger.error(f"Error in reminder service: {e}")
                await asyncio.sleep(60)
    
    def stop(self):
        """Остановить сервис"""
        self.running = False
        logger.info("Reminder service stopped")

reminder_service = ReminderService()
