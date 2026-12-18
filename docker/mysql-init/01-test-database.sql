-- Separate database for pytest, so tests never touch real data.
CREATE DATABASE IF NOT EXISTS marketplace_profit_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON marketplace_profit_test.* TO 'app'@'%';
