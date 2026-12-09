# Aso Khela Hobe — Premium Number Store

A Telegram marketplace starter built with Python, Aiogram 3, SQLAlchemy async and PostgreSQL.
This first release supports **manual stock only**. Provider APIs are intentionally not enabled yet.

## Features
- Customer menu: Buy Number, Deposit, Balance, Number History, Transactions, Support
- Telegram admin panel
- Add/activate/deactivate services
- Add manual stock items
- Add/edit payment methods
- Review and approve/reject deposit requests
- View orders and users
- Atomic stock purchase and balance deduction (database transaction + row lock)
- Admin broadcast
- Environment-based secrets

## 1. Create a Telegram bot
1. Open `@BotFather` in Telegram.
2. Send `/newbot`.
3. Choose display name `Aso Khela Hobe`.
4. Choose a unique username ending in `bot`.
5. Copy the token privately. Do not post it in chats or screenshots.

## 2. Prepare hosting
Use Python 3.11+ and PostgreSQL 14+.
Create a PostgreSQL database and copy its connection URL.

## 3. Configure
Copy `.env.example` to `.env`, then fill:
- `BOT_TOKEN`
- `ADMIN_IDS` (your numeric Telegram user ID; comma-separated for multiple admins)
- `DATABASE_URL`

For PostgreSQL use:
`postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME`

## 4. Install and run
```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\\Scripts\\activate

pip install -r requirements.txt
python -m app.main
```

Tables are created automatically on startup. Keep PostgreSQL backups.

## Admin usage
Open the bot using an admin Telegram account, then send `/admin`.
The admin panel lets you create services, add stock, create payment methods, process deposits, inspect orders/users and broadcast messages.

### Manual stock format
When adding stock, enter one number or item per line. The item is delivered once and marked sold.
Only add numbers you own or are authorized to distribute. Do not add accounts, credentials, or numbers obtained without consent.

### Deposit workflow
Customer chooses a payment method, enters amount and transaction/reference ID. The request stays pending.
An admin verifies the payment independently and approves or rejects it. Approval credits the user's internal balance.
Never approve based only on a screenshot if you can verify the transaction in the payment provider's official app/panel.

## Important limitations in this starter
- Payment collection is manual; no payment gateway is connected.
- API stock/provider integrations are not included in this release.
- `Get File` is reserved as a menu option and currently tells the user to contact support.
- Refund rules, country-level stock, OTP forwarding, and automated provider fulfillment need a separate specification and compliant provider API.
- Do not use this bot to facilitate unauthorized access, account takeover, spam, or bypassing platform verification.

## Security checklist
- Never commit `.env` or share bot tokens/API keys.
- Set `ADMIN_IDS` correctly before running.
- Use HTTPS/secure hosting for any future webhooks.
- Restrict database access and enable backups.
- Rotate the bot token via BotFather immediately if it is exposed.
