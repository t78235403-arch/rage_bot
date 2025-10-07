import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Конфигурация
BOT_TOKEN = "7501739104:AAHFxRFlArnaMkMGqiqbRZam3YwSXK-SHnw"
CHANNEL_USERNAME = "@anonimka_rage"
BOT_USERNAME = "@predloshka_ragebot"  # Юзернейм бота для подписи
ADMIN_IDS = [8144110555,7099624458]  # Добавьте сюда ID администраторов

# Хранилище для сообщений ожидающих модерации
pending_messages = {}

# Команда /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"Привет, {user.first_name}! Отправь сообщение, фото или видео которое хочешь отправить в анонимку"
    )

# Обработка текстовых сообщений
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await process_message(update, context, 'text', update.message.text)

# Обработка фото
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo = update.message.photo[-1]  # Берем самое качественное фото
    caption = update.message.caption or ""
    await process_message(update, context, 'photo', photo.file_id, caption)

# Обработка видео
async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    video = update.message.video
    caption = update.message.caption or ""
    await process_message(update, context, 'video', video.file_id, caption)

# Основная функция обработки сообщений
async def process_message(update: Update, context: ContextTypes.DEFAULT_TYPE, message_type, content, caption=None):
    user = update.effective_user
    
    # Сохраняем всю информацию о сообщении
    original_message = update.message
    
    # Создаем уникальный ID для сообщения
    message_id = len(pending_messages) + 1
    pending_messages[message_id] = {
        'type': message_type,
        'content': content,
        'caption': caption,
        'user_id': user.id,
        'username': user.username or user.first_name,
        'processed': False,
        'original_message': original_message  # Сохраняем всё сообщение
    }
    
    # Создаем кнопки для модерации
    keyboard = [
        [
            InlineKeyboardButton("✅ Одобрить", callback_data=f"approve_{message_id}"),
            InlineKeyboardButton("❌ Отказ", callback_data=f"reject_{message_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Формируем текст для администратора
    admin_text = "📨 Новое сообщение для модерации:\n\n"
    
    if caption:
        admin_text += f"Текст: {caption}\n\n"
    
    admin_text += f"От: {user.first_name} (@{user.username or 'нет'})"
    
    # Отправляем всем администраторам
    for admin_id in ADMIN_IDS:
        try:
            if message_type == 'text':
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=f"Текст: {content}\n\n{admin_text}",
                    reply_markup=reply_markup
                )
            elif message_type == 'photo':
                await context.bot.send_photo(
                    chat_id=admin_id,
                    photo=content,
                    caption=admin_text,
                    reply_markup=reply_markup
                )
            elif message_type == 'video':
                await context.bot.send_video(
                    chat_id=admin_id,
                    video=content,
                    caption=admin_text,
                    reply_markup=reply_markup
                )
        except Exception as e:
            logging.error(f"Не удалось отправить сообщение администратору {admin_id}: {e}")
    
    # Уведомляем пользователя
    await update.message.reply_text("✅ Ваше сообщение отправлено на модерацию!")

# Функция для добавления подписи бота
def add_bot_signature(text, caption=None):
    """Добавляет подпись бота в конец текста"""
    signature = f"\n\n{BOT_USERNAME}"
    
    if caption:
        # Если есть подпись, добавляем к ней
        return caption + signature
    elif text:
        # Если это текстовое сообщение, добавляем к тексту
        return text + signature
    else:
        # Если нет ни текста ни подписи, возвращаем только подпись
        return signature.strip()

# Функция для обновления сообщения с учетом типа
async def update_admin_message(query, new_text, message_type):
    """Универсальная функция для обновления сообщения администратора"""
    empty_keyboard = InlineKeyboardMarkup([])
    
    try:
        if message_type == 'text':
            await query.edit_message_text(
                text=new_text,
                reply_markup=empty_keyboard
            )
        else:
            await query.edit_message_caption(
                caption=new_text,
                reply_markup=empty_keyboard
            )
    except Exception as e:
        logging.error(f"Ошибка при обновлении сообщения: {e}")
        # Если не удалось обновить, просто отвечаем на callback
        await query.answer(new_text, show_alert=True)

# Обработка нажатий на кнопки
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    message_id = int(data.split('_')[1])
    
    # Проверяем существует ли сообщение и не было ли оно уже обработано
    if message_id not in pending_messages:
        # Определяем тип сообщения для правильного обновления
        if query.message.text:
            message_type = 'text'
        else:
            message_type = 'media'
        
        await update_admin_message(
            query, 
            "❌ Сообщение не найдено или уже обработано", 
            message_type
        )
        return
    
    message_data = pending_messages[message_id]
    
    # Проверяем не было ли сообщение уже обработано
    if message_data.get('processed', False):
        await query.answer("Это сообщение уже было обработано!", show_alert=True)
        return
    
    if data.startswith('approve'):
        # Одобрение сообщения
        try:
            # Помечаем как обработанное ДО публикации
            pending_messages[message_id]['processed'] = True
            
            # Добавляем подпись бота к контенту
            final_text = add_bot_signature(message_data['content'], message_data['caption'])
            
            # Публикуем сообщение в канал с подписью бота
            if message_data['type'] == 'text':
                await context.bot.send_message(
                    chat_id=CHANNEL_USERNAME,
                    text=final_text
                )
            elif message_data['type'] == 'photo':
                await context.bot.send_photo(
                    chat_id=CHANNEL_USERNAME,
                    photo=message_data['content'],
                    caption=final_text
                )
            elif message_data['type'] == 'video':
                await context.bot.send_video(
                    chat_id=CHANNEL_USERNAME,
                    video=message_data['content'],
                    caption=final_text
                )
            
            # Уведомляем пользователя
            try:
                await context.bot.send_message(
                    chat_id=message_data['user_id'],
                    text="✅ Ваше сообщение было одобрено и опубликовано в канале!"
                )
            except Exception as e:
                logging.error(f"Не удалось уведомить пользователя: {e}")
            
            # Обновляем сообщение у администратора - убираем кнопки
            success_text = "✅ Сообщение одобрено и опубликовано в канале!"
            if message_data['caption']:
                success_text += f"\n\nТекст: {message_data['caption']}"
            
            await update_admin_message(
                query, 
                success_text, 
                message_data['type']
            )
            
        except Exception as e:
            logging.error(f"Ошибка при публикации в канал: {e}")
            # В случае ошибки возвращаем флаг обратно
            pending_messages[message_id]['processed'] = False
            error_text = f"❌ Ошибка при публикации в канал: {e}"
            await update_admin_message(query, error_text, message_data['type'])
        
        # Удаляем сообщение из ожидания только если публикация успешна
        if pending_messages.get(message_id, {}).get('processed', False):
            del pending_messages[message_id]
    
    elif data.startswith('reject'):
        # Отказ в публикации
        # Помечаем как обработанное
        pending_messages[message_id]['processed'] = True
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=message_data['user_id'],
                text="❌ Ваше сообщение не было одобрено для публикации"
            )
        except Exception as e:
            logging.error(f"Не удалось уведомить пользователя: {e}")
        
        # Обновляем сообщение у администратора - убираем кнопки
        reject_text = "❌ Сообщение отклонено"
        if message_data['caption']:
            reject_text += f"\n\nТекст: {message_data['caption']}"
        
        await update_admin_message(
            query, 
            reject_text, 
            message_data['type']
        )
        
        # Удаляем сообщение из ожидания
        del pending_messages[message_id]

# Обработка неподдерживаемых типов сообщений
async def unsupported_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Поддерживаются только текст, фото и видео сообщения")

# Основная функция
def main():
    # Создаем приложение
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Добавляем обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(MessageHandler(filters.VIDEO, handle_video))
    application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, unsupported_message))
    application.add_handler(CallbackQueryHandler(button_handler))
    
    # Запускаем бота
    print("Бот запущен...")
    application.run_polling()

if __name__ == '__main__':
    main()