import asyncio
import json
import os
import random
import socks
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from telethon import TelegramClient, functions, types
from telethon.errors import FloodWaitError
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.contacts import ImportContactsRequest, SearchRequest
from telethon.tl.types import InputPhoneContact, ReactionEmoji

BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"  # Токен вашего управляющего бота
API_ID = 1234567                       # Ваш api_id с my.telegram.org
API_HASH = "your_api_hash"             # Ваш api_hash с my.telegram.org

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
auth_sessions = {}

# Глобальная переменная для хранения вашего ID администратора (куда отправлять отчеты)
# Укажите ваш Telegram ID цифрами (можно узнать по команде /myid в боте)
ADMIN_CHAT_ID = None 

DIALOGUE_SCRIPTS = [
    [
        ("Привет! Слушай, ты посмотрел ту презентацию, которую вчера скидывали в рабочий чат?", "Привет! Да, глянул по диагонали. В целом неплохо, но есть пара вопросов по цифрам в конце."),
        ("Согласен, мне тоже показалось, что с бюджетом там немного завысили ожидания. Особенно в блоке на маркетинг.", "Именно! Я думал об этом же. Давай созвонимся сегодня вечером минут на пятнадцать, обсудим, как это скорректировать перед встречей с шефом?"),
        ("Давай, я как раз освобожусь примерно к семи вечера. Тебе в Telegram будет удобно созвониться или лучше в Zoom?", "Лучше давай прямо здесь, в телеге, чтобы ссылки не искать лишний раз."),
        ("Договорились, тогда наберите меня в 19:00. Я на связи.", "Ок, понял тебя. До связи!")
    ],
    [
        ("Здорово! Ты не помнишь, какая версия библиотеки сейчас стабильная для проекта?", "Привет! Вроде бы третья версия, но лучше проверить requirements.txt на всякий случай."),
        ("Да я уже глянул, там фиксированная стоит. Просто думал обновиться сегодня.", "Лучше на рабочей машине не трогай пока, а то у меня вчера всё упало из-за конфликта зависимостей."),
        ("Понял тебя, спасибо, что предупредил. Сэкономлю кучу времени.", "Да не за что, обращайся если что.")
    ]
]

class AddAccountStates(StatesGroup):
    waiting_for_session = State()
    waiting_for_proxy = State()
    waiting_for_phone = State()
    waiting_for_code = State()
    waiting_for_password = State()

class AddChannelStates(StatesGroup):
    waiting_for_channels = State()

class SearchChannelStates(StatesGroup):
    waiting_for_keyword = State()

def load_json(filename):
    if not os.path.exists(filename):
        return []
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_proxy_tuple(p_type, addr, port, user, pwd):
    if not addr or not port:
        return None
    proxy_type = socks.SOCKS5 if p_type.lower() == "socks5" else socks.HTTP
    if user and pwd:
        return (proxy_type, addr, int(port), True, user, pwd)
    return (proxy_type, addr, int(port))

# --- Интерфейс бота (Aiogram) ---

@dp.message(CommandStart())
async def cmd_start(message: Message):
    global ADMIN_CHAT_ID
    ADMIN_CHAT_ID = message.from_user.id  # Автоматически сохраняем ID того, кто нажал /start

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить аккаунт и прокси", callback_data="add_acc")],
        [InlineKeyboardButton(text="📋 Список аккаунтов", callback_data="list_acc")],
        [InlineKeyboardButton(text="📢 Управление каналами прогрева", callback_data="manage_channels")],
        [InlineKeyboardButton(text="🔍 Авто-поиск каналов в Telegram", callback_data="search_channels_menu")]
    ])
    await message.answer(f"🤖 **Панель управления фермой прогрева:**\nВаш Chat ID (`{ADMIN_CHAT_ID}`) сохранен для получения отчетов.", reply_markup=keyboard, parse_mode="Markdown")

@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    global ADMIN_CHAT_ID
    ADMIN_CHAT_ID = message.from_user.id
    await message.answer(f"Ваш Telegram Chat ID: `{ADMIN_CHAT_ID}`", parse_mode="Markdown")

@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить аккаунт и прокси", callback_data="add_acc")],
        [InlineKeyboardButton(text="📋 Список аккаунтов", callback_data="list_acc")],
        [InlineKeyboardButton(text="📢 Управление каналами прогрева", callback_data="manage_channels")],
        [InlineKeyboardButton(text="🔍 Авто-поиск каналов в Telegram", callback_data="search_channels_menu")]
    ])
    await callback.message.edit_text("🤖 **Панель управления фермой прогрева:**", reply_markup=keyboard, parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "manage_channels")
async def manage_channels(callback: CallbackQuery):
    channels = load_json("channels.json")
    channels_text = ", ".join(channels) if channels else "Список пуст"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить список каналов вручную", callback_data="edit_channels")],
        [InlineKeyboardButton(text="◀️ Назад в меню", callback_data="back_to_main")]
    ])
    await callback.message.edit_text(f"📢 **Текущие каналы для прогрева:**\n{channels_text}", reply_markup=keyboard, parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "edit_channels")
async def edit_channels_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Отправьте список каналов через запятую или пробел (например: `@durov @telegram`):")
    await state.set_state(AddChannelStates.waiting_for_channels)
    await callback.answer()

@dp.message(AddChannelStates.waiting_for_channels)
async def save_channels_list(message: Message, state: FSMContext):
    raw_text = message.text.strip()
    new_channels = [ch.strip() for ch in raw_text.replace(",", " ").split() if ch.strip().startswith("@")]
    if not new_channels:
        await message.answer("Не найдено каналов, начинающихся с `@`. Попробуйте снова.")
        return
    save_json("channels.json", new_channels)
    await message.answer(f"✅ Сохранено каналов: {len(new_channels)}")
    await state.clear()
    await cmd_start(message)

@dp.callback_query(F.data == "search_channels_menu")
async def search_channels_menu(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите ключевое слово для поиска каналов в Telegram (например: `новости`, `крипта`):")
    await state.set_state(SearchChannelStates.waiting_for_keyword)
    await callback.answer()

@dp.message(SearchChannelStates.waiting_for_keyword)
async def execute_channel_search(message: Message, state: FSMContext):
    keyword = message.text.strip()
    accounts = load_json("accounts.json")
    if not accounts:
        await message.answer("Сначала добавьте хотя бы один аккаунт в систему!")
        await state.clear()
        return

    await message.answer(f"⏳ Ищу публичные каналы по запросу «{keyword}»...")
    acc = accounts[0]
    proxy_tuple = get_proxy_tuple(acc.get("proxy_type", "socks5"), acc.get("addr"), acc.get("port"), acc.get("username"), acc.get("password"))
    client = TelegramClient(acc["session"], API_ID, API_HASH, proxy=proxy_tuple)
    
    found_channels = []
    try:
        await client.connect()
        if await client.is_user_authorized():
            result = await client(SearchRequest(q=keyword, limit=10))
            for chat in result.chats:
                if isinstance(chat, types.Channel) and chat.username:
                    found_channels.append(f"@{chat.username}")
        await client.disconnect()
    except Exception as e:
        await message.answer(f"Ошибка при поиске: {e}")
        await state.clear()
        return

    if found_channels:
        current_channels = load_json("channels.json")
        combined = list(set(current_channels + found_channels))
        save_json("channels.json", combined)
        await message.answer(f"✅ Найдено и добавлено каналов: {len(found_channels)}\nПримеры: {', '.join(found_channels)}")
    else:
        await message.answer("По вашему запросу каналы не найдены.")
    
    await state.clear()
    await cmd_start(message)

@dp.callback_query(F.data == "list_acc")
async def list_accounts(callback: CallbackQuery):
    accounts = load_json("accounts.json")
    if not accounts:
        await callback.message.answer("Список аккаунтов пуст.")
    else:
        text = "📁 **Подключенные аккаунты:**\n\n"
        for acc in accounts:
            text += f"• Сессия: `{acc['session']}` | Прокси: `{acc.get('addr', 'Нет')}`\n"
        await callback.message.answer(text, parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "add_acc")
async def start_add_account(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите уникальное имя для сессии (например, `account_1`):")
    await state.set_state(AddAccountStates.waiting_for_session)
    await callback.answer()

@dp.message(AddAccountStates.waiting_for_session)
async def process_session_name(message: Message, state: FSMContext):
    await state.update_data(session=message.text.strip())
    await message.answer("Введите прокси в формате `socks5:ip:порт:логин:пароль` (или `-` если прокси нет):")
    await state.set_state(AddAccountStates.waiting_for_proxy)

@dp.message(AddAccountStates.waiting_for_proxy)
async def process_proxy(message: Message, state: FSMContext):
    proxy_text = message.text.strip()
    proxy_data = {"proxy_type": "socks5", "addr": "", "port": "", "username": "", "password": ""}
    if proxy_text != "-":
        parts = proxy_text.split(":")
        if len(parts) >= 3:
            proxy_data["proxy_type"], proxy_data["addr"], proxy_data["port"] = parts[0], parts[1], parts[2]
            if len(parts) >= 5:
                proxy_data["username"], proxy_data["password"] = parts[3], parts[4]
    await state.update_data(proxy=proxy_data)
    await message.answer("Введите номер телефона в международном формате (например, `+79991234567`):")
    await state.set_state(AddAccountStates.waiting_for_phone)

@dp.message(AddAccountStates.waiting_for_phone)
async def process_phone(message: Message, state: FSMContext):
    phone = message.text.strip()
    data = await state.get_data()
    proxy_tuple = get_proxy_tuple(**data["proxy"])
    client = TelegramClient(data["session"], API_ID, API_HASH, proxy=proxy_tuple)
    await client.connect()
    try:
        sent_code = await client.send_code_request(phone)
        auth_sessions[message.from_user.id] = {"client": client, "phone": phone, "hash": sent_code.phone_code_hash}
        await message.answer("Код подтверждения отправлен в Telegram. Введите его сюда:")
        await state.set_state(AddAccountStates.waiting_for_code)
    except Exception as e:
        await client.disconnect()
        await message.answer(f"Ошибка: {e}")
        await state.clear()

@dp.message(AddAccountStates.waiting_for_code)
async def process_code(message: Message, state: FSMContext):
    code = message.text.strip().replace(" ", "")
    user_data = auth_sessions.get(message.from_user.id)
    data = await state.get_data()
    try:
        await user_data["client"].sign_in(phone=user_data["phone"], code=code, phone_code_hash=user_data["hash"])
        save_account_config(data)
        await message.answer("✅ Аккаунт успешно добавлен!")
        await state.clear()
    except Exception as e:
        if "Password" in str(e):
            await message.answer("У вас включена 2FA. Введите облачный пароль:")
            await state.set_state(AddAccountStates.waiting_for_password)
        else:
            await user_data["client"].disconnect()
            await message.answer(f"Ошибка входа: {e}")
            await state.clear()

@dp.message(AddAccountStates.waiting_for_password)
async def process_password(message: Message, state: FSMContext):
    user_data = auth_sessions.get(message.from_user.id)
    data = await state.get_data()
    try:
        await user_data["client"].sign_in(password=message.text.strip())
        save_account_config(data)
        await message.answer("✅ Аккаунт с 2FA успешно добавлен!")
        await state.clear()
    except Exception as e:
        await message.answer(f"Ошибка пароля: {e}")
        await state.clear()
    finally:
        await user_data["client"].disconnect()

def save_account_config(data):
    accounts = load_json("accounts.json")
    acc_entry = {"session": data["session"], **data["proxy"]}
    accounts = [a for a in accounts if a["session"] != data["session"]]
    accounts.append(acc_entry)
    save_json("accounts.json", accounts)

# --- Логика прогрева ---

async def ensure_contacts_added(clients_info):
    for i, acc1 in enumerate(clients_info):
        for j, acc2 in enumerate(clients_info):
            if i == j:
                continue
            try:
                contact = InputPhoneContact(phone=acc2["phone"], first_name=acc2["first_name"], last_name="", client_id=random.randint(1000, 9999))
                await acc1["client"](ImportContactsRequest([contact]))
            except Exception:
                pass
    await asyncio.sleep(2)

async def perform_warmup_session():
    accounts_data = load_json("accounts.json")
    channels = load_json("channels.json")
    
    if len(accounts_data) < 2 or not channels:
        print("⚠️ Недостаточно аккаунтов или пустой список каналов. Прогрев пропущен.")
        return

    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Запуск сеанса прогрева...")
    
    clients_info = []
    for acc in accounts_data:
        proxy_tuple = get_proxy_tuple(acc.get("proxy_type", "socks5"), acc.get("addr"), acc.get("port"), acc.get("username"), acc.get("password"))
        client = TelegramClient(acc["session"], API_ID, API_HASH, proxy=proxy_tuple)
        await client.connect()
        if await client.is_user_authorized():
            me = await client.get_me()
            clients_info.append({"session": acc["session"], "client": client, "phone": me.phone, "first_name": me.first_name, "username": me.username})
        else:
            await client.disconnect()

    if len(clients_info) < 2:
        print("⚠️ Авторизованных аккаунтов меньше двух. Прогрев отменен.")
        return

    action_logs = []
    actions_count = 0

    await ensure_contacts_added(clients_info)
    action_logs.append("✅ Все аккаунты добавлены во взаимные контакты")
    actions_count += 1

    for acc_info in clients_info:
        if actions_count >= 10:
            break
        client = acc_info["client"]
        session_name = acc_info["session"]
        
        for channel in channels:
            if actions_count >= 10:
                break
            try:
                await client(JoinChannelRequest(channel))
                action_logs.append(f"[{session_name}] Подписался на {channel}")
                actions_count += 1
                await asyncio.sleep(random.uniform(4, 7))

                history = await client.get_messages(channel, limit=5)
                action_logs.append(f"[{session_name}] Просмотрел ленту в {channel}")
                actions_count += 1
                await asyncio.sleep(random.uniform(3, 5))

                if history:
                    last_msg = history[0]
                    try:
                        await client(functions.messages.SendReactionRequest(
                            peer=await client.get_input_entity(channel),
                            msg_id=last_msg.id,
                            reaction=[ReactionEmoji(emoticon="👍")]
                        ))
                        action_logs.append(f"[{session_name}] Поставил реакцию 👍 в {channel}")
                        actions_count += 1
                    except Exception:
                        pass

                    try:
                        discussion = await client(functions.messages.GetDiscussionMessageRequest(
                            peer=await client.get_input_entity(channel),
                            msg_id=last_msg.id
                        ))
                        if discussion.messages:
                            chat_to_comment = discussion.chats[0]
                            texts = ["Согласен с автором!", "Интересный материал.", "Спасибо за полезную информацию."]
                            await client.send_message(chat_to_comment, random.choice(texts), comment_to=discussion.messages[0].id)
                            action_logs.append(f"[{session_name}] Написал комментарий в {channel}")
                            actions_count += 1
                    except Exception:
                        pass

            except FloodWaitError as e:
                action_logs.append(f"[{session_name}] Лимит FloodWait: пауза {e.seconds}с")
                await asyncio.sleep(e.seconds)
            except Exception:
                pass

    if actions_count < 10 and len(clients_info) >= 2:
        c1 = clients_info[0]["client"]
        c2 = clients_info[1]["client"]
        target_1 = clients_info[1]["username"] if clients_info[1]["username"] else clients_info[1]["phone"]
        target_2 = clients_info[0]["username"] if clients_info[0]["username"] else clients_info[0]["phone"]

        chosen_dialogue = random.choice(DIALOGUE_SCRIPTS)
        for msg1, msg2 in chosen_dialogue:
            if actions_count >= 10:
                break
            try:
                await c1.send_message(target_1, msg1)
                await asyncio.sleep(random.uniform(3, 5))
                await c2.send_message(target_2, msg2)
                action_logs.append(f"[{clients_info[0]['session']} ⇄ {clients_info[1]['session']}] Проведена сессия переписки")
                actions_count += 2
                await asyncio.sleep(random.uniform(4, 6))
            except Exception:
                pass

    # Отправка полного отчета в чат с ботом
    report_text = f"📊 **Отчет о прогреве**\nВремя: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\nВыполнено действий: {actions_count}\n\n" + "\n".join(action_logs)
    
    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(ADMIN_CHAT_ID, report_text, parse_mode="Markdown")
            print("✅ Отчет успешно отправлен в чат с ботом.")
        except Exception as e:
            print(f"Ошибка отправки отчета в чат бота: {e}")
    else:
        print("⚠️ ADMIN_CHAT_ID не задан. Нажмите /start в боте, чтобы бот запомнил ваш ID.")

    for acc in clients_info:
        await acc["client"].disconnect()

async def warmup_scheduler():
    while True:
        try:
            await perform_warmup_session()
        except Exception as e:
            print(f"Ошибка в цикле прогрева: {e}")
        
        sleep_hours = random.uniform(6.0, 9.0)
        print(f"💤 Следующий цикл прогрева начнется через {sleep_hours:.2f} часов.")
        await asyncio.sleep(sleep_hours * 3600)

async def main():
    asyncio.create_task(warmup_scheduler())
    print("🚀 Бот управления и планировщик прогрева запущены!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Работа остановлена пользователем.")
