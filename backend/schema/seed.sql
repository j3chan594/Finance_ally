-- Default seed data. INSERT OR IGNORE keeps existing user data untouched.
-- The {now} placeholder is replaced with an ISO timestamp by app/db.py.

INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at)
VALUES ('default', 10000.0, '{now}');

INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'AAPL', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'GOOGL', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'MSFT', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'AMZN', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'TSLA', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'NVDA', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'META', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'JPM', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'V', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'NFLX', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'QUBT', '{now}');
INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES ('default', 'NBTX', '{now}');
