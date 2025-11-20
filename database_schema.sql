-- Telegram Stars Farm Bot Database Schema

-- Таблица ботов
CREATE TABLE IF NOT EXISTS bots (
  id SERIAL PRIMARY KEY,
  token VARCHAR(255) UNIQUE NOT NULL,
  bot_type VARCHAR(20) NOT NULL CHECK (bot_type IN ('earn1','earn2','earn3','earn4','earn5','game1','game2','game3','game4','game5','admin')),
  enabled BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица пользователей
CREATE TABLE IF NOT EXISTS users (
  id BIGINT PRIMARY KEY,
  username VARCHAR(255),
  first_name VARCHAR(255),
  bot_id INTEGER REFERENCES bots(id),
  ref_code VARCHAR(32) UNIQUE,
  invited_by BIGINT REFERENCES users(id),
  real_stars DECIMAL(10,2) DEFAULT 0,
  virtual_stars DECIMAL(10,2) DEFAULT 0,
  last_daily TIMESTAMP DEFAULT NULL,
  last_lottery TIMESTAMP DEFAULT NULL,
  tickets INTEGER DEFAULT 0,
  is_active BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_bot_id ON users(bot_id);
CREATE INDEX IF NOT EXISTS idx_users_ref_code ON users(ref_code);
CREATE INDEX IF NOT EXISTS idx_users_invited_by ON users(invited_by);

-- Таблица заданий
CREATE TABLE IF NOT EXISTS tasks (
  id SERIAL PRIMARY KEY,
  bot_id INTEGER REFERENCES bots(id),
  task_type VARCHAR(20) NOT NULL CHECK (task_type IN ('channel','group','bot','video','survey','invite','photo','screenshot')),
  title VARCHAR(255) NOT NULL,
  description TEXT,
  url VARCHAR(500),
  reward DECIMAL(10,4) NOT NULL,
  max_per_day INTEGER DEFAULT 1,
  max_completions INTEGER DEFAULT 0,
  current_completions INTEGER DEFAULT 0,
  requires_moderation BOOLEAN DEFAULT FALSE,
  enabled BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tasks_bot_id ON tasks(bot_id);
CREATE INDEX IF NOT EXISTS idx_tasks_enabled ON tasks(enabled);

-- Таблица выполненных заданий
CREATE TABLE IF NOT EXISTS user_tasks (
  id SERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  task_id INTEGER REFERENCES tasks(id),
  status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  proof_url VARCHAR(500),
  completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  moderated_at TIMESTAMP DEFAULT NULL,
  UNIQUE(user_id, task_id, DATE(completed_at))
);

CREATE INDEX IF NOT EXISTS idx_user_tasks_user_id ON user_tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_user_tasks_status ON user_tasks(status);

-- Лог транзакций Stars
CREATE TABLE IF NOT EXISTS stars_log (
  id SERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  bot_id INTEGER REFERENCES bots(id),
  amount DECIMAL(10,2) NOT NULL,
  transaction_type VARCHAR(20) NOT NULL CHECK (transaction_type IN ('buy','task','game','ref','daily','lottery','genai','withdraw','bonus')),
  description TEXT,
  tx_hash VARCHAR(255),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_stars_log_user_id ON stars_log(user_id);
CREATE INDEX IF NOT EXISTS idx_stars_log_type ON stars_log(transaction_type);
CREATE INDEX IF NOT EXISTS idx_stars_log_created ON stars_log(created_at);

-- Таблица заявок на вывод
CREATE TABLE IF NOT EXISTS withdrawals (
  id SERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  stars DECIMAL(10,2) NOT NULL,
  wallet_type VARCHAR(20) DEFAULT 'manual' CHECK (wallet_type IN ('tg_invoice','crypto','manual')),
  wallet_data VARCHAR(255),
  status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending','paid','rejected')),
  admin_note TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  processed_at TIMESTAMP DEFAULT NULL
);

CREATE INDEX IF NOT EXISTS idx_withdrawals_user_id ON withdrawals(user_id);
CREATE INDEX IF NOT EXISTS idx_withdrawals_status ON withdrawals(status);

-- Таблица логов игр
CREATE TABLE IF NOT EXISTS games_log (
  id SERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  bot_id INTEGER REFERENCES bots(id),
  game_type VARCHAR(20) NOT NULL CHECK (game_type IN ('dice','slots','coinflip','roulette','crash')),
  bet_amount DECIMAL(10,2) NOT NULL,
  win_amount DECIMAL(10,2) DEFAULT 0,
  result_data JSONB,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_games_log_user_id ON games_log(user_id);
CREATE INDEX IF NOT EXISTS idx_games_log_game_type ON games_log(game_type);
CREATE INDEX IF NOT EXISTS idx_games_log_created ON games_log(created_at);

-- Таблица настроек
CREATE TABLE IF NOT EXISTS settings (
  id SERIAL PRIMARY KEY,
  key VARCHAR(100) UNIQUE NOT NULL,
  value TEXT NOT NULL,
  description TEXT,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Вставка настроек по умолчанию
INSERT INTO settings (key, value, description) VALUES
  ('min_withdrawal', '100', 'Минимальная сумма для вывода Stars'),
  ('daily_bonus', '1.0', 'Размер ежедневного бонуса'),
  ('lottery_ticket_price', '0.1', 'Цена билета лотереи'),
  ('lottery_min_win', '0.1', 'Минимальный выигрыш в лотерее'),
  ('lottery_max_win', '1.0', 'Максимальный выигрыш в лотерее'),
  ('genai_chat_price', '0.05', 'Цена запроса Chat-GPT'),
  ('genai_image_price', '0.05', 'Цена генерации изображения'),
  ('genai_video_price', '0.1', 'Цена генерации видео'),
  ('dice_rtp', '95', 'RTP для игры Dice (%)'),
  ('slots_rtp', '92', 'RTP для игры Slots (%)'),
  ('coinflip_rtp', '96', 'RTP для игры Coinflip (%)'),
  ('roulette_rtp', '94', 'RTP для игры Roulette (%)'),
  ('crash_rtp', '93', 'RTP для игры Crash (%)')
ON CONFLICT (key) DO NOTHING;

-- Функция для обновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Триггер для обновления updated_at в таблице users
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Триггер для обновления updated_at в таблице settings
CREATE TRIGGER update_settings_updated_at BEFORE UPDATE ON settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
