import asyncio
import logging
from database import db
from ai_service import ai_service
from config import config
from bot import run_bot

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def main():
    errors = config.validate()
    if errors:
        logger.error("Configuration errors:")
        for error in errors:
            logger.error(f"  - {error}")
        logger.info("Please set up bot tokens in Replit Secrets")
        return
    
    await db.connect()
    logger.info("Database connected")
    
    logger.info(f"Starting {len(config.BOT_TOKENS)} bots...")
    
    # Регистрируем все боты в базе данных
    from aiogram import Bot
    for i, token in enumerate(config.BOT_TOKENS, 1):
        if token:
            try:
                temp_bot = Bot(token=token)
                bot_info = await temp_bot.get_me()
                
                # Определяем тип бота (earn или game)
                bot_type = "earn" if i <= 5 else "game"
                
                await db.add_bot_info(
                    token=token,
                    username=bot_info.username,
                    name=bot_info.first_name,
                    bot_type=bot_type
                )
                logger.info(f"Registered bot {i}: @{bot_info.username} ({bot_type})")
                await temp_bot.session.close()
            except Exception as e:
                logger.error(f"Failed to register bot {i}: {e}")
    
    tasks = []
    for i, token in enumerate(config.BOT_TOKENS, 1):
        if token:
            logger.info(f"Starting bot {i}...")
            tasks.append(asyncio.create_task(run_bot(token)))
    
    # Запускаем админ-бота если токен установлен
    if config.ADMIN_BOT_TOKEN:
        logger.info("Starting admin bot...")
        from admin_bot import run_admin_bot
        tasks.append(asyncio.create_task(run_admin_bot(config.ADMIN_BOT_TOKEN)))
    
    if not tasks:
        logger.error("No bot tokens configured! Add tokens to start bots.")
        return
    
    # Запускаем сервис напоминаний
    from reminder_service import reminder_service
    tasks.append(asyncio.create_task(reminder_service.run()))
    logger.info("Reminder service started")
    
    try:
        await asyncio.gather(*tasks)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        reminder_service.stop()
    finally:
        await ai_service.close()
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
