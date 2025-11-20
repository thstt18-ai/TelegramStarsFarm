import aiohttp
import asyncio
from typing import Optional, List, Dict, Any
from config import config
import openai
import anthropic
import google.generativeai as genai
import random
import logging

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self):
        self.openai_client = None
        self.anthropic_client = None
        self.gemini_model = None
        self.huggingface_session = None
        
        if config.OPENAI_API_KEY:
            self.openai_client = openai.AsyncOpenAI(api_key=config.OPENAI_API_KEY)
        
        if config.ANTHROPIC_API_KEY:
            self.anthropic_client = anthropic.AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY)
        
        if config.GEMINI_API_KEY:
            genai.configure(api_key=config.GEMINI_API_KEY)
            self.gemini_model = genai.GenerativeModel('gemini-pro')
        
        if config.HUGGINGFACE_API_KEY:
            self.huggingface_session = aiohttp.ClientSession(
                headers={'Authorization': f'Bearer {config.HUGGINGFACE_API_KEY}'}
            )
    
    async def close(self):
        if self.huggingface_session:
            await self.huggingface_session.close()
    
    async def chat(self, prompt: str, max_tokens: int = 500) -> Optional[str]:
        providers = []
        
        if self.openai_client:
            providers.append(('openai', self._chat_openai))
        if self.anthropic_client:
            providers.append(('anthropic', self._chat_anthropic))
        if self.gemini_model:
            providers.append(('gemini', self._chat_gemini))
        if self.huggingface_session:
            providers.append(('huggingface', self._chat_huggingface))
        
        random.shuffle(providers)
        
        for provider_name, provider_func in providers:
            try:
                logger.info(f"Attempting chat with {provider_name}")
                result = await provider_func(prompt, max_tokens)
                if result:
                    logger.info(f"Chat successful with {provider_name}")
                    return result
            except Exception as e:
                logger.warning(f"Chat failed with {provider_name}: {e}")
                continue
        
        return "Извините, сервис временно недоступен. Попробуйте позже."
    
    async def _chat_openai(self, prompt: str, max_tokens: int) -> Optional[str]:
        response = await self.openai_client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens
        )
        return response.choices[0].message.content
    
    async def _chat_anthropic(self, prompt: str, max_tokens: int) -> Optional[str]:
        response = await self.anthropic_client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.content[0].text
    
    async def _chat_gemini(self, prompt: str, max_tokens: int) -> Optional[str]:
        response = await asyncio.to_thread(
            self.gemini_model.generate_content,
            prompt
        )
        return response.text
    
    async def _chat_huggingface(self, prompt: str, max_tokens: int) -> Optional[str]:
        api_url = "https://api-inference.huggingface.co/models/microsoft/DialoGPT-medium"
        async with self.huggingface_session.post(api_url, json={"inputs": prompt}) as response:
            if response.status == 200:
                data = await response.json()
                if isinstance(data, list) and len(data) > 0:
                    return data[0].get('generated_text', '')
        return None
    
    async def generate_image(self, prompt: str) -> Optional[bytes]:
        providers = []
        
        if self.openai_client:
            providers.append(('openai_dalle', self._generate_image_dalle))
        if self.huggingface_session:
            providers.append(('huggingface_sd', self._generate_image_huggingface))
        
        random.shuffle(providers)
        
        for provider_name, provider_func in providers:
            try:
                logger.info(f"Attempting image generation with {provider_name}")
                result = await provider_func(prompt)
                if result:
                    logger.info(f"Image generation successful with {provider_name}")
                    return result
            except Exception as e:
                logger.warning(f"Image generation failed with {provider_name}: {e}")
                continue
        
        return None
    
    async def _generate_image_dalle(self, prompt: str) -> Optional[bytes]:
        response = await self.openai_client.images.generate(
            model="dall-e-2",
            prompt=prompt,
            n=1,
            size="512x512"
        )
        
        image_url = response.data[0].url
        
        async with aiohttp.ClientSession() as session:
            async with session.get(image_url) as resp:
                if resp.status == 200:
                    return await resp.read()
        
        return None
    
    async def _generate_image_huggingface(self, prompt: str) -> Optional[bytes]:
        api_url = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-2-1"
        
        async with self.huggingface_session.post(
            api_url,
            json={"inputs": prompt}
        ) as response:
            if response.status == 200:
                return await response.read()
        
        return None
    
    async def generate_video(self, prompt: str) -> Optional[str]:
        return "Генерация видео временно недоступна. Эта функция требует специализированных API."

ai_service = AIService()
