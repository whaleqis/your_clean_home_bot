import os
import re
import logging
import json
import uuid
import asyncio
import hmac
import hashlib
import urllib.request

from dotenv import load_dotenv
from aiohttp import web
from pathlib import Path
from telegram import Update, BotCommand, BotCommandScopeDefault, BotCommandScopeChat, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, ReplyKeyboardRemove, MenuButtonWebApp, WebAppInfo
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ConversationHandler,
    ContextTypes, filters, CallbackQueryHandler,
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_CHAT_ID = os.getenv("OWNER_CHAT_ID", "").strip()
GOOGLE_SHEETS_URL = os.getenv("GOOGLE_SHEETS_URL", "").strip()
GOOGLE_SHEETS_SECRET = os.getenv("GOOGLE_SHEETS_SECRET", "").strip()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def configure_bot_commands(app: Application):
    """Expose useful slash-command suggestions in Telegram."""
    public_commands = [
        BotCommand("start", "Open the main menu / start the bot"),
        BotCommand("cancel", "Cancel the current action"),
    ]
    await app.bot.set_my_commands(public_commands, scope=BotCommandScopeDefault())

    if OWNER_CHAT_ID:
        admin_commands = public_commands + [
            BotCommand("orders", "View customer orders"),
            BotCommand("stats", "View bot statistics"),
            BotCommand("broadcast", "Send a multilingual announcement"),
        ]
        await app.bot.set_my_commands(
            admin_commands,
            scope=BotCommandScopeChat(chat_id=int(OWNER_CHAT_ID)),
        )

LANG, MENU, SERVICE, AREA, HOURS, NAME, PHONE, ADDRESS, CONTACT_TIME, SERVICE_INFO, DRY_SELECTION, ADDONS = range(12)
MANAGER_CHAT = 12
CONFIRM = 13

LANGS = {
    "hy": {"name": "🇦🇲 Հայերեն", "welcome": "Ընտրեք լեզուն։"},
    "ru": {"name": "🇷🇺 Русский", "welcome": "Выберите язык."},
    "en": {"name": "🇬🇧 English", "welcome": "Choose your language."},
}

# Stable internal service IDs; only their visible labels are translated.
SERVICE_IDS = ["regular", "deep", "post", "steam", "dry", "ironing"]
T = {
"hy": {
    "welcome": "Բարի գալուստ Your Clean Home 💚🧹\n\nՑանկանո՞ւմ եք պատվիրել մաքրություն։ Սեղմեք ներքևի կոճակը՝ ծառայությունն ընտրելու, մոտավոր արժեքը հաշվարկելու և հայտ ուղարկելու համար։\n\nՀարցերի դեպքում կարող եք նաև գրել մենեջերին կամ զանգահարել մեզ։",
    "open_app": "🧹 Պատվիրել մաքրում",
    "menu_hint": "Կարող եք նաև օգտվել ներքևի ընտրացանկից։",
    "menu_services": "🧹 Մեր ծառայությունները", "estimate": "💰 Մոտավոր հաշվարկել",
    "request": "📝 Ուղարկել հայտ", "call": "📞 Զանգահարել մեզ", "manager_chat": "💬 Գրել մենեջերին", "manager_prompt": "Գրեք Ձեր հաղորդագրությունը այստեղ։ Մեր մենեջերը կպատասխանի հնարավորինս շուտ։ 💚", "manager_sent": "Ձեր հաղորդագրությունն ուղարկվել է մենեջերին։ Կարող եք շարունակել գրել։", "manager_unavailable": "Հաղորդագրությունը չհաջողվեց ուղարկել։ Խնդրում ենք զանգահարել՝ 041 10 11 43։",
    "main": "⬅️ Գլխավոր մենյու", "back": "⬅️ Նախորդ քայլ",
    "change_lang": "🌐 Փոխել լեզուն",
    "services_title": "🧹 ՄԵՐ ԾԱՌԱՅՈՒԹՅՈՒՆՆԵՐԸ",
    "service_desc": "• Ընթացիկ մաքրում — տան կանոնավոր մաքրություն։\n\n• Համալիր մաքրում — տան մանրակրկիտ մաքրություն։\n\n• Հետշինարարական մաքրում — վերանորոգումից հետո մաքրություն։\n\n• Գոլորշիով մաքրում — համապատասխան մակերեսների մաքրում գոլորշու միջոցով։\n\n• Քիմմաքրում — փափուկ կահույքի և ներքնակների մաքրում։\n\n• Արդուկում — հագուստի արդուկման ծառայություն։\n\nԳինը կարող է փոխվել՝ կախված աշխատանքի ծավալից և հավելյալ ծառայություններից։",
    "choose_service_est": "Ընտրեք ծառայությունը՝ մոտավոր արժեքը հաշվարկելու համար։",
    "choose_service_req": "Լրացնենք հայտը 💚\n\nԸնտրեք Ձեզ հետաքրքրող ծառայությունը։",
    "choose_service": "Ընտրեք ծառայությունը։",
    "bad_service": "Կներեք, չհասկացա ընտրությունը 😊\nԸնտրեք ծառայություններից մեկը կոճակներով։",
    "choose_area": "Ընտրեք տարածքի մոտավոր մակերեսը կամ սեղմեք «✍️ Այլ մակերես»։",
    "other_area": "✍️ Այլ մակերես", "other_hours": "✍️ Այլ քանակ",
    "area_prompt": "Գրեք տարածքի մակերեսը քառակուսի մետրերով։ Օրինակ՝ 65։",
    "bad_area": "Ընտրեք մակերեսը կոճակներից կամ սեղմեք «✍️ Այլ մակերես»։",
    "area": "📐 Մակերես", "estimate_price": "💰 Մոտավոր հիմնական արժեք",
    "preliminary": "📌 Սա նախնական հաշվարկ է՝ առանց հավելյալ ծառայությունների։ Վերջնական արժեքը կարող է փոփոխվել՝ կախված տարածքի վիճակից և աշխատանքի ծավալից։\n\n🚚 Տեխնիկայի առաքման համար գործում է հավելավճար, որի չափը կախված է հասցեից։",
    "extras_title": "➕ Հավելյալ ծառայություններ",
    "extras_regular": "• Լրացուցիչ սանհանգույց՝ 3 000 դրամ/հատ\n• Սառնարանի մաքրում՝ 3 000 դրամ\n• Պատշգամբի մաքրում՝ 3 000 դրամ\n• Արդուկում՝ 4 000 դրամ/ժամ\n• Կենդանիների առկայության դեպքում՝ 3 000 դրամ",
    "extras_deep": "• Լրացուցիչ սանհանգույց՝ 5 000 դրամ\n• Սառնարանի մաքրում՝ 3 000 դրամ\n• Պատշգամբի մաքրում՝ 5 000 դրամ\n• Գոլորշիով մաքրում՝ 8 000 դրամ\n• Վարագույրների լվացում՝ 2 000 դրամ/հատ\n• Արդուկում՝ 4 000 դրամ/ժամ\n• Կենդանիների առկայության դեպքում՝ 8 000 դրամ",
    "extras_post": "• Դարակների մաքրում՝ 10 000 դրամ\n• Պատշգամբի մաքրում՝ 5 000 դրամ",
    "extras_steam": "Գոլորշիով մաքրման վերջնական արժեքը կախված է մակերեսից և աշխատանքի ծավալից։",
    "extras_dry": "🛋 Քիմմաքրման գներ\n\n• Բազկաթոռ՝ 2 500 դրամ\n• Երկտեղանի բազմոց՝ 8 000 դրամ\n• Եռատեղանի բազմոց՝ 10 000 դրամ\n• Երկտեղանի բազմոց + 2 բազկաթոռ՝ 10 000 դրամ\n• Եռատեղանի բազմոց + 2 բազկաթոռ՝ 12 000 դրամ\n• Անկյունային բազմոց՝ 15 000 դրամ\n• Փափուկ աթոռ՝ 2 000 դրամ\n• Փայտե աթոռ՝ 1 000 դրամ\n• Մեկտեղանի ներքնակ՝ 8 000 դրամ\n• Երկտեղանի ներքնակ՝ 12 000 դրամ\n• Մանկական ներքնակ՝ 6 000 դրամ",
    "extras_ironing": "Արդուկման արժեքը՝ 4 000 դրամ/ժամ։",
    "dry_more": "Մանրամասների համար զանգահարեք՝ 041 10 11 43, կամ սեղմեք «Ուղարկել հայտ», և մենք կզանգահարենք Ձեզ։",
    "ironing_prompt": "Արդուկման արժեքը 4 000 դրամ է մեկ ժամի համար։\nՔանի՞ ժամ է Ձեզ անհրաժեշտ։",
    "ironing_custom": "Մուտքագրեք արդուկման ժամերի քանակը։ Օրինակ՝ 5։",
    "bad_hours": "Ընտրեք ժամերի քանակը կոճակներից կամ սեղմեք «✍️ Այլ քանակ»։",
    "ironing_est": "👔 Արդուկման մոտավոր արժեք",
    "result_more": "Մանրամասների և վերջնական գինը ճշտելու համար զանգահարեք՝ 041 10 11 43, կամ սեղմեք «📝 Ուղարկել հայտ», և մենք կզանգահարենք Ձեզ։",
    "request_from_calc": "Լրացնենք հայտը 💚\n\nԾառայություն՝ {service}\nՄոտավոր արժեք՝ {price}\n\nԻնչպե՞ս դիմենք Ձեզ։ Գրեք Ձեր անունը։",
    "name_prompt": "Ինչպե՞ս դիմենք Ձեզ։ Գրեք Ձեր անունը։", "bad_name": "Կներեք, չհասկացա անունը։ Խնդրում եմ գրեք Ձեր անունը։",
    "phone_prompt": "Ուղարկեք Ձեր հեռախոսահամարը կամ ընտրեք ձեռքով մուտքագրելու տարբերակը։",
    "send_phone": "📲 Ուղարկել հեռախոսահամարս", "type_phone": "✍️ Մուտքագրել հեռախոսահամարը",
    "phone_example": "Մուտքագրեք հեռախոսահամարը, օրինակ՝ 091123456։",
    "bad_phone": "Հեռախոսահամարը կարծես ամբողջական չէ։ Փորձեք կրկին, օրինակ՝ 091123456։",
    "address_prompt": "Նշեք հասցեն կամ թաղամասը։ Եթե դեռ չգիտեք, գրեք «Կճշտեմ»։",
    "bad_address": "Խնդրում եմ նշեք հասցեն կամ թաղամասը, կամ գրեք «Կճշտեմ»։",
    "time_prompt": "📞 Ո՞ր ժամային միջակայքում է հարմար, որ կապ հաստատենք։",
    "time_any": "🕒 Ցանկացած ժամ", "time_choose": "Ընտրեք կապի հարմար ժամային միջակայքը կոճակներից։",
    "thanks": "Շնորհակալություն, Ձեր հայտը ստացանք։ 💚\nՄեր թիմը կապ կհաստատի Ձեզ հետ՝ մանրամասները ճշտելու և վերջնական արժեքը ներկայացնելու համար։\nԿարող եք նաև զանգահարել՝ 041 10 11 43։",
    "send_error": "Հայտը ուղարկելիս խնդիր առաջացավ։ Խնդրում ենք զանգահարել՝ 041 10 11 43։",
    "manager_notification_error": "Ձեր հայտը պահպանվել է, սակայն մենեջերին ծանուցում ուղարկել չհաջողվեց։ Խնդրում ենք զանգահարել՝ 041 101 143։",
    "call_text": "📞 Զանգահարեք մեզ՝ 041 10 11 43։\n\nՍիրով կպատասխանենք Ձեր հարցերին։",
    "unknown": "Կներեք, չհասկացա Ձեր հաղորդագրությունը 😊\nԽնդրում եմ ընտրեք տարբերակներից մեկը ներքևի կոճակներով։",
    "cancelled": "Գործողությունը չեղարկվեց։ Կարող եք սկսել նորից՝ /start հրամանով։",
    "service_names": ["Ընթացիկ մաքրում", "Համալիր մաքրում", "Հետշինարարական մաքրում", "Գոլորշիով մաքրում", "Քիմմաքրում", "Արդուկում"],
    "time_intervals": ["🌅 09:00–12:00", "☀️ 12:00–15:00", "🌤️ 15:00–18:00", "🌙 18:00–21:00"],
    "time_any_text": "Ցանկացած ժամ", "admin_title": "🆕 Your Clean Home — ՆՈՐ ՀԱՅՏ",
    "admin_fields": ["Անուն", "Հեռախոս", "Ծառայություն", "Մակերես / ժամեր", "Մոտավոր արժեք", "Հասցե", "Կապի հարմար ժամ", "Telegram ID"],
    "contact_error": "Չհաջողվեց ստանալ հեռախոսահամարը։ Փորձեք կրկին։",
    "review_title": "Ստուգեք հայտի տվյալները՝ նախքան ուղարկելը։ Անհրաժեշտության դեպքում կարող եք փոփոխել դաշտերը։",
    "review_name": "Անուն",
    "review_phone": "Հեռախոս",
    "review_address": "Հասցե",
    "review_time": "Կապի ժամ",
    "review_service": "Ծառայություն",
    "review_area": "Մակերես / ժամեր",
    "review_price": "Մոտավոր արժեք",
    "review_extras": "Հավելյալներ",
    "confirm_send": "✅ Հաստատել և ուղարկել",
    "edit_name": "✏️ Փոխել անունը",
    "edit_phone": "✏️ Փոխել հեռախոսը",
    "edit_address": "✏️ Փոխել հասցեն",
    "edit_time": "✏️ Փոխել կապի ժամը",
},
"ru": {
    "welcome": "Добро пожаловать в Your Clean Home 💚🧹\n\nХотите заказать уборку? Нажмите кнопку ниже, чтобы выбрать услугу, рассчитать примерную стоимость и отправить заявку.\n\nЕсли у вас есть вопросы, вы также можете написать менеджеру или позвонить нам.",
    "open_app": "🧹 Заказать уборку",
    "menu_hint": "Вы также можете воспользоваться меню внизу.",
    "menu_services": "🧹 Наши услуги", "estimate": "💰 Рассчитать стоимость",
    "request": "📝 Оставить заявку", "call": "📞 Позвонить нам", "manager_chat": "💬 Написать менеджеру", "manager_prompt": "Напишите сообщение здесь. Наш менеджер ответит вам как можно скорее. 💚", "manager_sent": "Ваше сообщение отправлено менеджеру. Можете продолжать писать.", "manager_unavailable": "Не удалось отправить сообщение. Пожалуйста, позвоните: 041 10 11 43.",
    "main": "⬅️ Главное меню", "back": "⬅️ Назад",
    "change_lang": "🌐 Сменить язык",
    "services_title": "🧹 НАШИ УСЛУГИ",
    "service_desc": "• Регулярная уборка — поддержание чистоты дома.\n\n• Генеральная уборка — тщательная уборка всего дома.\n\n• Уборка после ремонта — удаление строительной пыли и загрязнений.\n\n• Паровая уборка — очистка подходящих поверхностей паром.\n\n• Химчистка — чистка мягкой мебели и матрасов.\n\n• Глажка — услуга глажки одежды.\n\nЦена может меняться в зависимости от объёма работ и дополнительных услуг.",
    "choose_service_est": "Выберите услугу, чтобы рассчитать примерную стоимость.",
    "choose_service_req": "Давайте оформим заявку 💚\n\nВыберите интересующую вас услугу.",
    "choose_service": "Выберите услугу.", "bad_service": "Не удалось распознать выбор 😊\nПожалуйста, выберите услугу с помощью кнопок.",
    "choose_area": "Выберите примерную площадь или нажмите «✍️ Другая площадь».",
    "other_area": "✍️ Другая площадь", "other_hours": "✍️ Другое количество",
    "area_prompt": "Введите площадь в квадратных метрах. Например: 65.",
    "bad_area": "Выберите площадь кнопкой или нажмите «✍️ Другая площадь».",
    "area": "📐 Площадь", "estimate_price": "💰 Примерная базовая стоимость",
    "preliminary": "📌 Это предварительный расчёт без дополнительных услуг. Итоговая стоимость может измениться в зависимости от состояния помещения и объёма работ.\n\n🚚 За доставку оборудования взимается дополнительная плата, размер которой зависит от адреса.",
    "extras_title": "➕ Дополнительные услуги",
    "extras_regular": "• Дополнительный санузел: 3 000 драм/шт.\n• Чистка холодильника: 3 000 драм\n• Уборка балкона: 3 000 драм\n• Глажка: 4 000 драм/час\n• Если есть домашние животные: 3 000 драм",
    "extras_deep": "• Дополнительный санузел: 5 000 драм\n• Чистка холодильника: 3 000 драм\n• Уборка балкона: 5 000 драм\n• Паровая уборка: 8 000 драм\n• Стирка штор: 2 000 драм/шт.\n• Глажка: 4 000 драм/час\n• Если есть домашние животные: 8 000 драм",
    "extras_post": "• Чистка шкафов и полок: 10 000 драм\n• Уборка балкона: 5 000 драм",
    "extras_steam": "Итоговая стоимость паровой уборки зависит от площади и объёма работ.",
    "extras_dry": "🛋 Цены на химчистку\n\n• Кресло: 2 500 драм\n• Двухместный диван: 8 000 драм\n• Трёхместный диван: 10 000 драм\n• Двухместный диван + 2 кресла: 10 000 драм\n• Трёхместный диван + 2 кресла: 12 000 драм\n• Угловой диван: 15 000 драм\n• Мягкий стул: 2 000 драм\n• Деревянный стул: 1 000 драм\n• Односпальный матрас: 8 000 драм\n• Двуспальный матрас: 12 000 драм\n• Детский матрас: 6 000 драм",
    "extras_ironing": "Стоимость глажки: 4 000 драм/час.",
    "dry_more": "Для уточнения деталей позвоните: 041 10 11 43 или нажмите «Оставить заявку», и мы вам перезвоним.",
    "ironing_prompt": "Стоимость глажки — 4 000 драм в час.\nСколько часов вам нужно?",
    "ironing_custom": "Введите количество часов глажки. Например: 5.",
    "bad_hours": "Выберите количество часов кнопкой или нажмите «✍️ Другое количество».",
    "ironing_est": "👔 Примерная стоимость глажки",
    "result_more": "Чтобы уточнить детали и итоговую стоимость, позвоните: 041 10 11 43 или нажмите «📝 Оставить заявку», и мы свяжемся с вами.",
    "request_from_calc": "Оформим заявку 💚\n\nУслуга: {service}\nПримерная стоимость: {price}\n\nКак к вам обращаться? Напишите своё имя.",
    "name_prompt": "Как к вам обращаться? Напишите своё имя.", "bad_name": "Не удалось распознать имя. Пожалуйста, введите своё имя.",
    "phone_prompt": "Отправьте номер телефона или выберите ввод вручную.",
    "send_phone": "📲 Отправить мой номер", "type_phone": "✍️ Ввести номер вручную",
    "phone_example": "Введите номер телефона, например: 091123456.",
    "bad_phone": "Похоже, номер неполный. Попробуйте ещё раз, например: 091123456.",
    "address_prompt": "Укажите адрес или район. Если пока не знаете, напишите «Уточню».",
    "bad_address": "Пожалуйста, укажите адрес или район либо напишите «Уточню».",
    "time_prompt": "📞 В какой промежуток времени вам удобно, чтобы мы связались?",
    "time_any": "🕒 В любое время", "time_choose": "Выберите удобный интервал для звонка с помощью кнопок.",
    "thanks": "Спасибо! Мы получили вашу заявку. 💚\nНаша команда свяжется с вами, чтобы уточнить детали и сообщить окончательную стоимость.\nТакже можно позвонить: 041 10 11 43.",
    "send_error": "Не удалось отправить заявку. Пожалуйста, позвоните: 041 10 11 43.",
    "manager_notification_error": "Ваша заявка сохранена, но уведомление менеджеру не отправилось. Пожалуйста, позвоните: 041 101 143.",
    "call_text": "📞 Позвоните нам: 041 10 11 43.\n\nБудем рады ответить на ваши вопросы.",
    "unknown": "Не удалось распознать сообщение 😊\nПожалуйста, выберите один из вариантов с помощью кнопок ниже.",
    "cancelled": "Действие отменено. Чтобы начать заново, отправьте /start.",
    "service_names": ["Регулярная уборка", "Генеральная уборка", "Уборка после ремонта", "Паровая уборка", "Химчистка", "Глажка"],
    "time_intervals": ["🌅 09:00–12:00", "☀️ 12:00–15:00", "🌤️ 15:00–18:00", "🌙 18:00–21:00"],
    "time_any_text": "В любое время", "admin_title": "🆕 Your Clean Home — НОВАЯ ЗАЯВКА",
    "admin_fields": ["Имя", "Телефон", "Услуга", "Площадь / часы", "Примерная стоимость", "Адрес", "Удобное время связи", "Telegram ID"],
    "contact_error": "Не удалось получить номер телефона. Попробуйте ещё раз.",
    "review_title": "Проверьте данные заявки перед отправкой. При необходимости вы можете изменить отдельные поля.",
    "review_name": "Имя",
    "review_phone": "Телефон",
    "review_address": "Адрес",
    "review_time": "Время связи",
    "review_service": "Услуга",
    "review_area": "Площадь / часы",
    "review_price": "Примерная стоимость",
    "review_extras": "Дополнительно",
    "confirm_send": "✅ Подтвердить и отправить",
    "edit_name": "✏️ Изменить имя",
    "edit_phone": "✏️ Изменить телефон",
    "edit_address": "✏️ Изменить адрес",
    "edit_time": "✏️ Изменить время связи",
},
"en": {
    "welcome": "Welcome to Your Clean Home 💚🧹\n\nWould you like to book a cleaning? Tap the button below to choose a service, estimate the price, and send your request.\n\nIf you have questions, you can also message the manager or call us.",
    "open_app": "🧹 Book a cleaning",
    "menu_hint": "You can also use the menu below.",
    "menu_services": "🧹 Our services", "estimate": "💰 Estimate the price",
    "request": "📝 Submit a request", "call": "📞 Call us", "manager_chat": "💬 Chat with a manager", "manager_prompt": "Write your message here. Our manager will reply as soon as possible. 💚", "manager_sent": "Your message has been sent to the manager. You can keep writing.", "manager_unavailable": "We couldn’t send your message. Please call 041 10 11 43.",
    "main": "⬅️ Main menu", "back": "⬅️ Back",
    "change_lang": "🌐 Change language",
    "services_title": "🧹 OUR SERVICES",
    "service_desc": "• Regular cleaning — routine home cleaning.\n\n• Deep cleaning — a thorough clean of your home.\n\n• Post-construction cleaning — cleaning after renovation work.\n\n• Steam cleaning — steam cleaning for suitable surfaces.\n\n• Upholstery and mattress cleaning — professional furniture and mattress cleaning.\n\n• Ironing — clothing ironing service.\n\nPrices may vary depending on the scope of work and additional services.",
    "choose_service_est": "Choose a service to estimate the price.",
    "choose_service_req": "Let’s submit your request 💚\n\nChoose the service you’re interested in.",
    "choose_service": "Please choose a service.", "bad_service": "Sorry, I couldn’t understand that choice 😊\nPlease select one of the services using the buttons.",
    "choose_area": "Choose the approximate area or tap “✍️ Other area”.",
    "other_area": "✍️ Other area", "other_hours": "✍️ Other amount",
    "area_prompt": "Enter the area in square metres. For example: 65.",
    "bad_area": "Choose an area using the buttons or tap “✍️ Other area”.",
    "area": "📐 Area", "estimate_price": "💰 Estimated base price",
    "preliminary": "📌 This is a preliminary estimate and excludes additional services. The final price may vary depending on the condition of the property and the scope of work.\n\n🚚 An additional equipment delivery fee applies; the amount depends on the address.",
    "extras_title": "➕ Additional services",
    "extras_regular": "• Additional bathroom: AMD 3,000 each\n• Fridge cleaning: AMD 3,000\n• Balcony cleaning: AMD 3,000\n• Ironing: AMD 4,000/hour\n• Pets in the home: AMD 3,000",
    "extras_deep": "• Additional bathroom: AMD 5,000\n• Fridge cleaning: AMD 3,000\n• Balcony cleaning: AMD 5,000\n• Steam cleaning: AMD 8,000\n• Curtain washing: AMD 2,000 each\n• Ironing: AMD 4,000/hour\n• Pets in the home: AMD 8,000",
    "extras_post": "• Cupboard and shelf cleaning: AMD 10,000\n• Balcony cleaning: AMD 5,000",
    "extras_steam": "The final steam-cleaning price depends on the area and scope of work.",
    "extras_dry": "🛋 Upholstery and mattress cleaning prices\n\n• Armchair: AMD 2,500\n• Two-seat sofa: AMD 8,000\n• Three-seat sofa: AMD 10,000\n• Two-seat sofa + 2 armchairs: AMD 10,000\n• Three-seat sofa + 2 armchairs: AMD 12,000\n• Corner sofa: AMD 15,000\n• Upholstered chair: AMD 2,000\n• Wooden chair: AMD 1,000\n• Single mattress: AMD 8,000\n• Double mattress: AMD 12,000\n• Child mattress: AMD 6,000",
    "extras_ironing": "Ironing costs AMD 4,000 per hour.",
    "dry_more": "For details, call 041 10 11 43 or tap “Submit a request” and we’ll call you back.",
    "ironing_prompt": "Ironing costs AMD 4,000 per hour.\nHow many hours do you need?",
    "ironing_custom": "Enter the number of ironing hours. For example: 5.",
    "bad_hours": "Choose the number of hours using the buttons or tap “✍️ Other amount”.",
    "ironing_est": "👔 Estimated ironing price",
    "result_more": "To confirm the details and final price, call 041 10 11 43 or tap “📝 Submit a request” and we’ll contact you.",
    "request_from_calc": "Let’s submit your request 💚\n\nService: {service}\nEstimated price: {price}\n\nWhat is your name?",
    "name_prompt": "What should we call you? Please enter your name.", "bad_name": "Sorry, I couldn’t read that as a name. Please enter your name.",
    "phone_prompt": "Share your phone number or choose to enter it manually.",
    "send_phone": "📲 Share my phone number", "type_phone": "✍️ Enter phone number manually",
    "phone_example": "Enter your phone number, for example: 091123456.",
    "bad_phone": "The phone number seems incomplete. Try again, for example: 091123456.",
    "address_prompt": "Enter your address or neighbourhood. If you’re not sure yet, type “I’ll confirm”.",
    "bad_address": "Please enter your address or neighbourhood, or type “I’ll confirm”.",
    "time_prompt": "📞 What time window is convenient for us to contact you?",
    "time_any": "🕒 Any time", "time_choose": "Choose a convenient time window using the buttons.",
    "thanks": "Thank you! We’ve received your request. 💚\nOur team will contact you to confirm the details and provide the final price.\nYou can also call 041 10 11 43.",
    "send_error": "There was a problem submitting your request. Please call 041 10 11 43.",
    "manager_notification_error": "Your request was saved, but we couldn't notify the manager. Please call 041 101 143.",
    "call_text": "📞 Call us: 041 10 11 43.\n\nWe’ll be happy to answer your questions.",
    "unknown": "Sorry, I didn’t understand your message 😊\nPlease choose an option using the buttons below.",
    "cancelled": "Action cancelled. Send /start to begin again.",
    "service_names": ["Regular cleaning", "Deep cleaning", "Post-construction cleaning", "Steam cleaning", "Upholstery cleaning", "Ironing"],
    "time_intervals": ["🌅 09:00–12:00", "☀️ 12:00–15:00", "🌤️ 15:00–18:00", "🌙 18:00–21:00"],
    "time_any_text": "Any time", "admin_title": "🆕 Your Clean Home — NEW REQUEST",
    "admin_fields": ["Name", "Phone", "Service", "Area / hours", "Estimated price", "Address", "Preferred contact time", "Telegram ID"],
    "contact_error": "Could not receive the phone number. Please try again.",
    "review_title": "Please review your request before sending. You can edit any detail if needed.",
    "review_name": "Name",
    "review_phone": "Phone",
    "review_address": "Address",
    "review_time": "Contact time",
    "review_service": "Service",
    "review_area": "Area / hours",
    "review_price": "Estimated price",
    "review_extras": "Extras",
    "confirm_send": "✅ Confirm and send",
    "edit_name": "✏️ Edit name",
    "edit_phone": "✏️ Edit phone",
    "edit_address": "✏️ Edit address",
    "edit_time": "✏️ Edit contact time",
}
}

SERVICE_DETAILS = {
    "hy": {
        "regular": "🏠 Ընթացիկ մաքրում\n\nՏան պարբերական մաքրություն՝ մաքրությունը պահպանելու և առօրյա փոշին ու կեղտը հեռացնելու համար։ Հարմար է բնակարանի կանոնավոր խնամքի համար։\n\n💰 Արժեքը՝ 350 դրամ/քմ, նվազագույնը՝ 14 000 դրամ։",
        "deep": "✨ Համալիր մաքրում\n\nԱվելի մանրակրկիտ մաքրություն՝ տան տարբեր հատվածներում կուտակված փոշին ու կեղտը հեռացնելու համար։ Հարմար է պարբերական խորքային մաքրման կամ հատուկ առիթներից առաջ։\n\n💰 Արժեքը՝ 650 դրամ/քմ, նվազագույնը՝ 26 000 դրամ։",
        "post": "🛠 Հետշինարարական մաքրում\n\nՄաքրություն վերանորոգումից կամ շինարարական աշխատանքներից հետո՝ շինարարական փոշին և մնացորդային կեղտը հեռացնելու համար։\n\n💰 Արժեքը՝ 800 դրամ/քմ, նվազագույնը՝ 32 000 դրամ։",
        "steam": "♨️ Գոլորշիով մաքրում\n\nԳոլորշու միջոցով մաքրում՝ միայն գոլորշու ազդեցությանը համապատասխան մակերեսների համար։ Մակերեսի համապատասխանությունը նախապես ճշտվում է։\n\n💰 Արժեքը կախված է մակերեսից և աշխատանքի ծավալից։",
        "dry": "🛋 Քիմմաքրում\n\nՓափուկ կահույքի և ներքնակների մասնագիտական մաքրում։ Ստորև ներկայացված են հիմնական գները։",
        "ironing": "👔 Արդուկում\n\nՀագուստի արդուկման ծառայություն՝ ըստ անհրաժեշտ ժամերի քանակի։\n\n💰 Արժեքը՝ 4 000 դրամ/ժամ։",
    },
    "ru": {
        "regular": "🏠 Регулярная уборка\n\nПериодическая уборка дома для поддержания чистоты и удаления повседневной пыли и загрязнений. Подходит для регулярного ухода за квартирой.\n\n💰 Стоимость: 350 драм/м², минимум — 14 000 драм.",
        "deep": "✨ Генеральная уборка\n\nБолее тщательная уборка для удаления накопившейся пыли и загрязнений в разных зонах дома. Подходит для периодической глубокой уборки или перед важными событиями.\n\n💰 Стоимость: 650 драм/м², минимум — 26 000 драм.",
        "post": "🛠 Уборка после ремонта\n\nУборка после ремонта или строительных работ для удаления строительной пыли и оставшихся загрязнений.\n\n💰 Стоимость: 800 драм/м², минимум — 32 000 драм.",
        "steam": "♨️ Паровая уборка\n\nОчистка паром поверхностей, которые подходят для такого способа обработки. Совместимость поверхности необходимо уточнить заранее.\n\n💰 Стоимость зависит от площади и объёма работ.",
        "dry": "🛋 Химчистка\n\nПрофессиональная чистка мягкой мебели и матрасов. Ниже указаны основные цены.",
        "ironing": "👔 Глажка\n\nУслуга глажки одежды с оплатой по количеству необходимых часов.\n\n💰 Стоимость: 4 000 драм/час.",
    },
    "en": {
        "regular": "🏠 Regular cleaning\n\nRoutine home cleaning to maintain cleanliness and remove everyday dust and dirt. Suitable for regular home upkeep.\n\n💰 Price: AMD 350/m², minimum charge: AMD 14,000.",
        "deep": "✨ Deep cleaning\n\nA more thorough clean to remove accumulated dust and dirt throughout the home. Suitable for periodic deep cleaning or before a special occasion.\n\n💰 Price: AMD 650/m², minimum charge: AMD 26,000.",
        "post": "🛠 Post-construction cleaning\n\nCleaning after renovation or construction work to remove construction dust and leftover dirt.\n\n💰 Price: AMD 800/m², minimum charge: AMD 32,000.",
        "steam": "♨️ Steam cleaning\n\nSteam cleaning for surfaces suitable for this method. Surface compatibility should be checked in advance.\n\n💰 Price depends on the area and scope of work.",
        "dry": "🛋 Upholstery and mattress cleaning\n\nProfessional cleaning for upholstered furniture and mattresses. Main prices are listed below.",
        "ironing": "👔 Ironing\n\nClothing ironing charged by the number of hours required.\n\n💰 Price: AMD 4,000/hour.",
    },
}

SERVICE_EXTRAS_KEY = {"regular": "extras_regular", "deep": "extras_deep", "post": "extras_post", "steam": "extras_steam", "dry": "extras_dry", "ironing": "extras_ironing"}
SERVICE_PRICES = {
    "regular": ("regular", 350, 14000),
    "deep": ("deep", 650, 26000),
    "post": ("post", 800, 32000),
}


def lang(context):
    return context.user_data.get("lang", "hy")

def tr(context, key, **kwargs):
    return T[lang(context)][key].format(**kwargs)

def service_id(context, visible):
    for i, name in enumerate(T[lang(context)]["service_names"]):
        if visible == name:
            return SERVICE_IDS[i]
    return None

def service_name(context, sid):
    return T[lang(context)]["service_names"][SERVICE_IDS.index(sid)]

def money(amount, context):
    if lang(context) == "en":
        return f"AMD {amount:,.0f}"
    if lang(context) == "ru":
        return f"{amount:,.0f} драм"
    return f"{amount:,.0f}".replace(",", " ") + " դրամ"

def welcome_inline_keyboard(context):
    t = T[lang(context)]
    miniapp_url = os.getenv("TELEGRAM_MINI_APP_URL", "https://www.yourcleanhome.org/").strip()
    return InlineKeyboardMarkup([[InlineKeyboardButton(t["open_app"], web_app=WebAppInfo(url=miniapp_url))]])


def main_keyboard(context):
    t = T[lang(context)]
    miniapp_url = os.getenv("TELEGRAM_MINI_APP_URL", "https://www.yourcleanhome.org/").strip()
    open_app = KeyboardButton(t["open_app"], web_app=WebAppInfo(url=miniapp_url))
    return ReplyKeyboardMarkup([[open_app], [t["call"]], [t["manager_chat"]], [t["change_lang"]]], resize_keyboard=True, is_persistent=True)

def language_keyboard():
    return ReplyKeyboardMarkup([[LANGS["hy"]["name"]], [LANGS["ru"]["name"]], [LANGS["en"]["name"]]], resize_keyboard=True)

def service_keyboard(context):
    names = T[lang(context)]["service_names"]
    t = T[lang(context)]
    return ReplyKeyboardMarkup([[names[0], names[1]], [names[2]], [names[3], names[4]], [names[5]], [t["main"]]], resize_keyboard=True)

def services_browser_keyboard(context):
    """Inline buttons stay attached to the message after a user taps one."""
    t = T[lang(context)]
    names = t["service_names"]
    rows = [
        [InlineKeyboardButton(names[0], callback_data="svc:regular"), InlineKeyboardButton(names[1], callback_data="svc:deep")],
        [InlineKeyboardButton(names[2], callback_data="svc:post"), InlineKeyboardButton(names[3], callback_data="svc:steam")],
        [InlineKeyboardButton(names[4], callback_data="svc:dry"), InlineKeyboardButton(names[5], callback_data="svc:ironing")],
        [InlineKeyboardButton(t["main"], callback_data="svc:main")],
    ]
    return InlineKeyboardMarkup(rows)

def step_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([[t["back"], t["main"]]], resize_keyboard=True, is_persistent=True)

def phone_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([[KeyboardButton(t["send_phone"], request_contact=True)], [t["type_phone"]], [t["back"]], [t["main"]]], resize_keyboard=True)

def result_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([[t["request"], t["call"]], [t["estimate"]], [t["main"]]], resize_keyboard=True, is_persistent=True)

def area_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([["20", "30"], ["40", "50"], ["60", "70"], ["80", "100"], [t["other_area"]], [t["back"]], [t["main"]]], resize_keyboard=True)

def hours_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([["1", "2"], ["3", "4"], [t["other_hours"]], [t["back"]], [t["main"]]], resize_keyboard=True)

def time_keyboard(context):
    t = T[lang(context)]
    return ReplyKeyboardMarkup([[t["time_intervals"][0], t["time_intervals"][1]], [t["time_intervals"][2], t["time_intervals"][3]], [t["time_any"]], [t["back"]], [t["main"]]], resize_keyboard=True)

def calc(sid, area=None, hours=None):
    if sid in SERVICE_PRICES:
        _, rate, minimum = SERVICE_PRICES[sid]
        return max(minimum, area * rate)
    if sid == "steam":
        return 15000 if 0 < area < 10 else area * 1000
    if sid == "ironing":
        return hours * 4000
    return None

DRY_PRODUCTS = [
    {"id":"sofa_2", "price":8000, "image":"sofa_2.jpg", "name":{"hy":"Երկտեղանի բազմոց", "ru":"Двухместный диван", "en":"Two-seat sofa"}},
    {"id":"sofa_3", "price":10000, "image":"sofa_3.jpg", "name":{"hy":"Եռատեղանի բազմոց", "ru":"Трёхместный диван", "en":"Three-seat sofa"}},
    {"id":"sofa_corner", "price":15000, "image":"sofa_corner.jpg", "name":{"hy":"Անկյունային բազմոց", "ru":"Угловой диван", "en":"Corner sofa"}},
    {"id":"armchair", "price":2500, "image":"armchair.jpg", "name":{"hy":"Բազկաթոռ", "ru":"Кресло", "en":"Armchair"}},
    {"id":"chair_soft", "price":2000, "image":"chair_soft.jpg", "name":{"hy":"Փափուկ աթոռ", "ru":"Мягкий стул", "en":"Upholstered chair"}},
    {"id":"chair_wood", "price":1000, "image":"chair_wood.jpg", "name":{"hy":"Փայտե աթոռ", "ru":"Деревянный стул", "en":"Wooden chair"}},
    {"id":"mattress_single", "price":8000, "image":"mattress_single.jpg", "name":{"hy":"Մեկտեղանի ներքնակ", "ru":"Односпальный матрас", "en":"Single mattress"}},
    {"id":"mattress_double", "price":12000, "image":"mattress_double.jpg", "name":{"hy":"Երկտեղանի ներքնակ", "ru":"Двуспальный матрас", "en":"Double mattress"}},
    {"id":"mattress_child", "price":6000, "image":"mattress_child.jpg", "name":{"hy":"Մանկական ներքնակ", "ru":"Детский матрас", "en":"Children’s mattress"}},
    {"id":"pack_2", "price":10000, "image":"sofa_2.jpg", "name":{"hy":"Երկտեղանի բազմոց + 2 բազկաթոռ (փաթեթ)", "ru":"Двухместный диван + 2 кресла (комплект)", "en":"Two-seat sofa + 2 armchairs (package)"}},
    {"id":"pack_3", "price":12000, "image":"sofa_3.jpg", "name":{"hy":"Եռատեղանի բազմոց + 2 բազկաթոռ (փաթեթ)", "ru":"Трёхместный диван + 2 кресла (комплект)", "en":"Three-seat sofa + 2 armchairs (package)"}},
]
DRY_UI = {
 "hy":{"count":"Քանակը", "total":"Ընթացիկ ընդհանուր արժեք", "next":"Հաջորդը ➡️", "prev":"⬅️ Նախորդը", "done":"✅ Հաստատել ընտրությունը", "empty":"Նշեք առնվազն մեկ իր՝ շարունակելու համար։", "summary":"🛋 Քիմմաքրման ընտրության ամփոփում", "intro":"Ընտրեք կահույքը կամ ներքնակը։ Օգտագործեք − / + կոճակները, իսկ փաթեթները կարող եք ընտրել առանձին։", "saved":"Ընտրությունը պահպանվեց։ Կարող եք ուղարկել հայտը՝ վերջնական գինը ճշտելու համար։"},
 "ru":{"count":"Количество", "total":"Текущая сумма", "next":"Далее ➡️", "prev":"⬅️ Назад", "done":"✅ Подтвердить выбор", "empty":"Выберите хотя бы один предмет, чтобы продолжить.", "summary":"🛋 Сводка выбранной химчистки", "intro":"Выберите мебель или матрас. Используйте − / + для изменения количества; комплекты также доступны отдельно.", "saved":"Выбор сохранён. Оставьте заявку, чтобы уточнить окончательную стоимость."},
 "en":{"count":"Quantity", "total":"Current total", "next":"Next ➡️", "prev":"⬅️ Previous", "done":"✅ Confirm selection", "empty":"Select at least one item to continue.", "summary":"🛋 Dry-cleaning selection summary", "intro":"Choose furniture or mattresses. Use − / + to change quantities; packages are available as separate options.", "saved":"Your selection is saved. Submit a request to confirm the final price."}
}

def dry_total(context):
    counts=context.user_data.get("dry_counts", {})
    return sum(p["price"]*counts.get(p["id"],0) for p in DRY_PRODUCTS)

def dry_caption(context, idx):
    p=DRY_PRODUCTS[idx]; language=lang(context); ui=DRY_UI[language]
    count=context.user_data.get("dry_counts",{}).get(p["id"],0)
    return f"{p['name'][language]}\n{money(p['price'], context)}\n{ui['count']}: {count}\n\n{ui['total']}: {money(dry_total(context), context)}\n\n{ui['intro']}"

def dry_keyboard(context, idx):
    ui=DRY_UI[lang(context)]; p=DRY_PRODUCTS[idx]
    count=context.user_data.get("dry_counts",{}).get(p["id"],0)
    rows=[[InlineKeyboardButton("−",callback_data=f"dry:minus:{p['id']}"), InlineKeyboardButton(str(count),callback_data="dry:noop"), InlineKeyboardButton("+",callback_data=f"dry:plus:{p['id']}")]]
    nav=[]
    if idx>0: nav.append(InlineKeyboardButton(ui["prev"],callback_data="dry:prev"))
    if idx<len(DRY_PRODUCTS)-1: nav.append(InlineKeyboardButton(ui["next"],callback_data="dry:next"))
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton(ui["done"],callback_data="dry:done")])
    rows.append([
        InlineKeyboardButton(T[lang(context)]["back"],callback_data="dry:back"),
        InlineKeyboardButton(T[lang(context)]["main"],callback_data="dry:main"),
    ])
    return InlineKeyboardMarkup(rows)

async def show_dry_item(message, context, idx=None, edit=False):
    if idx is None: idx=context.user_data.get("dry_index",0)
    idx=max(0,min(idx,len(DRY_PRODUCTS)-1)); context.user_data["dry_index"]=idx
    p=DRY_PRODUCTS[idx]; path=Path(__file__).resolve().parent/'assets'/'dry_items'/p['image']
    caption=dry_caption(context,idx); keyboard=dry_keyboard(context,idx)
    if edit:
        with path.open('rb') as photo:
            await message.edit_media(media=InputMediaPhoto(media=photo,caption=caption),reply_markup=keyboard)
    else:
        with path.open('rb') as photo:
            await message.reply_photo(photo=photo,caption=caption,reply_markup=keyboard)

async def dry_selection_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query=update.callback_query; await query.answer()
    parts=query.data.split(":")
    action=parts[1] if len(parts)>1 else ""
    if action=="main":
        await query.message.reply_text(tr(context, "welcome"), reply_markup=main_keyboard(context))
        return MENU
    if action=="back":
        await query.message.reply_text(tr(context, "choose_service"), reply_markup=service_keyboard(context))
        return SERVICE
    if action=="noop": return DRY_SELECTION
    idx=context.user_data.get("dry_index",0)
    if action in ("plus","minus") and len(parts)>2:
        pid=parts[2]; counts=context.user_data.setdefault("dry_counts",{})
        counts[pid]=max(0,counts.get(pid,0)+(1 if action=="plus" else -1))
        if counts[pid]==0: counts.pop(pid,None)
        await show_dry_item(query.message,context,idx,edit=True); return DRY_SELECTION
    if action=="next": await show_dry_item(query.message,context,idx+1,edit=True); return DRY_SELECTION
    if action=="prev": await show_dry_item(query.message,context,idx-1,edit=True); return DRY_SELECTION
    if action=="done":
        counts=context.user_data.get("dry_counts",{}); total=dry_total(context); ui=DRY_UI[lang(context)]
        if total<=0:
            await query.message.reply_text(ui["empty"]); return DRY_SELECTION
        lines=[ui["summary"]]
        for p in DRY_PRODUCTS:
            n=counts.get(p["id"],0)
            if n: lines.append(f"• {p['name'][lang(context)]} × {n} — {money(p['price']*n,context)}")
        lines.append(f"\n{ui['total']}: {money(total,context)}")
        lines.append("\n"+ui["saved"])
        context.user_data["service"]="dry"; context.user_data["estimate"]=total
        context.user_data["area"]="; ".join(f"{p['name'][lang(context)]} × {counts[p['id']]}" for p in DRY_PRODUCTS if counts.get(p['id'],0))
        await query.message.reply_text("\n".join(lines),reply_markup=result_keyboard(context)); return MENU
    return DRY_SELECTION

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    user = update.effective_user
    if user:
        await sheets_action({
            "action": "register_user",
            "telegram_id": str(user.id),
            "username": user.username or "",
            "first_name": user.first_name or "",
            "last_name": user.last_name or "",
            "language": "",
        })
    await update.effective_message.reply_text("Բարի գալուստ Your Clean Home 💚\nДобро пожаловать в Your Clean Home 💚\nWelcome to Your Clean Home 💚\n\nChoose your language / Ընտրեք լեզուն / Выберите язык:", reply_markup=language_keyboard())
    return LANG

async def choose_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text
    selected = next((k for k, v in LANGS.items() if text == v["name"]), None)
    if not selected:
        await update.effective_message.reply_text("Please choose a language / Խնդրում ենք ընտրել լեզուն / Пожалуйста, выберите язык.", reply_markup=language_keyboard())
        return LANG
    context.user_data.clear()
    context.user_data["lang"] = selected
    user = update.effective_user
    if user:
        await sheets_action({
            "action": "register_user",
            "telegram_id": str(user.id),
            "username": user.username or "",
            "first_name": user.first_name or "",
            "last_name": user.last_name or "",
            "language": selected,
        })
    await update.effective_message.reply_text(tr(context, "welcome"), reply_markup=welcome_inline_keyboard(context))
    await update.effective_message.reply_text(tr(context, "menu_hint"), reply_markup=main_keyboard(context))
    return MENU

async def change_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("Choose your language / Ընտրեք լեզուն / Выберите язык:", reply_markup=language_keyboard())
    return LANG

async def show_services(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = T[lang(context)]
    prompt = {
        "hy": "Ընտրեք ծառայությունը՝ մանրամասն նկարագրությունը տեսնելու համար։",
        "ru": "Выберите услугу, чтобы посмотреть подробное описание.",
        "en": "Choose a service to view its detailed description.",
    }[lang(context)]
    await update.effective_message.reply_text(tr(context, "services_title") + "\n\n" + prompt, reply_markup=services_browser_keyboard(context))
    return SERVICE_INFO

async def show_service_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data.split(":", 1)[1] if query.data and ":" in query.data else ""
    t = T[lang(context)]

    if action == "main":
        await query.message.reply_text(tr(context, "welcome"), reply_markup=main_keyboard(context))
        return MENU

    if action not in SERVICE_IDS:
        await query.message.reply_text(tr(context, "unknown"), reply_markup=services_browser_keyboard(context))
        return SERVICE_INFO

    sid = action
    detail = SERVICE_DETAILS[lang(context)][sid]
    extras_key = SERVICE_EXTRAS_KEY.get(sid)
    if sid == "dry":
        context.user_data["dry_counts"] = {}
        context.user_data["dry_index"] = 0
        await query.message.reply_text(
            detail + "\n\n" + DRY_UI[lang(context)]["intro"],
            reply_markup=ReplyKeyboardRemove(),
        )
        await show_dry_item(query.message, context, 0)
        return DRY_SELECTION
    elif sid == "ironing":
        detail += "\n\n" + tr(context, "extras_ironing")
    elif extras_key:
        detail += "\n\n" + tr(context, "extras_title") + "\n" + tr(context, extras_key)
    prompt = {
        "hy": "\n\nՍտորև կոճակներով կարող եք ընտրել այլ ծառայություն։ Կոճակները կմնան հասանելի։",
        "ru": "\n\nНиже можно выбрать другую услугу. Кнопки останутся доступными.",
        "en": "\n\nUse the buttons below to view another service. The buttons will remain available.",
    }[lang(context)]
    await query.message.reply_text(detail + prompt, reply_markup=services_browser_keyboard(context))
    return SERVICE_INFO

async def choose_estimate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["flow"] = "estimate"
    context.user_data.pop("service", None)
    context.user_data.pop("estimate", None)
    await update.effective_message.reply_text(tr(context, "choose_service_est"), reply_markup=service_keyboard(context))
    return SERVICE

async def start_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = T[lang(context)]
    context.user_data["request_step"] = "service"
    if context.user_data.get("service") and context.user_data.get("estimate") is not None:
        context.user_data["flow"] = "request"
        context.user_data["request_step"] = "name"
        await update.effective_message.reply_text(tr(context, "request_from_calc", service=service_name(context, context.user_data["service"]), price=money(context.user_data["estimate"], context)), reply_markup=step_keyboard(context))
        return NAME
    context.user_data["flow"] = "request"
    await update.effective_message.reply_text(tr(context, "choose_service_req"), reply_markup=service_keyboard(context))
    return SERVICE

async def return_to_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("request_step", None)
    await update.effective_message.reply_text(
        tr(context, "welcome"),
        reply_markup=main_keyboard(context),
    )
    return MENU


async def choose_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    sid = service_id(context, text)
    if not sid:
        await update.effective_message.reply_text(tr(context, "bad_service"), reply_markup=service_keyboard(context))
        return SERVICE
    context.user_data["service"] = sid
    # Requests continue through the service-specific calculator first.
    if sid == "dry":
        context.user_data["dry_counts"] = {}
        context.user_data["dry_index"] = 0
        await update.effective_message.reply_text(
            DRY_UI[lang(context)]["intro"],
            reply_markup=ReplyKeyboardRemove(),
        )
        await show_dry_item(update.effective_message, context, 0)
        return DRY_SELECTION
    if sid == "ironing":
        await update.effective_message.reply_text(tr(context, "ironing_prompt"), reply_markup=hours_keyboard(context))
        return HOURS
    await update.effective_message.reply_text(tr(context, "choose_area"), reply_markup=area_keyboard(context))
    return AREA

 
# Website-synchronized calculator catalog (AMD).
ADDON_CATALOG = {
 "regular": [("bathroom",3000,"counter"),("fridge",3000,"counter"),("balcony",3000,"counter"),("pets",3000,"check"),("ironing",4000,"hours")],
 "deep": [("bathroomExtra",5000,"counter"),("fridge",3000,"counter"),("balcony",5000,"counter"),("steamAddon",8000,"check"),("pets",8000,"check"),("curtains",2000,"counter"),("ironing",4000,"hours")],
 "post": [("cabinets",10000,"check"),("balcony",5000,"counter")],
 "steam": [], "dry": [], "ironing": []
}
ADDON_LABELS = {
 "hy":{"bathroom":"Լրացուցիչ սանհանգույց","windows":"Լուսամուտների լվացում (1 փեղկ)","washingMachine":"Լվացքի մեքենայի մաքրում","fridge":"Սառնարանի մաքրում","balcony":"Պատշգամբի մաքրում","pets":"Կենդանիների առկայություն","ironing":"Արդուկում","dryCleaning":"Քիմմաքրում","bathroomExtra":"Լրացուցիչ սանհանգույց","cabinets":"Դարակների մաքրում","steamAddon":"Գոլորշիով մաքրում","curtains":"Վարագույրների լվացում"},
 "ru":{"bathroom":"Дополнительный санузел","windows":"Мытьё окон (1 створка)","washingMachine":"Чистка стиральной машины","fridge":"Чистка холодильника","balcony":"Уборка балкона","pets":"Домашние животные","ironing":"Глажка","dryCleaning":"Химчистка","bathroomExtra":"Дополнительный санузел","cabinets":"Чистка шкафов и полок","steamAddon":"Паровая уборка","curtains":"Стирка штор"},
 "en":{"bathroom":"Additional bathroom","windows":"Window cleaning (1 panel)","washingMachine":"Washing machine cleaning","fridge":"Fridge cleaning","balcony":"Balcony cleaning","pets":"Pets present","ironing":"Ironing","dryCleaning":"Dry cleaning","bathroomExtra":"Additional bathroom","cabinets":"Cabinet and shelf cleaning","steamAddon":"Steam cleaning","curtains":"Curtain washing"}
}
ADDON_DONE = {"hy":"✅ Հաշվել ընդհանուր արժեքը","ru":"✅ Рассчитать итоговую стоимость","en":"✅ Calculate total"}
ADDON_SKIP = {"hy":"Առանց հավելյալների","ru":"Без дополнительных услуг","en":"No add-ons"}
ADDON_PROMPT = {"hy":"Ընտրեք անհրաժեշտ հավելյալ ծառայությունները։ Քանակը փոխելու համար օգտագործեք − / + կոճակները։","ru":"Выберите дополнительные услуги. Используйте − / + для изменения количества.","en":"Choose any extras. Use − / + to change quantities."}

def addon_total(context):
    sid=context.user_data.get("service"); values=context.user_data.get("addon_values",{}); dry=context.user_data.get("addon_dry",{})
    total=0
    for item,price,kind in ADDON_CATALOG.get(sid,[]):
        if kind=="check": total += price if values.get(item) else 0
        elif kind in ("counter","hours"): total += price * int(values.get(item,0))
        elif kind=="dry": total += sum(p["price"]*dry.get(p["id"],0) for p in DRY_PRODUCTS)
    return total

def addon_keyboard(context):
    sid=context.user_data["service"]
    values=context.user_data.setdefault("addon_values",{})
    dry=context.user_data.setdefault("addon_dry",{})
    language=lang(context)
    rows=[]
    for item,price,kind in ADDON_CATALOG.get(sid,[]):
        label=ADDON_LABELS[language][item]
        if kind=="check":
            mark="✅" if values.get(item) else "▫️"
            # One full-width button keeps the complete option readable.
            rows.append([InlineKeyboardButton(f"{mark} {label} · {money(price,context)}",callback_data=f"addon:toggle:{item}")])
        elif kind in ("counter","hours"):
            qty=int(values.get(item,0))
            unit=("ժամ" if language=="hy" else ("час" if language=="ru" else "hour")) if kind=="hours" else ("հատ" if language=="hy" else ("шт." if language=="ru" else "pc"))
            suffix=f" / {unit}"
            # Put the full option name on its own row; controls sit below it.
            rows.append([InlineKeyboardButton(f"{label} · {money(price,context)}{suffix}",callback_data="addon:noop")])
            rows.append([
                InlineKeyboardButton("−",callback_data=f"addon:minus:{item}"),
                InlineKeyboardButton(str(qty),callback_data="addon:noop"),
                InlineKeyboardButton("+",callback_data=f"addon:plus:{item}")
            ])
        elif kind=="dry":
            rows.append([InlineKeyboardButton("🛋 "+label,callback_data="addon:drytitle")])
            for p in DRY_PRODUCTS:
                qty=dry.get(p["id"],0)
                rows.append([InlineKeyboardButton(p["name"][language],callback_data="addon:noop")])
                rows.append([
                    InlineKeyboardButton("−",callback_data=f"addon:dryminus:{p['id']}"),
                    InlineKeyboardButton(f"{qty} · {money(p['price'],context)}",callback_data="addon:noop"),
                    InlineKeyboardButton("+",callback_data=f"addon:dryplus:{p['id']}")
                ])
    rows.append([InlineKeyboardButton(ADDON_DONE[language],callback_data="addon:done")])
    rows.append([
        InlineKeyboardButton(T[language]["back"],callback_data="addon:back"),
        InlineKeyboardButton(T[language]["main"],callback_data="addon:main"),
    ])
    return InlineKeyboardMarkup(rows)

def addon_caption(context):
    sid=context.user_data["service"]; language=lang(context)
    area=context.user_data.get("area","")
    base=context.user_data["base_estimate"]; extra=addon_total(context)
    return f"{ADDON_PROMPT[language]}\n\n{area}\n{T[language]['estimate_price']}: {money(base,context)}\n{T[language]['extras_title']}: {money(extra,context)}\n💰 {money(base+extra,context)}"

async def show_addons(message,context,edit=False):
    text=addon_caption(context); markup=addon_keyboard(context)
    if edit: await message.edit_text(text,reply_markup=markup)
    else: await message.reply_text(text,reply_markup=markup)

async def addon_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer(); parts=q.data.split(":"); action=parts[1]
    if action=="noop" or action=="drytitle": return ADDONS
    if action=="main":
        await q.message.reply_text(tr(context, "welcome"), reply_markup=main_keyboard(context))
        return MENU
    if action=="back":
        await q.message.reply_text(tr(context, "choose_area"), reply_markup=area_keyboard(context))
        return AREA
    if action=="done":
        base=context.user_data["base_estimate"]; extra=addon_total(context); total=base+extra
        context.user_data["estimate"]=total
        summary=[]
        sid=context.user_data["service"]; vals=context.user_data.get("addon_values",{})
        for item,price,kind in ADDON_CATALOG.get(sid,[]):
            qty=(1 if vals.get(item) else 0) if kind=="check" else int(vals.get(item,0))
            if kind in ("check","counter","hours") and qty:
                summary.append(f"• {ADDON_LABELS[lang(context)][item]} × {qty}: {money(price*qty,context)}")
        for p in DRY_PRODUCTS:
            qty=context.user_data.get("addon_dry",{}).get(p["id"],0)
            if qty: summary.append(f"• {p['name'][lang(context)]} × {qty}: {money(p['price']*qty,context)}")
        context.user_data["extras"] = "\n".join(summary) if summary else ADDON_SKIP[lang(context)]
        await q.message.reply_text(f"{T[lang(context)]['estimate_price']}: {money(base,context)}\n{T[lang(context)]['extras_title']}: {money(extra,context)}\n💰 {({'hy':'Ընդհանուր','ru':'Итого','en':'Total'}[lang(context)])}: {money(total,context)}\n\n{context.user_data['extras']}\n\n{T[lang(context)]['result_more']}",reply_markup=result_keyboard(context))
        return MENU
    item=parts[2] if len(parts)>2 else ""
    if action in ("toggle","plus","minus"):
        vals=context.user_data.setdefault("addon_values",{})
        if action=="toggle": vals[item]=not vals.get(item,False)
        else: vals[item]=max(0,int(vals.get(item,0))+(1 if action=="plus" else -1))
    elif action in ("dryplus","dryminus"):
        pid=item; dry=context.user_data.setdefault("addon_dry",{})
        dry[pid]=max(0,int(dry.get(pid,0))+(1 if action=="dryplus" else -1))
    await show_addons(q.message,context,edit=True)
    return ADDONS

async def enter_area(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "choose_service"), reply_markup=service_keyboard(context))
        return SERVICE
    if text == t["other_area"]:
        await update.effective_message.reply_text(tr(context, "area_prompt"), reply_markup=step_keyboard(context))
        return AREA
    match = re.search(r"\d+(?:[.,]\d+)?", text)
    if not match or float(match.group().replace(",", ".")) <= 0:
        await update.effective_message.reply_text(tr(context, "bad_area"), reply_markup=area_keyboard(context))
        return AREA
    area = float(match.group().replace(",", "."))
    sid = context.user_data["service"]
    price = calc(sid, area=area)
    context.user_data["area"] = f"{area:g} m²"
    context.user_data["base_estimate"] = price
    context.user_data["addon_values"] = {}
    context.user_data["addon_dry"] = {}
    await show_addons(update.effective_message, context)
    return ADDONS

async def enter_hours(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "choose_service"), reply_markup=service_keyboard(context))
        return SERVICE
    if text == t["other_hours"]:
        await update.effective_message.reply_text(tr(context, "ironing_custom"), reply_markup=step_keyboard(context))
        return HOURS
    match = re.search(r"\d+(?:[.,]\d+)?", text)
    if not match or float(match.group().replace(",", ".")) <= 0:
        await update.effective_message.reply_text(tr(context, "bad_hours"), reply_markup=hours_keyboard(context))
        return HOURS
    hours = float(match.group().replace(",", "."))
    price = calc("ironing", hours=hours)
    context.user_data["area"] = f"{hours:g} h"
    context.user_data["estimate"] = price
    await update.effective_message.reply_text(f'{tr(context, "ironing_est")}: {money(price, context)}\n\n{tr(context, "preliminary")}\n\n{tr(context, "result_more")}', reply_markup=result_keyboard(context))
    return MENU

async def enter_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "choose_service"), reply_markup=service_keyboard(context))
        return SERVICE
    if len(text) < 2:
        await update.effective_message.reply_text(tr(context, "bad_name"), reply_markup=step_keyboard(context))
        return NAME
    context.user_data["name"] = text
    if context.user_data.pop("editing_review_field", None) == "name":
        return await show_request_review(update.effective_message, context)
    context.user_data["request_step"] = "phone"
    await update.effective_message.reply_text(tr(context, "phone_prompt"), reply_markup=phone_keyboard(context))
    return PHONE

async def enter_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "name_prompt"), reply_markup=step_keyboard(context))
        return NAME
    if text == t["type_phone"]:
        await update.effective_message.reply_text(tr(context, "phone_example"), reply_markup=step_keyboard(context))
        return PHONE
    normalized = "".join(ch for ch in text if ch.isdigit() or ch == "+")
    if len("".join(ch for ch in normalized if ch.isdigit())) < 8:
        await update.effective_message.reply_text(tr(context, "bad_phone"), reply_markup=phone_keyboard(context))
        return PHONE
    context.user_data["phone"] = normalized
    if context.user_data.pop("editing_review_field", None) == "phone":
        return await show_request_review(update.effective_message, context)
    context.user_data["request_step"] = "address"
    await update.effective_message.reply_text(tr(context, "address_prompt"), reply_markup=step_keyboard(context))
    return ADDRESS

async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.effective_message.contact
    if not contact or not contact.phone_number:
        await update.effective_message.reply_text(tr(context, "contact_error"), reply_markup=phone_keyboard(context))
        return PHONE
    context.user_data["phone"] = contact.phone_number
    if context.user_data.pop("editing_review_field", None) == "phone":
        return await show_request_review(update.effective_message, context)
    context.user_data["request_step"] = "address"
    await update.effective_message.reply_text(tr(context, "address_prompt"), reply_markup=step_keyboard(context))
    return ADDRESS

async def enter_address(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "phone_prompt"), reply_markup=phone_keyboard(context))
        return PHONE
    if not text:
        await update.effective_message.reply_text(tr(context, "bad_address"), reply_markup=step_keyboard(context))
        return ADDRESS
    context.user_data["address"] = text
    if context.user_data.pop("editing_review_field", None) == "address":
        return await show_request_review(update.effective_message, context)
    context.user_data["request_step"] = "contact_time"
    await update.effective_message.reply_text(tr(context, "time_prompt"), reply_markup=time_keyboard(context))
    return CONTACT_TIME

async def enter_contact_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text.strip()
    t = T[lang(context)]
    if text == t["main"]:
        return await return_to_main_menu(update, context)
    if text == t["back"]:
        await update.effective_message.reply_text(tr(context, "address_prompt"), reply_markup=step_keyboard(context))
        return ADDRESS
    if text == t["time_any"]:
        context.user_data["contact_time"] = t["time_any_text"]
        return await show_request_review(update.effective_message, context)
    if text not in t["time_intervals"]:
        await update.effective_message.reply_text(tr(context, "time_choose"), reply_markup=time_keyboard(context))
        return CONTACT_TIME
    # Save only the selected time window; do not ask for an exact hour.
    context.user_data["contact_time"] = text
    return await show_request_review(update.effective_message, context)

async def save_lead_to_google_sheets(data, user, visible_service, language):
    """Send a completed customer request to the Google Apps Script web app."""
    if not GOOGLE_SHEETS_URL or not GOOGLE_SHEETS_SECRET:
        logger.warning("Google Sheets is not configured; request was not written to the spreadsheet.")
        return False, "Google Sheets URL/secret is not configured"

    telegram_id = user.id if user else "unknown"
    telegram_username = f"@{user.username}" if user and user.username else "not available"
    payload = {
        "key": GOOGLE_SHEETS_SECRET,
        "request_id": data.get("request_id", ""),
        "name": data.get("name", ""),
        "phone": data.get("phone", ""),
        "language": language,
        "service": visible_service,
        "area_hours": data.get("area", ""),
        "extras": data.get("extras", ""),
        "address": data.get("address", ""),
        "contact_time": data.get("contact_time", ""),
        "estimated_price": data.get("estimate", ""),
        "notes": f"Telegram username: {telegram_username}; Telegram ID: {telegram_id}; {data.get('notes', '')}".strip(),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        GOOGLE_SHEETS_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    def _post():
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8", errors="replace")

    try:
        response_text = await asyncio.to_thread(_post)
        result = json.loads(response_text)
        if not result.get("success"):
            error = result.get("error", "Unknown Google Apps Script error")
            logger.error("Google Sheets rejected the lead: %s", error)
            return False, error
        logger.info("Lead saved to Google Sheets; request ID: %s", result.get("request_id"))
        return True, result.get("request_id", "")
    except Exception as exc:
        logger.exception("Could not save lead to Google Sheets")
        return False, str(exc)


async def sheets_action(payload):
    """Send a protected action to Google Apps Script without changing lead submission."""
    if not GOOGLE_SHEETS_URL or not GOOGLE_SHEETS_SECRET:
        return False, "Google Sheets URL/secret is not configured"
    request_payload = dict(payload)
    request_payload["key"] = GOOGLE_SHEETS_SECRET
    body = json.dumps(request_payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        GOOGLE_SHEETS_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    def _post():
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8", errors="replace")

    try:
        response_text = await asyncio.to_thread(_post)
        result = json.loads(response_text)
        if not result.get("success"):
            return False, result.get("error", "Unknown Google Apps Script error")
        return True, result
    except Exception as exc:
        logger.exception("Google Sheets action failed")
        return False, str(exc)


def lead_status_keyboard(request_id):
    statuses = [
        ("New", "🆕 New"),
        ("Contacted", "📞 Contacted"),
        ("Confirmed", "✅ Confirmed"),
        ("Completed", "🧹 Completed"),
        ("Cancelled", "❌ Cancelled"),
    ]
    rows = []
    for i in range(0, len(statuses), 2):
        rows.append([
            InlineKeyboardButton(label, callback_data=f"status:{request_id}:{status}")
            for status, label in statuses[i:i + 2]
        ])
    return InlineKeyboardMarkup(rows)


STATUS_LABELS = {
    "New": "🆕 New",
    "Contacted": "📞 Contacted",
    "Confirmed": "✅ Confirmed",
    "Completed": "🧹 Completed",
    "Cancelled": "❌ Cancelled",
}


def status_filter_keyboard():
    rows = [
        [InlineKeyboardButton("📋 All", callback_data="orderfilter:All")],
        [InlineKeyboardButton(STATUS_LABELS["New"], callback_data="orderfilter:New"),
         InlineKeyboardButton(STATUS_LABELS["Contacted"], callback_data="orderfilter:Contacted")],
        [InlineKeyboardButton(STATUS_LABELS["Confirmed"], callback_data="orderfilter:Confirmed"),
         InlineKeyboardButton(STATUS_LABELS["Completed"], callback_data="orderfilter:Completed")],
        [InlineKeyboardButton(STATUS_LABELS["Cancelled"], callback_data="orderfilter:Cancelled")],
    ]
    return InlineKeyboardMarkup(rows)


async def update_lead_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    owner_id = str(OWNER_CHAT_ID).strip()
    if not owner_id or not query.message or str(query.message.chat_id) != owner_id:
        await query.answer("Not authorized.", show_alert=True)
        return

    try:
        _, request_id, status = query.data.split(":", 2)
    except (AttributeError, ValueError):
        await query.answer("Invalid status action.", show_alert=True)
        return

    if status not in STATUS_LABELS:
        await query.answer("Unknown status.", show_alert=True)
        return

    ok, result = await sheets_action({"action": "update_status", "request_id": request_id, "status": status})
    if not ok:
        await query.answer("Could not update Google Sheets.", show_alert=True)
        logger.error("Could not update lead status: %s", result)
        return

    original_text = query.message.text or ""
    lines = [line for line in original_text.splitlines() if not line.startswith("📌 Status:")]
    lines.append(f"📌 Status: {STATUS_LABELS[status]}")
    try:
        await query.edit_message_text(text="\n".join(lines), reply_markup=lead_status_keyboard(request_id))
    except Exception:
        logger.exception("Status saved in Sheets, but Telegram message could not be edited.")
    await query.answer(f"Status updated: {STATUS_LABELS[status]}")


async def orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    owner_id = str(OWNER_CHAT_ID).strip()
    if not owner_id or not user or str(user.id) != owner_id:
        await update.effective_message.reply_text("This command is available to the bot owner only.")
        return
    await send_orders(update.effective_message, context, "All")


async def send_orders(message, context, status_filter="All", callback_query=None):
    ok, result = await sheets_action({"action": "get_orders"})
    if not ok:
        err = "Could not retrieve orders from Google Sheets. Check the Apps Script deployment."
        if callback_query:
            await callback_query.answer(err, show_alert=True)
        else:
            await message.reply_text(err)
        logger.error("Could not retrieve orders: %s", result)
        return

    orders = result.get("orders", [])
    if status_filter != "All":
        orders = [o for o in orders if str(o.get("status", "New")) == status_filter]
    # Newest first, show up to 15 per Telegram message to avoid message-length limits.
    orders = list(reversed(orders))[:15]
    title = "📋 Your Clean Home — Orders"
    if status_filter != "All":
        title += f"\nFilter: {STATUS_LABELS.get(status_filter, status_filter)}"
    lines = [title, ""]
    for order in orders:
        status = str(order.get("status") or "New")
        lines.append(
            f"{STATUS_LABELS.get(status, status)} | {order.get('request_id', '—')}\n"
            f"👤 {order.get('name', '—')} · 🧹 {order.get('service', '—')}\n"
            f"💰 {order.get('estimated_price', '—')} AMD · 📅 {order.get('created_at', '—')}"
        )
    if not orders:
        lines.append("No orders found for this status.")
    text = "\n".join(lines)
    if callback_query:
        await callback_query.answer()
        try:
            await callback_query.edit_message_text(text=text, reply_markup=status_filter_keyboard())
        except Exception:
            await message.reply_text(text, reply_markup=status_filter_keyboard())
    else:
        await message.reply_text(text, reply_markup=status_filter_keyboard())


async def order_filter_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    owner_id = str(OWNER_CHAT_ID).strip()
    if not owner_id or not user or str(user.id) != owner_id:
        await query.answer("Not authorized.", show_alert=True)
        return
    status_filter = query.data.split(":", 1)[1]
    if status_filter != "All" and status_filter not in STATUS_LABELS:
        await query.answer("Unknown filter.", show_alert=True)
        return
    await send_orders(query.message, context, status_filter, callback_query=query)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    owner_id = str(OWNER_CHAT_ID).strip()
    if not owner_id or not user or str(user.id) != owner_id:
        await update.effective_message.reply_text(
            "This command is available to the bot owner only."
        )
        return

    ok, result = await sheets_action({"action": "get_stats"})
    if not ok:
        await update.effective_message.reply_text(
            "Could not get statistics from Google Sheets. Please check the Apps Script deployment."
        )
        logger.error("Could not get stats: %s", result)
        return

    stats = result.get("stats", {})
    statuses = stats.get("statuses", {})
    services = stats.get("services", {})
    users = stats.get("users", {})
    languages = users.get("languages", {})
    lines = [
        "📊 Your Clean Home — վիճակագրություն",
        "",
        "👥 ՕԳՏԱՏԵՐԵՐ",
        f"• Ընդհանուր՝ {users.get('total', 0)}",
        f"• Այսօր՝ {users.get('today', 0)}",
        f"• Այս շաբաթ՝ {users.get('this_week', 0)}",
        f"• Այս ամիս՝ {users.get('this_month', 0)}",
        f"• Հայերեն՝ {languages.get('hy', 0)}",
        f"• Русский՝ {languages.get('ru', 0)}",
        f"• English՝ {languages.get('en', 0)}",
        "",
        "📦 ՊԱՏՎԵՐՆԵՐ",
        f"• Ընդհանուր՝ {stats.get('total', 0)}",
        f"• Նոր՝ {statuses.get('New', 0)}",
        f"• Կապ հաստատված՝ {statuses.get('Contacted', 0)}",
        f"• Հաստատված՝ {statuses.get('Confirmed', 0)}",
        f"• Ավարտված՝ {statuses.get('Completed', 0)}",
        f"• Չեղարկված՝ {statuses.get('Cancelled', 0)}",
        "",
        "🧽 Ըստ ծառայությունների՝",
    ]
    if services:
        lines.extend(f"• {name}: {count}" for name, count in sorted(services.items()))
    else:
        lines.append("• Դեռ պատվերներ չկան։")
    await update.effective_message.reply_text("\n".join(lines))



# Admin-only multilingual text broadcast conversation states.
BROADCAST_HY, BROADCAST_RU, BROADCAST_EN, BROADCAST_CONFIRM = range(20, 24)

async def broadcast_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not OWNER_CHAT_ID or not user or str(user.id) != str(OWNER_CHAT_ID):
        await update.effective_message.reply_text("This command is available to the bot owner only.")
        return ConversationHandler.END
    context.user_data["broadcast_messages"] = {}
    await update.effective_message.reply_text(
        "📣 Broadcast setup\n\nSend the Armenian version of the message."
    )
    return BROADCAST_HY


async def broadcast_collect_hy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["broadcast_messages"]["hy"] = update.effective_message.text
    await update.effective_message.reply_text("Now send the Russian version.")
    return BROADCAST_RU


async def broadcast_collect_ru(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["broadcast_messages"]["ru"] = update.effective_message.text
    await update.effective_message.reply_text("Now send the English version.")
    return BROADCAST_EN


async def broadcast_collect_en(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["broadcast_messages"]["en"] = update.effective_message.text
    messages = context.user_data["broadcast_messages"]
    await update.effective_message.reply_text("📣 BROADCAST PREVIEW — Armenian\n\n" + messages["hy"])
    await update.effective_message.reply_text("🇷🇺 Russian\n\n" + messages["ru"])
    await update.effective_message.reply_text("🇬🇧 English\n\n" + messages["en"])
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Send to everyone", callback_data="broadcast:confirm"),
        InlineKeyboardButton("✖️ Cancel", callback_data="broadcast:cancel"),
    ]])
    await update.effective_message.reply_text(
        "Confirm sending these messages to all registered bot users?",
        reply_markup=keyboard,
    )
    return BROADCAST_CONFIRM


async def broadcast_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not OWNER_CHAT_ID or not user or str(user.id) != str(OWNER_CHAT_ID):
        await query.answer("Not authorized.", show_alert=True)
        return ConversationHandler.END
    await query.answer()
    if query.data == "broadcast:cancel":
        context.user_data.pop("broadcast_messages", None)
        await query.edit_message_text("Broadcast cancelled. Nothing was sent.")
        return ConversationHandler.END

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text("⏳ Sending messages…")
    ok, result = await sheets_action({"action": "get_users"})
    if not ok:
        logger.error("Broadcast could not retrieve users: %s", result)
        await query.message.reply_text("Could not retrieve registered users. Check the Apps Script deployment.")
        context.user_data.pop("broadcast_messages", None)
        return ConversationHandler.END

    recipients = result.get("users", [])
    messages = context.user_data.get("broadcast_messages", {})
    sent = 0
    failed = 0
    blocked = 0
    for recipient in recipients:
        chat_id = str(recipient.get("telegram_id", "")).strip()
        if not chat_id:
            failed += 1
            continue
        language = str(recipient.get("language", "hy")).lower()
        text = messages.get(language) or messages.get("hy", "")
        try:
            await context.bot.send_message(chat_id=int(chat_id), text=text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception as exc:
            failed += 1
            error_name = type(exc).__name__
            if error_name in ("Forbidden", "ChatNotFound"):
                blocked += 1
            logger.warning("Broadcast delivery failed for Telegram user %s (%s)", chat_id, error_name)

    context.user_data.pop("broadcast_messages", None)
    await query.message.reply_text(
        "📊 Broadcast finished\n\n"
        f"👥 Recipients: {len(recipients)}\n"
        f"✅ Sent: {sent}\n"
        f"❌ Failed: {failed}\n"
        f"🚫 Blocked/unreachable: {blocked}"
    )
    return ConversationHandler.END


async def broadcast_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("broadcast_messages", None)
    await update.effective_message.reply_text("Broadcast cancelled. Nothing was sent.")
    return ConversationHandler.END


async def show_request_review(message, context):
    data = context.user_data
    t = T[lang(context)]
    sid = data.get("service")
    service = service_name(context, sid) if sid in SERVICE_IDS else "—"
    price = money(data["estimate"], context) if data.get("estimate") is not None else "—"
    summary = (
        f"{t['review_title']}\n\n"
        f"🧹 {t['review_service']}: {service}\n"
        f"📐 {t['review_area']}: {data.get('area', '—')}\n"
        f"💰 {t['review_price']}: {price}\n"
        f"➕ {t['review_extras']}: {data.get('extras', '—')}\n\n"
        f"👤 {t['review_name']}: {data.get('name', '—')}\n"
        f"📞 {t['review_phone']}: {data.get('phone', '—')}\n"
        f"📍 {t['review_address']}: {data.get('address', '—')}\n"
        f"🕒 {t['review_time']}: {data.get('contact_time', '—')}"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(t["confirm_send"], callback_data="review:send")],
        [InlineKeyboardButton(t["edit_name"], callback_data="review:name"), InlineKeyboardButton(t["edit_phone"], callback_data="review:phone")],
        [InlineKeyboardButton(t["edit_address"], callback_data="review:address"), InlineKeyboardButton(t["edit_time"], callback_data="review:time")],
        [InlineKeyboardButton(t["main"], callback_data="review:main")],
    ])
    await message.reply_text(summary, reply_markup=keyboard)
    return CONFIRM


async def request_review_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    t = T[lang(context)]
    action = query.data.split(":", 1)[1]
    if action == "send":
        if context.user_data.get("request_step") == "submitting":
            return CONFIRM
        return await finish_lead(update, context)
    if action == "main":
        context.user_data.clear()
        await query.message.reply_text(tr(context, "welcome"), reply_markup=main_keyboard(context))
        return MENU
    prompts = {
        "name": (t["name_prompt"], NAME, step_keyboard(context)),
        "phone": (t["phone_prompt"], PHONE, phone_keyboard(context)),
        "address": (t["address_prompt"], ADDRESS, step_keyboard(context)),
        "time": (t["time_prompt"], CONTACT_TIME, time_keyboard(context)),
    }
    if action in prompts:
        context.user_data["editing_review_field"] = action
        prompt, state, keyboard = prompts[action]
        await query.message.reply_text(prompt, reply_markup=keyboard)
        return state
    return CONFIRM


async def finish_lead(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = context.user_data
    if data.get("request_step") == "submitting":
        return CONFIRM
    data["request_step"] = "submitting"
    data.setdefault("request_id", str(uuid.uuid4()))
    user = update.effective_user
    t = T[lang(context)]
    sid = data.get("service")
    visible_service = service_name(context, sid) if sid in SERVICE_IDS else "—"
    price = money(data["estimate"], context) if data.get("estimate") is not None else "—"
    username = f"@{user.username}" if user and user.username else "չկա"

    # Save the request to Google Sheets before notifying the owner.
    sheets_ok, sheets_info = await save_lead_to_google_sheets(
        data, user, visible_service, lang(context)
    )

    if not sheets_ok:
        logger.error("Order %s was not saved; customer can retry safely.", data["request_id"])
        await update.effective_message.reply_text(
            tr(context, "send_error"),
            reply_markup=main_keyboard(context),
        )
        data["request_step"] = "ready_to_retry"
        return CONFIRM

    # Keep the owner notification in the compact, emoji-labeled format used previously.
    lead = (
        f"{t['admin_title']}\n\n"
        f"👤 Անուն՝ {data.get('name', '—')}\n"
        f"📞 Հեռախոս՝ {data.get('phone', '—')}\n"
        f"🧹 Ծառայություն՝ {visible_service}\n"
        f"📐 Մակերես / ժամեր՝ {data.get('area', '—')}\n"
        f"💰 Մոտավոր արժեք՝ {price}\n"
        f"➕ Հավելյալներ՝ {data.get('extras', '—')}\n"
        f"📍 Հասցե՝ {data.get('address', '—')}\n"
        f"🕒 Կապի հարմար ժամ՝ {data.get('contact_time', '—')}\n"
        f"💬 Telegram՝ {username}\n"
        f"🆔 Telegram ID՝ {user.id if user else '—'}\n"
        f"📌 Status: {STATUS_LABELS['New']}"
    )
    if OWNER_CHAT_ID:
        try:
            keyboard = lead_status_keyboard(sheets_info) if sheets_ok and sheets_info else None
            await context.bot.send_message(
                chat_id=OWNER_CHAT_ID,
                text=lead,
                reply_markup=keyboard,
            )
        except Exception:
            logger.exception("Order %s saved to Sheets, but manager notification failed", sheets_info)
            await update.effective_message.reply_text(
                tr(context, "manager_notification_error"),
                reply_markup=main_keyboard(context),
            )
            context.user_data.clear()
            return MENU
    else:
        logger.warning("OWNER_CHAT_ID is missing. Lead:\n%s", lead)
    await update.effective_message.reply_text(tr(context, "thanks"), reply_markup=main_keyboard(context))
    context.user_data.clear()
    return MENU

async def start_manager_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(tr(context, "manager_prompt"), reply_markup=main_keyboard(context))
    return MANAGER_CHAT

async def manager_chat_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    text = (message.text or message.caption or "").strip()
    t = T[lang(context)]
    if text in (t["main"], t["back"]):
        await message.reply_text(tr(context, "welcome"), reply_markup=main_keyboard(context))
        return MENU
    if not OWNER_CHAT_ID:
        await message.reply_text(tr(context, "manager_unavailable"))
        return MANAGER_CHAT
    user = update.effective_user
    header = f"💬 CLIENT MESSAGE\nClient ID: {user.id}\nName: {user.full_name}\nUsername: @{user.username or 'not set'}\nLanguage: {lang(context)}"
    try:
        await context.bot.send_message(chat_id=int(OWNER_CHAT_ID), text=header)
        await context.bot.copy_message(chat_id=int(OWNER_CHAT_ID), from_chat_id=message.chat_id, message_id=message.message_id)
        await message.reply_text(tr(context, "manager_sent"))
    except Exception:
        logger.exception("Could not forward customer message to manager")
        await message.reply_text(tr(context, "manager_unavailable"))
    return MANAGER_CHAT

async def manager_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    replied = update.effective_message.reply_to_message
    if not replied or not replied.text:
        return
    match = re.search(r"Client ID: (\d+)", replied.text)
    if not match:
        return
    client_id = int(match.group(1))
    try:
        await context.bot.copy_message(chat_id=client_id, from_chat_id=update.effective_chat.id, message_id=update.effective_message.message_id)
        await update.effective_message.reply_text("✅ Reply sent to the customer.")
    except Exception:
        logger.exception("Could not send manager reply to customer %s", client_id)
        await update.effective_message.reply_text("Could not send the reply. The customer may have blocked the bot.")

async def call_us(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(tr(context, "call_text"), reply_markup=main_keyboard(context))
    return MENU

async def resume_after_restart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Recover recognized keyboard replies and continue a partially completed request
    if ConversationHandler's state is unexpectedly missing.
    """
    text = (update.effective_message.text or "").strip()

    # If the user is in the middle of a request, route the reply to that step first.
    # This prevents name/address/time replies from falling into the generic menu handler.
    step = context.user_data.get("request_step")
    t = T[lang(context)]
    if step == "name" and text not in (t["main"], t["back"]):
        return await enter_name(update, context)
    if step == "phone" and text not in (t["main"], t["back"]):
        return await enter_phone(update, context)
    if step == "address" and text not in (t["main"], t["back"]):
        return await enter_address(update, context)
    if step == "contact_time" and text not in (t["main"], t["back"]):
        return await enter_contact_time(update, context)

    # Infer the language from the button the user actually pressed.
    selected_language = None
    for language, translations in T.items():
        button_texts = [
            translations["menu_services"], translations["estimate"],
            translations["request"], translations["call"], translations["manager_chat"],
            translations["change_lang"], translations["main"],
            translations["back"],
        ] + translations["service_names"]
        if text in button_texts:
            selected_language = language
            break

    # Language buttons are recognizable by their visible text, regardless of emoji encoding.
    if "Հայերեն" in text:
        context.user_data["lang"] = "hy"
        return await choose_language(update, context)
    if "Русский" in text:
        context.user_data["lang"] = "ru"
        return await choose_language(update, context)
    if "English" in text:
        context.user_data["lang"] = "en"
        return await choose_language(update, context)

    if selected_language:
        context.user_data["lang"] = selected_language

    # Route the button to the same handler used during a normal conversation.
    for language, translations in T.items():
        if text == translations["menu_services"]:
            return await show_services(update, context)
        if text == translations["estimate"]:
            return await choose_estimate(update, context)
        if text == translations["request"]:
            return await start_request(update, context)
        if text == translations["call"]:
            return await call_us(update, context)
        if text == translations["change_lang"]:
            return await change_language(update, context)
        if text in translations["service_names"]:
            return await choose_service(update, context)
        if text == translations["main"]:
            await update.effective_message.reply_text(
                tr(context, "welcome"), reply_markup=main_keyboard(context)
            )
            return MENU

    # The text was not a known button. Show a helpful menu instead of ignoring it.
    await update.effective_message.reply_text(
        tr(context, "unknown"), reply_markup=main_keyboard(context)
    )
    return MENU


async def unknown_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Customer ordering now happens in the Mini App. Do not restart legacy flows.
    await update.effective_message.reply_text(
        tr(context, "welcome"),
        reply_markup=main_keyboard(context),
    )
    return MENU

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text("Action cancelled / Գործողությունը չեղարկվեց / Действие отменено. Send /start.", reply_markup=language_keyboard())
    return LANG

async def run_webhook(app):
    """Run the Telegram bot as an HTTP webhook service (Render Web Service)."""
    base_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not base_url:
        raise RuntimeError("RENDER_EXTERNAL_URL is missing. Deploy this service on Render.")
    if not webhook_secret:
        raise RuntimeError("TELEGRAM_WEBHOOK_SECRET is missing. Set it in Render environment variables.")

    async def health(_request):
        return web.Response(text="Your Clean Home bot is running.")

    allowed_origins = {
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "MINIAPP_ALLOWED_ORIGINS",
            "https://www.yourcleanhome.org,https://yourcleanhome.org",
        ).split(",")
        if origin.strip()
    }

    def miniapp_response(payload, status=200, origin=None):
        headers = {"Cache-Control": "no-store", "Vary": "Origin"}
        if origin in allowed_origins:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
            headers["Access-Control-Allow-Headers"] = "Content-Type"
            headers["Access-Control-Max-Age"] = "600"
        return web.json_response(payload, status=status, headers=headers)

    def validate_telegram_init_data(init_data):
        """Verify Telegram Mini App initData; log rejection reasons without sensitive values."""
        from urllib.parse import parse_qsl
        if not BOT_TOKEN:
            logger.error("Mini App auth rejected: BOT_TOKEN is not configured.")
            return None
        if not init_data:
            logger.warning("Mini App auth rejected: initData is empty.")
            return None
        if len(init_data) > 8192:
            logger.warning("Mini App auth rejected: initData exceeds size limit.")
            return None
        try:
            fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
            received_hash = fields.pop("hash", "")
            auth_date = int(fields.get("auth_date", "0"))
            now = int(__import__("time").time())
            if not received_hash:
                logger.warning("Mini App auth rejected: hash is missing.")
                return None
            if auth_date > now + 60:
                logger.warning("Mini App auth rejected: auth_date is in the future.")
                return None
            if now - auth_date > 86400:
                logger.warning("Mini App auth rejected: initData is older than 24 hours.")
                return None
            data_check_string = "\n".join(
                f"{key}={value}" for key, value in sorted(fields.items())
            )
            secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
            calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(calculated_hash, received_hash):
                logger.warning("Mini App auth rejected: HMAC signature mismatch (check that Render BOT_TOKEN belongs to this bot).")
                return None
            user = json.loads(fields.get("user", "{}"))
            if not isinstance(user, dict) or not user.get("id"):
                logger.warning("Mini App auth rejected: user field is missing or invalid.")
                return None
            return user
        except (ValueError, TypeError, json.JSONDecodeError):
            logger.warning("Mini App auth rejected: initData could not be parsed.")
            return None

    async def miniapp_options(request):
        origin = request.headers.get("Origin", "").rstrip("/")
        if origin not in allowed_origins:
            return web.Response(status=403, text="Origin not allowed.")
        return miniapp_response({}, origin=origin)

    async def miniapp_order(request):
        origin = request.headers.get("Origin", "").rstrip("/")
        if origin not in allowed_origins:
            return miniapp_response({"success": False, "error": "Origin not allowed."}, 403)
        try:
            payload = await request.json()
        except Exception:
            return miniapp_response({"success": False, "error": "Invalid JSON."}, 400, origin)
        user = validate_telegram_init_data(str(payload.get("init_data", "")))
        if not user:
            return miniapp_response({"success": False, "error": "Telegram verification failed. Reopen the Mini App from the bot."}, 401, origin)

        required = ("name", "phone", "service_id", "service", "area_hours")
        if any(not str(payload.get(key, "")).strip() for key in required):
            return miniapp_response({"success": False, "error": "Please complete all required fields."}, 400, origin)
        if payload.get("service_id") not in SERVICE_IDS:
            return miniapp_response({"success": False, "error": "Unknown service."}, 400, origin)
        name = str(payload["name"]).strip()[:120]
        phone = str(payload["phone"]).strip()[:40]
        digits = re.sub(r"\\D", "", phone)
        if len(digits) < 8:
            return miniapp_response({"success": False, "error": "Invalid phone number."}, 400, origin)

        request_id = str(payload.get("request_id", ""))[:80]
        if not request_id or not re.fullmatch(r"[A-Za-z0-9_-]+", request_id):
            request_id = str(uuid.uuid4())
        language = payload.get("language") if payload.get("language") in ("hy", "ru", "en") else "hy"
        sid = payload["service_id"]
        visible_service = service_name(type("MiniContext", (), {"user_data": {"lang": language}})(), sid)
        # Recalculate the quote on the server. Never trust prices supplied by the browser.
        try:
            quantity = float(payload.get("quantity", 0))
            if not (0 < quantity <= 10000):
                raise ValueError("Invalid quantity")
            addon_values = payload.get("addon_values", {})
            dry_selections = payload.get("dry_selections", {})
            if not isinstance(addon_values, dict) or not isinstance(dry_selections, dict):
                raise ValueError("Invalid selections")

            dry_prices = {
                "armchair": 2500, "sofa_2": 8000, "sofa_3": 10000,
                "sofa_2_armchairs": 10000, "sofa_3_armchairs": 12000,
                "sofa_corner": 15000, "chair_soft": 2000, "chair_wood": 1000,
                "mattress_single": 8000, "mattress_double": 12000, "mattress_kid": 6000,
            }
            addon_prices = {
                "regular": {"bathroom": (3000, "counter"), "windows": (2000, "counter"),
                    "washingMachine": (3000, "checkbox"), "fridge": (3000, "counter"),
                    "balcony": (2000, "counter"), "pets": (2000, "checkbox"),
                    "ironing": (4000, "hours")},
                "deep": {"bathroomExtra": (5000, "counter"), "washingMachine": (3000, "checkbox"),
                    "fridge": (3000, "counter"), "balcony": (3000, "counter"),
                    "cabinets": (10000, "checkbox"), "steam": (5000, "checkbox"),
                    "pets": (4000, "checkbox"), "curtains": (2000, "counter"),
                    "ironing": (4000, "hours")},
                "post": {"cabinets": (10000, "checkbox"), "curtains": (3000, "counter"),
                    "ironing": (4000, "hours"), "balcony": (5000, "counter")},
            }

            sid = payload["service_id"]
            if sid == "regular":
                base = 14000 if quantity <= 40 else quantity * 350
            elif sid == "deep":
                base = 26000 if quantity <= 40 else quantity * 650
            elif sid == "post":
                base = 32000 if quantity <= 40 else quantity * 800
            elif sid == "steam":
                base = 15000 if quantity < 10 else quantity * 1000
            elif sid == "ironing":
                base = quantity * 4000
            elif sid == "dry":
                base = 0
            else:
                raise ValueError("Unknown service")

            extras_total = 0
            extras_lines = []
            if sid == "dry":
                if set(dry_selections) - set(dry_prices):
                    raise ValueError("Unknown dry-cleaning item")
                for item_id, raw_count in dry_selections.items():
                    count = int(raw_count)
                    if count < 0 or count > 100:
                        raise ValueError("Invalid item count")
                    line_total = count * dry_prices[item_id]
                    extras_total += line_total
                    if count:
                        extras_lines.append(f"{item_id}: {count} × {dry_prices[item_id]} AMD")
                if extras_total <= 0:
                    raise ValueError("Choose at least one furniture item")
            elif sid in addon_prices:
                allowed = addon_prices[sid]
                if set(addon_values) - (set(allowed) | {"dryCleaning"}):
                    raise ValueError("Unknown add-on")
                for addon_id, raw_value in addon_values.items():
                    if addon_id == "dryCleaning":
                        if not isinstance(raw_value, bool):
                            raise ValueError("Invalid dry-cleaning selection")
                        continue
                    price, kind = allowed[addon_id]
                    if kind == "checkbox":
                        if not isinstance(raw_value, bool):
                            raise ValueError("Invalid checkbox value")
                        count = 1 if raw_value else 0
                    else:
                        count = int(raw_value)
                        if count < 0 or count > 100:
                            raise ValueError("Invalid add-on quantity")
                    line_total = count * price
                    extras_total += line_total
                    if count:
                        extras_lines.append(f"{addon_id}: {count} × {price} AMD")
                if addon_values.get("dryCleaning") is True:
                    if set(dry_selections) - set(dry_prices):
                        raise ValueError("Unknown dry-cleaning item")
                    for item_id, raw_count in dry_selections.items():
                        count = int(raw_count)
                        if count < 0 or count > 100:
                            raise ValueError("Invalid dry-cleaning quantity")
                        line_total = count * dry_prices[item_id]
                        extras_total += line_total
                        if count:
                            extras_lines.append(f"Dry cleaning {item_id}: {count} × {dry_prices[item_id]} AMD")
            elif addon_values or dry_selections:
                raise ValueError("This service does not accept add-ons")

            estimate = round(base + extras_total)
            area_value = f"{quantity:g} {'hours' if sid == 'ironing' else 'pcs' if sid == 'dry' else 'm²'}"
        except (TypeError, ValueError, OverflowError):
            return miniapp_response({"success": False, "error": "Invalid service quantity or add-on selection. Please review your order."}, 400, origin)

        data = {
            "request_id": request_id,
            "name": name,
            "phone": phone,
            "address": str(payload.get("address", "")).strip()[:500],
            "area": area_value,
            "estimate": estimate,
            "extras": ("; ".join(extras_lines) if extras_lines else "—")[:3000],
            "contact_time": "To be confirmed",
            "notes": (
                (f"Preferred date: {str(payload.get('preferred_date', '')).strip()[:100]}; ")
                if payload.get("preferred_date") else ""
            ) + str(payload.get("notes", "")).strip()[:1800],
        }
        telegram_user = type("MiniAppUser", (), {
            "id": int(user["id"]),
            "username": user.get("username"),
        })()
        sheets_ok, sheets_info = await save_lead_to_google_sheets(
            data, telegram_user, visible_service, language
        )
        if not sheets_ok:
            logger.error("Mini App order %s could not be saved: %s", request_id, sheets_info)
            return miniapp_response({"success": False, "error": "Could not save the request. Please try again or call 041 101 143."}, 502, origin)

        price = money(data["estimate"], type("MiniContext", (), {"user_data": {"lang": language}})())
        username = f"@{user.get('username')}" if user.get("username") else "not set"
        lead = (
            "🆕 Your Clean Home — NEW MINI APP REQUEST\n\n"
            f"👤 Name: {name}\n📞 Phone: {phone}\n"
            f"🧹 Service: {visible_service}\n📐 Area / hours: {data['area']}\n"
            f"💰 Estimated price: {price}\n➕ Extras: {data['extras']}\n"
            f"📍 Address: {data['address'] or '—'}\n"
            f"📅 Preferred date: {data['contact_time']}\n"
            f"📝 Notes: {data['notes'] or '—'}\n"
            f"💬 Telegram: {username}\n🆔 Telegram ID: {user['id']}\n"
            f"📌 Status: {STATUS_LABELS['New']}"
        )
        if OWNER_CHAT_ID:
            try:
                await app.bot.send_message(
                    chat_id=OWNER_CHAT_ID,
                    text=lead,
                    reply_markup=lead_status_keyboard(sheets_info) if sheets_info else None,
                )
            except Exception:
                logger.exception("Mini App order %s saved, but manager notification failed", request_id)
                return miniapp_response({"success": True, "notification": False, "request_id": request_id}, 200, origin)
        else:
            logger.warning("OWNER_CHAT_ID is missing. Mini App order %s was saved.", request_id)
        return miniapp_response({"success": True, "request_id": request_id}, 200, origin)

    async def telegram_webhook(request):
        supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not supplied_secret or supplied_secret != webhook_secret:
            raise web.HTTPUnauthorized(text="Invalid webhook secret.")
        try:
            payload = await request.json()
            telegram_update = Update.de_json(payload, app.bot)
            await app.update_queue.put(telegram_update)
        except Exception:
            logger.exception("Could not process incoming Telegram webhook update.")
            raise web.HTTPBadRequest(text="Invalid Telegram update.")
        return web.Response(text="OK")

    server = web.Application()
    server.router.add_get("/", health)
    server.router.add_get("/health", health)
    server.router.add_post("/telegram", telegram_webhook)
    server.router.add_route("OPTIONS", "/miniapp/order", miniapp_options)
    server.router.add_post("/miniapp/order", miniapp_order)
    runner = web.AppRunner(server)
    await app.initialize()
    await configure_bot_commands(app)
    await app.bot.set_webhook(
        url=f"{base_url}/telegram",
        secret_token=webhook_secret,
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )
    miniapp_url = os.getenv("TELEGRAM_MINI_APP_URL", "https://www.yourcleanhome.org/").strip()
    await app.bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="Open Your Clean Home",
            web_app=WebAppInfo(url=miniapp_url),
        )
    )
    await app.start()
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000")))
    await site.start()
    logger.info("Your Clean Home bot webhook is listening on %s/telegram", base_url)

    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await app.stop()
        await app.bot.delete_webhook()
        await app.shutdown()


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN was not found. Check your environment variables.")
    app = Application.builder().token(BOT_TOKEN).post_init(configure_bot_commands).build()
    conversation = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            LANG: [MessageHandler(filters.TEXT & ~filters.COMMAND, choose_language)],
            MENU: [
                MessageHandler(filters.Regex(r"^(📞 Զանգահարել մեզ|📞 Позвонить нам|📞 Call us)$"), call_us),
                MessageHandler(filters.Regex(r"^(💬 Գրել մենեջերին|💬 Написать менеджеру|💬 Chat with a manager)$"), start_manager_chat),
                MessageHandler(filters.Regex(r"^(🌐 Փոխել լեզուն|🌐 Сменить язык|🌐 Change language)$"), change_language),
                MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_menu),
            ],
            MANAGER_CHAT: [
                MessageHandler(filters.Regex(r"^(🌐 Փոխել լեզուն|🌐 Сменить язык|🌐 Change language)$"), change_language),
                MessageHandler(filters.Regex(r"^(🏠 Գլխավոր մենյու|🏠 Главное меню|🏠 Main menu|Գլխավոր|Главное меню|Main menu)$"), return_to_main_menu),
                MessageHandler(filters.Regex(r"^(📞 Զանգահարել մեզ|📞 Позвонить нам|📞 Call us)$"), call_us),
                MessageHandler(filters.ALL & ~filters.COMMAND, manager_chat_message),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )
    app.add_handler(MessageHandler(filters.User(user_id=int(OWNER_CHAT_ID)) & filters.REPLY & ~filters.COMMAND, manager_reply), group=-1)
    app.add_handler(conversation)

    broadcast_conversation = ConversationHandler(
        entry_points=[CommandHandler("broadcast", broadcast_start)],
        states={
            BROADCAST_HY: [MessageHandler(filters.TEXT & ~filters.COMMAND, broadcast_collect_hy)],
            BROADCAST_RU: [MessageHandler(filters.TEXT & ~filters.COMMAND, broadcast_collect_ru)],
            BROADCAST_EN: [MessageHandler(filters.TEXT & ~filters.COMMAND, broadcast_collect_en)],
            BROADCAST_CONFIRM: [CallbackQueryHandler(broadcast_confirmation, pattern=r"^broadcast:(confirm|cancel)$")],
        },
        fallbacks=[CommandHandler("cancel", broadcast_cancel)],
        allow_reentry=True,
    )
    app.add_handler(broadcast_conversation, group=1)
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("orders", orders_command))
    app.add_handler(CallbackQueryHandler(order_filter_callback, pattern=r"^orderfilter:"))
    app.add_handler(CallbackQueryHandler(update_lead_status, pattern=r"^status:"))
    logger.info("Your Clean Home multilingual Telegram bot is starting.")
    if os.getenv("RENDER_EXTERNAL_URL"):
        asyncio.run(run_webhook(app))
    else:
        app.run_polling()

if __name__ == "__main__":
    main()
