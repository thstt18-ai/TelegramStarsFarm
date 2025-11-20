import os
from dotenv import load_dotenv
from typing import List

load_dotenv()

class Config:
    DATABASE_URL = os.getenv('DATABASE_URL', '')
    
    BOT_TOKENS = []
    for i in range(1, 11):
        token = os.getenv(f'BOT_TOKEN_{i}')
        if token:
            BOT_TOKENS.append(token)
    
    ADMIN_BOT_TOKEN = os.getenv('ADMIN_BOT_TOKEN', '')
    
    ADMIN_IDS = [int(id.strip()) for id in os.getenv('ADMIN_IDS', '').split(',') if id.strip().isdigit()]
    
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY', '')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
    HUGGINGFACE_API_KEY = os.getenv('HUGGINGFACE_API_KEY', '')
    FRAGMENT_API_KEY = os.getenv('FRAGMENT_API_KEY', '')
    
    MIN_WITHDRAWAL = float(os.getenv('MIN_WITHDRAWAL', '100'))
    DAILY_BONUS = float(os.getenv('DAILY_BONUS', '1.0'))
    LOTTERY_TICKET_PRICE = float(os.getenv('LOTTERY_TICKET_PRICE', '0.1'))
    GENAI_PRICE = float(os.getenv('GENAI_PRICE', '0.05'))
    VIDEO_PRICE = float(os.getenv('VIDEO_PRICE', '0.1'))
    
    DICE_RTP = int(os.getenv('DICE_RTP', '95'))
    SLOTS_RTP = int(os.getenv('SLOTS_RTP', '92'))
    COINFLIP_RTP = int(os.getenv('COINFLIP_RTP', '96'))
    ROULETTE_RTP = int(os.getenv('ROULETTE_RTP', '94'))
    CRASH_RTP = int(os.getenv('CRASH_RTP', '93'))
    
    REQUIRED_CHANNELS = [ch.strip() for ch in os.getenv('REQUIRED_CHANNELS', '').split(',') if ch.strip()]
    
    @classmethod
    def validate(cls):
        errors = []
        
        if not cls.DATABASE_URL:
            errors.append('DATABASE_URL не установлен')
        
        if not cls.BOT_TOKENS and not cls.ADMIN_BOT_TOKEN:
            errors.append('Необходимо установить хотя бы один токен бота')
        
        if not cls.ADMIN_IDS:
            errors.append('ADMIN_IDS не установлен')
        
        return errors

config = Config()
