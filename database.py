import asyncpg
from typing import Optional, List, Dict, Any
from datetime import datetime
from config import config
import hashlib
import random
import string

class Database:
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
    
    async def connect(self):
        self.pool = await asyncpg.create_pool(config.DATABASE_URL, min_size=5, max_size=20)
        print("Database connected successfully")
    
    async def disconnect(self):
        if self.pool:
            await self.pool.close()
            print("Database disconnected")
    
    def generate_ref_code(self, user_id: int) -> str:
        random_part = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
        return f"{user_id}_{random_part}"
    
    async def get_or_create_user(self, user_id: int, username: Optional[str], first_name: Optional[str], bot_id: int, invited_by: Optional[int] = None) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow(
                'SELECT * FROM users WHERE id = $1', user_id
            )
            
            if not user:
                ref_code = self.generate_ref_code(user_id)
                user = await conn.fetchrow('''
                    INSERT INTO users (id, username, first_name, bot_id, ref_code, invited_by, is_active)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING *
                ''', user_id, username, first_name, bot_id, ref_code, invited_by, False)
                
                if invited_by:
                    await self.add_stars(invited_by, 0.5, bot_id, 'ref', f'Реферал от {user_id}')
            
            return dict(user)
    
    async def activate_user(self, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                'UPDATE users SET is_active = TRUE WHERE id = $1', user_id
            )
    
    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow('SELECT * FROM users WHERE id = $1', user_id)
            return dict(user) if user else None
    
    async def get_user_by_ref_code(self, ref_code: str) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow('SELECT * FROM users WHERE ref_code = $1', ref_code)
            return dict(user) if user else None
    
    async def add_stars(self, user_id: int, amount: float, bot_id: int, trans_type: str, description: str = '', is_real: bool = False):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                if is_real:
                    await conn.execute(
                        'UPDATE users SET real_stars = real_stars + $1 WHERE id = $2',
                        amount, user_id
                    )
                else:
                    await conn.execute(
                        'UPDATE users SET virtual_stars = virtual_stars + $1 WHERE id = $2',
                        amount, user_id
                    )
                
                await conn.execute('''
                    INSERT INTO stars_log (user_id, bot_id, amount, transaction_type, description)
                    VALUES ($1, $2, $3, $4, $5)
                ''', user_id, bot_id, amount, trans_type, description)
    
    async def subtract_stars(self, user_id: int, amount: float, bot_id: int, trans_type: str, description: str = '', is_real: bool = False) -> bool:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user = await conn.fetchrow('SELECT real_stars, virtual_stars FROM users WHERE id = $1', user_id)
                
                if is_real:
                    if user['real_stars'] < amount:
                        return False
                    await conn.execute(
                        'UPDATE users SET real_stars = real_stars - $1 WHERE id = $2',
                        amount, user_id
                    )
                else:
                    if user['virtual_stars'] < amount:
                        return False
                    await conn.execute(
                        'UPDATE users SET virtual_stars = virtual_stars - $1 WHERE id = $2',
                        amount, user_id
                    )
                
                await conn.execute('''
                    INSERT INTO stars_log (user_id, bot_id, amount, transaction_type, description)
                    VALUES ($1, $2, $3, $4, $5)
                ''', user_id, bot_id, -amount, trans_type, description)
                
                return True
    
    async def update_daily_bonus(self, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                'UPDATE users SET last_daily = $1 WHERE id = $2',
                datetime.utcnow(), user_id
            )
    
    async def update_lottery_time(self, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                'UPDATE users SET last_lottery = $1 WHERE id = $2',
                datetime.utcnow(), user_id
            )
    
    async def get_referrals(self, user_id: int) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            referrals = await conn.fetch(
                'SELECT * FROM users WHERE invited_by = $1',
                user_id
            )
            return [dict(r) for r in referrals]
    
    async def add_task(self, bot_id: int, task_type: str, title: str, description: str, url: str, reward: float, max_per_day: int = 1, requires_moderation: bool = False) -> int:
        async with self.pool.acquire() as conn:
            task_id = await conn.fetchval('''
                INSERT INTO tasks (bot_id, task_type, title, description, url, reward, max_per_day, requires_moderation)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING id
            ''', bot_id, task_type, title, description, url, reward, max_per_day, requires_moderation)
            return task_id
    
    async def get_tasks(self, bot_id: Optional[int] = None) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            if bot_id:
                tasks = await conn.fetch(
                    'SELECT * FROM tasks WHERE bot_id = $1 AND enabled = TRUE ORDER BY id',
                    bot_id
                )
            else:
                tasks = await conn.fetch(
                    'SELECT * FROM tasks WHERE enabled = TRUE ORDER BY id'
                )
            return [dict(t) for t in tasks]
    
    async def get_task_by_id(self, task_id: int) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            task = await conn.fetchrow('SELECT * FROM tasks WHERE id = $1', task_id)
            return dict(task) if task else None
    
    async def toggle_task(self, task_id: int) -> bool:
        """Включить/выключить задание"""
        async with self.pool.acquire() as conn:
            await conn.execute(
                'UPDATE tasks SET enabled = NOT enabled WHERE id = $1',
                task_id
            )
            return True
    
    async def delete_task(self, task_id: int) -> bool:
        """Удалить задание"""
        async with self.pool.acquire() as conn:
            await conn.execute('DELETE FROM tasks WHERE id = $1', task_id)
            return True
    
    async def complete_task(self, user_id: int, task_id: int, proof_url: Optional[str] = None) -> bool:
        async with self.pool.acquire() as conn:
            task = await conn.fetchrow('SELECT * FROM tasks WHERE id = $1', task_id)
            if not task:
                return False
            
            today_completions = await conn.fetchval('''
                SELECT COUNT(*) FROM user_tasks 
                WHERE user_id = $1 AND task_id = $2 AND DATE(completed_at) = CURRENT_DATE
            ''', user_id, task_id)
            
            if today_completions >= task['max_per_day']:
                return False
            
            status = 'pending' if task['requires_moderation'] else 'approved'
            
            await conn.execute('''
                INSERT INTO user_tasks (user_id, task_id, status, proof_url)
                VALUES ($1, $2, $3, $4)
            ''', user_id, task_id, status, proof_url)
            
            if status == 'approved':
                await self.add_stars(user_id, task['reward'], task['bot_id'], 'task', f'Задание: {task["title"]}')
            
            return True
    
    async def get_pending_task_moderations(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            tasks = await conn.fetch('''
                SELECT ut.*, u.username, u.first_name, t.title 
                FROM user_tasks ut
                JOIN users u ON ut.user_id = u.id
                JOIN tasks t ON ut.task_id = t.id
                WHERE ut.status = 'pending'
                ORDER BY ut.completed_at DESC
            ''')
            return [dict(t) for t in tasks]
    
    async def moderate_task(self, user_task_id: int, approved: bool, admin_note: str = ''):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user_task = await conn.fetchrow(
                    'SELECT * FROM user_tasks WHERE id = $1', user_task_id
                )
                
                if not user_task:
                    return False
                
                status = 'approved' if approved else 'rejected'
                await conn.execute('''
                    UPDATE user_tasks 
                    SET status = $1, moderated_at = $2 
                    WHERE id = $3
                ''', status, datetime.utcnow(), user_task_id)
                
                if approved:
                    task = await conn.fetchrow('SELECT * FROM tasks WHERE id = $1', user_task['task_id'])
                    await self.add_stars(
                        user_task['user_id'],
                        task['reward'],
                        task['bot_id'],
                        'task',
                        f'Задание одобрено: {task["title"]}'
                    )
                
                return True
    
    async def create_withdrawal(self, user_id: int, amount: float, wallet_data: str = '') -> Optional[int]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                user = await conn.fetchrow('SELECT real_stars FROM users WHERE id = $1', user_id)
                
                if user['real_stars'] < amount:
                    return None
                
                success = await self.subtract_stars(user_id, amount, 0, 'withdraw', f'Заявка на вывод {amount} Stars', is_real=True)
                
                if not success:
                    return None
                
                withdrawal_id = await conn.fetchval('''
                    INSERT INTO withdrawals (user_id, stars, wallet_data)
                    VALUES ($1, $2, $3)
                    RETURNING id
                ''', user_id, amount, wallet_data)
                
                return withdrawal_id
    
    async def get_pending_withdrawals(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            withdrawals = await conn.fetch('''
                SELECT w.*, u.username, u.first_name 
                FROM withdrawals w
                JOIN users u ON w.user_id = u.id
                WHERE w.status = 'pending'
                ORDER BY w.created_at DESC
            ''')
            return [dict(w) for w in withdrawals]
    
    async def process_withdrawal(self, withdrawal_id: int, approved: bool, admin_note: str = ''):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                withdrawal = await conn.fetchrow(
                    'SELECT * FROM withdrawals WHERE id = $1', withdrawal_id
                )
                
                if not withdrawal:
                    return False
                
                status = 'paid' if approved else 'rejected'
                await conn.execute('''
                    UPDATE withdrawals 
                    SET status = $1, admin_note = $2, processed_at = $3
                    WHERE id = $4
                ''', status, admin_note, datetime.utcnow(), withdrawal_id)
                
                if not approved:
                    await self.add_stars(
                        withdrawal['user_id'],
                        withdrawal['stars'],
                        0,
                        'bonus',
                        f'Возврат отклоненной заявки на вывод',
                        is_real=True
                    )
                
                return True
    
    async def log_game(self, user_id: int, bot_id: int, game_type: str, bet_amount: float, win_amount: float, result_data: Dict[str, Any]):
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO games_log (user_id, bot_id, game_type, bet_amount, win_amount, result_data)
                VALUES ($1, $2, $3, $4, $5, $6)
            ''', user_id, bot_id, game_type, bet_amount, win_amount, result_data)
    
    async def get_setting(self, key: str) -> Optional[str]:
        async with self.pool.acquire() as conn:
            value = await conn.fetchval('SELECT value FROM settings WHERE key = $1', key)
            return value
    
    async def set_setting(self, key: str, value: str):
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO settings (key, value)
                VALUES ($1, $2)
                ON CONFLICT (key) DO UPDATE SET value = $2, updated_at = CURRENT_TIMESTAMP
            ''', key, value)
    
    async def get_all_users(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            users = await conn.fetch('SELECT * FROM users ORDER BY created_at DESC')
            return [dict(u) for u in users]
    
    async def get_inactive_users(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            users = await conn.fetch('SELECT * FROM users WHERE is_active = FALSE ORDER BY created_at DESC')
            return [dict(u) for u in users]
    
    async def get_stats(self) -> Dict[str, Any]:
        async with self.pool.acquire() as conn:
            total_users = await conn.fetchval('SELECT COUNT(*) FROM users')
            active_users = await conn.fetchval('SELECT COUNT(*) FROM users WHERE is_active = TRUE')
            total_earned = await conn.fetchval('SELECT COALESCE(SUM(amount), 0) FROM stars_log WHERE transaction_type IN (\'buy\', \'game\')')
            total_paid = await conn.fetchval('SELECT COALESCE(SUM(amount), 0) FROM stars_log WHERE transaction_type = \'withdraw\'')
            pending_withdrawals_count = await conn.fetchval('SELECT COUNT(*) FROM withdrawals WHERE status = \'pending\'')
            pending_withdrawals_amount = await conn.fetchval('SELECT COALESCE(SUM(stars), 0) FROM withdrawals WHERE status = \'pending\'')
            
            return {
                'total_users': total_users,
                'active_users': active_users,
                'total_earned': float(total_earned),
                'total_paid': float(total_paid),
                'pending_withdrawals_count': pending_withdrawals_count,
                'pending_withdrawals_amount': float(pending_withdrawals_amount),
                'profit': float(total_earned) - float(total_paid)
            }
    
    async def register_bot_activation(self, user_id: int, bot_username: str, ref_source: Optional[str] = None):
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO user_bot_activations (user_id, bot_username, ref_source)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id, bot_username) DO NOTHING
            ''', user_id, bot_username, ref_source or 'direct')
    
    async def get_user_activated_bots(self, user_id: int) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            activations = await conn.fetch('''
                SELECT * FROM user_bot_activations WHERE user_id = $1
            ''', user_id)
            return [dict(a) for a in activations]
    
    async def count_all_bots_info(self) -> int:
        async with self.pool.acquire() as conn:
            count = await conn.fetchval('SELECT COUNT(*) FROM bot_info WHERE enabled = TRUE')
            return count or 0
    
    async def get_all_bots_info(self) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            bots = await conn.fetch('SELECT * FROM bot_info WHERE enabled = TRUE ORDER BY bot_order, id')
            return [dict(b) for b in bots]
    
    async def mark_activation_bonus_claimed(self, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                'UPDATE users SET activation_bonus_claimed = TRUE WHERE id = $1',
                user_id
            )
    
    async def get_users_for_reminder(self, hours: int = 24) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            users = await conn.fetch('''
                SELECT u.* FROM users u
                LEFT JOIN cross_promo_reminders r ON u.id = r.user_id
                WHERE u.is_active = TRUE
                AND (r.last_reminder IS NULL OR r.last_reminder < NOW() - INTERVAL '%s hours')
            ''' % hours)
            return [dict(u) for u in users]
    
    async def update_reminder_time(self, user_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO cross_promo_reminders (user_id, last_reminder, reminder_count)
                VALUES ($1, NOW(), 1)
                ON CONFLICT (user_id) DO UPDATE 
                SET last_reminder = NOW(), reminder_count = cross_promo_reminders.reminder_count + 1
            ''', user_id)
    
    async def add_bot_info(self, token: str, username: str, name: str, bot_type: str):
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO bot_info (bot_token, bot_username, bot_name, bot_type)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (bot_token) DO UPDATE 
                SET bot_username = $2, bot_name = $3, bot_type = $4
            ''', token, username, name, bot_type)
    
    async def get_other_bots_for_user(self, user_id: int, current_bot_username: str) -> List[Dict[str, Any]]:
        """Получить список ботов, которые пользователь еще не активировал"""
        async with self.pool.acquire() as conn:
            bots = await conn.fetch('''
                SELECT bi.* FROM bot_info bi
                WHERE bi.enabled = TRUE 
                AND bi.bot_username != $1
                AND NOT EXISTS (
                    SELECT 1 FROM user_bot_activations uba 
                    WHERE uba.user_id = $2 AND uba.bot_username = bi.bot_username
                )
                ORDER BY RANDOM()
                LIMIT 3
            ''', current_bot_username, user_id)
            return [dict(b) for b in bots]
    
    async def check_promo_activation(self, user_id: int, promo_source: str) -> bool:
        """Проверить, не получал ли пользователь уже бонус за переход из этого источника"""
        async with self.pool.acquire() as conn:
            exists = await conn.fetchval('''
                SELECT EXISTS(
                    SELECT 1 FROM user_bot_activations 
                    WHERE user_id = $1 AND ref_source = $2
                )
            ''', user_id, promo_source)
            return not exists
    
    async def get_user_level(self, user_id: int) -> Dict[str, Any]:
        """Получить уровень пользователя"""
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow('SELECT real_stars, virtual_stars FROM users WHERE id = $1', user_id)
            if not user:
                return {'level': 1, 'xp': 0, 'next_level_xp': 100}
            
            total_stars = user['real_stars'] + user['virtual_stars']
            level = int(total_stars // 100) + 1
            xp = total_stars % 100
            next_level_xp = 100
            
            return {'level': level, 'xp': xp, 'next_level_xp': next_level_xp, 'total_stars': total_stars}
    
    async def get_user_achievements(self, user_id: int) -> List[Dict[str, Any]]:
        """Получить достижения пользователя"""
        async with self.pool.acquire() as conn:
            achievements = await conn.fetch('''
                SELECT * FROM user_achievements WHERE user_id = $1 ORDER BY unlocked_at DESC
            ''', user_id)
            return [dict(a) for a in achievements]
    
    async def unlock_achievement(self, user_id: int, achievement_id: str, reward: float = 0):
        """Разблокировать достижение"""
        async with self.pool.acquire() as conn:
            exists = await conn.fetchval('''
                SELECT EXISTS(SELECT 1 FROM user_achievements WHERE user_id = $1 AND achievement_id = $2)
            ''', user_id, achievement_id)
            
            if not exists:
                await conn.execute('''
                    INSERT INTO user_achievements (user_id, achievement_id, unlocked_at)
                    VALUES ($1, $2, NOW())
                ''', user_id, achievement_id)
                
                if reward > 0:
                    await self.add_stars(user_id, reward, 0, 'achievement', f'Достижение: {achievement_id}', is_real=True)
    
    async def get_leaderboard(self, limit: int = 10, period: str = 'all') -> List[Dict[str, Any]]:
        """Получить таблицу лидеров"""
        async with self.pool.acquire() as conn:
            if period == 'daily':
                users = await conn.fetch('''
                    SELECT u.id, u.username, u.first_name, 
                           COALESCE(SUM(sl.amount), 0) as earned
                    FROM users u
                    LEFT JOIN stars_log sl ON u.id = sl.user_id 
                        AND sl.created_at > NOW() - INTERVAL '1 day'
                        AND sl.transaction_type IN ('task', 'game', 'ref')
                    GROUP BY u.id
                    ORDER BY earned DESC
                    LIMIT $1
                ''', limit)
            elif period == 'weekly':
                users = await conn.fetch('''
                    SELECT u.id, u.username, u.first_name, 
                           COALESCE(SUM(sl.amount), 0) as earned
                    FROM users u
                    LEFT JOIN stars_log sl ON u.id = sl.user_id 
                        AND sl.created_at > NOW() - INTERVAL '7 days'
                        AND sl.transaction_type IN ('task', 'game', 'ref')
                    GROUP BY u.id
                    ORDER BY earned DESC
                    LIMIT $1
                ''', limit)
            else:
                users = await conn.fetch('''
                    SELECT id, username, first_name, real_stars + virtual_stars as earned
                    FROM users
                    ORDER BY earned DESC
                    LIMIT $1
                ''', limit)
            
            return [dict(u) for u in users]
    
    async def get_push_settings(self) -> Dict[str, Any]:
        """Получить настройки push-уведомлений"""
        async with self.pool.acquire() as conn:
            settings = {}
            keys = ['push_mode', 'bonus_enabled', 'tasks_enabled', 'crosspromo_enabled', 'morning_time', 'evening_time']
            for key in keys:
                value = await conn.fetchval('SELECT value FROM settings WHERE key = $1', key)
                if value:
                    if key in ['bonus_enabled', 'tasks_enabled', 'crosspromo_enabled']:
                        settings[key.replace('_enabled', '')] = value.lower() == 'true'
                    else:
                        settings[key.replace('push_', '')] = value
            return settings
    
    async def get_menu_settings(self) -> Dict[str, bool]:
        """Получить настройки видимости пунктов меню"""
        async with self.pool.acquire() as conn:
            settings = {}
            result = await conn.fetchval('SELECT value FROM settings WHERE key = $1', 'menu_visibility')
            if result:
                import json
                settings = json.loads(result)
            else:
                # По умолчанию все включено
                settings = {
                    'buy_stars': True,
                    'tasks': True,
                    'daily_bonus': True,
                    'lottery': True,
                    'chat_gpt': True,
                    'gen_image': True,
                    'gen_video': True,
                    'games': True,
                    'cross_promo': True,
                    'withdraw': True,
                    'referrals': True,
                    'profile': True
                }
            return settings
    
    async def toggle_menu_item(self, item_key: str) -> bool:
        """Переключить видимость пункта меню"""
        async with self.pool.acquire() as conn:
            import json
            current = await self.get_menu_settings()
            current[item_key] = not current.get(item_key, True)
            await conn.execute('''
                INSERT INTO settings (key, value)
                VALUES ($1, $2)
                ON CONFLICT (key) DO UPDATE SET value = $2
            ''', 'menu_visibility', json.dumps(current))
            return True
    
    async def get_detailed_stats(self) -> Dict[str, Any]:
        """Получить детальную статистику"""
        async with self.pool.acquire() as conn:
            # Активность по ботам
            bots_activity = {}
            bots = await conn.fetch('SELECT bi.bot_username, COUNT(uba.id) as activations FROM bot_info bi LEFT JOIN user_bot_activations uba ON bi.bot_username = uba.bot_username GROUP BY bi.bot_username')
            for bot in bots:
                bots_activity[bot['bot_username']] = bot['activations']
            
            # Популярность игр
            games_popularity = {}
            games = await conn.fetch('SELECT game_type, COUNT(*) as plays FROM games_log GROUP BY game_type')
            for game in games:
                games_popularity[game['game_type']] = game['plays']
            
            return {
                'bots_activity': bots_activity,
                'games_popularity': games_popularity
            }
    
    async def toggle_bot_status(self, bot_id: int) -> bool:
        """Включить/выключить бота"""
        async with self.pool.acquire() as conn:
            await conn.execute('UPDATE bot_info SET enabled = NOT enabled WHERE id = $1', bot_id)
            return True
    
    async def get_vip_status(self, user_id: int) -> str:
        """Получить VIP статус пользователя"""
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow('SELECT real_stars FROM users WHERE id = $1', user_id)
            if not user:
                return 'bronze'
            
            stars = user['real_stars']
            if stars >= 10000:
                return 'diamond'
            elif stars >= 5000:
                return 'platinum'
            elif stars >= 1000:
                return 'gold'
            elif stars >= 500:
                return 'silver'
            else:
                return 'bronze'
    
    async def create_user_message(self, from_user_id: int, to_user_id: int, message_text: str) -> int:
        """Создать личное сообщение между пользователями"""
        async with self.pool.acquire() as conn:
            message_id = await conn.fetchval('''
                INSERT INTO user_messages (from_user_id, to_user_id, message_text)
                VALUES ($1, $2, $3)
                RETURNING id
            ''', from_user_id, to_user_id, message_text)
            return message_id
    
    async def get_user_messages(self, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """Получить сообщения пользователя"""
        async with self.pool.acquire() as conn:
            messages = await conn.fetch('''
                SELECT m.*, 
                       u_from.username as from_username, u_from.first_name as from_first_name,
                       u_to.username as to_username, u_to.first_name as to_first_name
                FROM user_messages m
                LEFT JOIN users u_from ON m.from_user_id = u_from.id
                LEFT JOIN users u_to ON m.to_user_id = u_to.id
                WHERE m.from_user_id = $1 OR m.to_user_id = $1
                ORDER BY m.created_at DESC
                LIMIT $2
            ''', user_id, limit)
            return [dict(m) for m in messages]
    
    async def mark_message_read(self, message_id: int):
        """Пометить сообщение как прочитанное"""
        async with self.pool.acquire() as conn:
            await conn.execute('''
                UPDATE user_messages SET is_read = TRUE WHERE id = $1
            ''', message_id)

db = Database()
