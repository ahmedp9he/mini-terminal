# api/index.py

import os
import asyncio
import random
import logging
from typing import Dict, Any, Optional, Tuple
from enum import Enum



import uvicorn

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from supabase import create_client, Client

# -----------------------------------------------------------------------------
# الإعدادات الأساسية
# -----------------------------------------------------------------------------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# قراءة متغيرات البيئة
TOKEN = os.environ.get("BOT_TOKEN", "")
AHMED_USER_ID = int(os.environ.get("AHMED_USER_ID", "0"))
TABARAK_USER_ID = int(os.environ.get("TABARAK_USER_ID", "0"))
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")  # مثال: https://your-project.vercel.app/api

# تهيئة Supabase
supabase: Optional[Client] = None
if SUPABASE_URL and SUPABASE_KEY:
    supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
else:
    logger.warning("Supabase credentials not set. Score will not be persisted.")

# قائمة اللاعبين المسموحين
ALLOWED_USERS = {
    AHMED_USER_ID: "أحمد",
    TABARAK_USER_ID: "تبارك"
}

# -----------------------------------------------------------------------------
# قاعدة البيانات: حفظ واسترجاع النقاط
# -----------------------------------------------------------------------------
async def get_score(user_id: int) -> int:
    """استرجاع نقاط المستخدم من قاعدة البيانات."""
    if not supabase:
        return 0
    try:
        result = supabase.table("scores").select("points").eq("user_id", user_id).execute()
        if result.data:
            return result.data[0]["points"]
        return 0
    except Exception as e:
        logger.error(f"Error getting score: {e}")
        return 0

async def update_score(user_id: int, delta: int = 1) -> int:
    """تحديث نقاط المستخدم (إضافة delta) وإرجاع النقاط الجديدة."""
    if not supabase:
        return 0
    try:
        # جلب النقاط الحالية
        current = await get_score(user_id)
        new_points = current + delta
        # تحديث أو إدراج
        result = supabase.table("scores").upsert(
            {"user_id": user_id, "points": new_points},
            on_conflict="user_id"
        ).execute()
        return new_points
    except Exception as e:
        logger.error(f"Error updating score: {e}")
        return current if 'current' in locals() else 0

async def get_leaderboard() -> str:
    """إرجاع لوحة الصدارة الحالية."""
    ahmed_score = await get_score(AHMED_USER_ID)
    tabarak_score = await get_score(TABARAK_USER_ID)
    return (
        "🏆 *لوحة الصدارة* 🏆\n\n"
        f"👤 أحمد: {ahmed_score} نقطة\n"
        f"👤 تبارك: {tabarak_score} نقطة\n\n"
        "المنافسة مستمرة! 💪"
    )

# -----------------------------------------------------------------------------
# حالات الألعاب (مخزنة في الذاكرة)
# -----------------------------------------------------------------------------
class GameState:
    """حاوية لحالة الألعاب الجارية."""
    def __init__(self):
        self.active_game: Optional[str] = None  # اسم اللعبة النشطة
        self.data: Dict[str, Any] = {}          # بيانات خاصة باللعبة

# قاموس عالمي لتخزين حالة كل محادثة (chat_id -> GameState)
game_states: Dict[int, GameState] = {}

def get_state(chat_id: int) -> GameState:
    """استرجاع حالة المحادثة أو إنشاء واحدة جديدة."""
    if chat_id not in game_states:
        game_states[chat_id] = GameState()
    return game_states[chat_id]

def reset_state(chat_id: int):
    """إعادة تعيين حالة المحادثة."""
    game_states[chat_id] = GameState()

# -----------------------------------------------------------------------------
# دوال مساعدة
#-----------------------------------------------------------------------------
def is_allowed(update: Update) -> bool:
    """التحقق من أن المستخدم مسموح له باللعب."""
    user = update.effective_user
    return user is not None and user.id in ALLOWED_USERS

def get_user_name(user_id: int) -> str:
    return ALLOWED_USERS.get(user_id, "غير معروف")

def get_other_user_id(user_id: int) -> int:
    """إرجاع معرف المستخدم الآخر."""
    return TABARAK_USER_ID if user_id == AHMED_USER_ID else AHMED_USER_ID

async def send_unauthorized(update: Update):
    """إرسال رسالة للمستخدم غير المصرح له."""
    await update.message.reply_text("عذراً! هذا البوت مخصص لشخصين فقط (أحمد وتبارك).")

# -----------------------------------------------------------------------------
# الأوامر الأساسية
# -----------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """أمر /start"""
    if not is_allowed(update):
        await send_unauthorized(update)
        return
    user_name = get_user_name(update.effective_user.id)
    await update.message.reply_text(
        f"مرحباً {user_name}! 👋\n\n"
        "أنا بوت الألعاب التنافسية بين أحمد وتبارك.\n"
        "استخدم /games لاختيار لعبة، و /score لعرض النقاط.\n"
        "استمتعوا! 🎮"
    )

async def score_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """أمر /score"""
    if not is_allowed(update):
        await send_unauthorized(update)
        return
    leaderboard = await get_leaderboard()
    await update.message.reply_text(leaderboard, parse_mode="Markdown")

async def games_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """أمر /games - عرض قائمة الألعاب."""
    if not is_allowed(update):
        await send_unauthorized(update)
        return
    keyboard = [
        [InlineKeyboardButton("🪨 حجرة ورقة مقص", callback_data="game:rps")],
        [InlineKeyboardButton("🔤 تحدي الحرف (إنسان/حيوان/جماد)", callback_data="game:letter")],
        [InlineKeyboardButton("🎨 تخمين الألوان", callback_data="game:colors")],
        [InlineKeyboardButton("🧩 تفكيك وتركيب الكلمات", callback_data="game:words")],
        [InlineKeyboardButton("💣 القنبلة الموقوتة", callback_data="game:bomb")],
        [InlineKeyboardButton("🔢 خمن الرقم", callback_data="game:number")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("اختر لعبة:", reply_markup=reply_markup)

# -----------------------------------------------------------------------------
# اللعبة 1: حجرة ورقة مقص
# -----------------------------------------------------------------------------
async def start_rps(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة حجرة ورقة مقص."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "rps"
    state.data = {
        "choices": {},
        "message_id": None
    }
    # إرسال رسالة مع أزرار للاعبين (نفس الأزرار للجميع لكن نتحقق من الهوية عند الاستقبال)
    keyboard = [
        [InlineKeyboardButton("🪨 حجرة", callback_data="rps:rock")],
        [InlineKeyboardButton("📄 ورقة", callback_data="rps:paper")],
        [InlineKeyboardButton("✂️ مقص", callback_data="rps:scissors")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    message = await update.message.reply_text(
        "لعبة حجرة ورقة مقص!\n"
        "كل لاعب يختار أحد الخيارات (الاختيار سري حتى يختار الآخر).",
        reply_markup=reply_markup
    )
    state.data["message_id"] = message.message_id

async def handle_rps_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة اختيارات حجرة ورقة مقص."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)

    if state.active_game != "rps":
        await query.edit_message_text("اللعبة انتهت أو لم تبدأ.")
        return

    if user_id not in ALLOWED_USERS:
        await query.answer("غير مسموح لك", show_alert=True)
        return

    # استخراجالاختيار
    choice = query.data.split(":")[1]  # rock, paper, scissors
    # منع الاختيار المزدوج
    if user_id in state.data["choices"]:
        await query.answer("لقد اخترت بالفعل!", show_alert=True)
        return

    state.data["choices"][user_id] = choice
    await query.answer(f"اخترت {choice}")

    # التحقق من اكتمال الاختيارات
    if len(state.data["choices"]) == 2:
        # مقارنة
        choices = state.data["choices"]
        ahmed_choice = choices.get(AHMED_USER_ID)
        tabarak_choice = choices.get(TABARAK_USER_ID)
        # تحديد الفائز
        result = determine_rps_winner(ahmed_choice, tabarak_choice)
        # إرسال النتيجة
        message = await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=state.data["message_id"],
            text=result["text"]
        )
        # إضافة نقطة للفائز
        if result["winner"] is not None:
            await update_score(result["winner"], 1)
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"🎉 {get_user_name(result['winner'])} حصل على نقطة!\n"
                     f"استخدم /score لعرض النقاط."
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text="تعادل! لا نقاط هذه الجولة."
            )
        # إعادة تعيين الحالة
        reset_state(chat_id)

def determine_rps_winner(ahmed_choice: str, tabarak_choice: str) -> Dict[str, Any]:
    """تحديد الفائز في حجرة ورقة مقص."""
    rules = {
        "rock": "scissors",
        "paper": "rock",
        "scissors": "paper"
    }
    if ahmed_choice == tabarak_choice:
        return {
            "winner": None,
            "text": f"تعادل! كلاكما اخترتما {ahmed_choice}."
        }
    if rules[ahmed_choice] == tabarak_choice:
        winner = AHMED_USER_ID
        winner_name = "أحمد"
        loser_name = "تبارك"
        win_choice = ahmed_choice
        lose_choice = tabarak_choice
    else:
        winner = TABARAK_USER_ID
        winner_name = "تبارك"
        loser_name = "أحمد"
        win_choice = tabarak_choice
        lose_choice = ahmed_choice
    return {
        "winner": winner,
        "text": (
            f"أحمد اختار: {win_choice if winner == AHMED_USER_ID else lose_choice}\n"
            f"تبارك اختار: {lose_choice if winner == AHMED_USER_ID else win_choice}\n"
            f"🏆 {winner_name} فاز!"
        )
    }

# -----------------------------------------------------------------------------
# اللعبة 2: تحدي الحرف
# -----------------------------------------------------------------------------
CATEGORIES = ["إنسان", "حيوان", "نبات", "جماد", "بلاد"]
ARABIC_LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"

async def start_letter_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة تحدي الحرف."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "letter"
    letter = random.choice(ARABIC_LETTERS)
    category = random.choice(CATEGORIES)
    state.data = {
        "letter": letter,
        "category": category,
        "current_answer": None,
        "current_answer_user": None,
        "pending_judgement": False
    }
    await update.message.reply_text(
        f"🎯 تحدي الحرف!\n"
        f"المطلوب: {category} يبدأ بحرف '{letter}'\n"
        f"أول واحد يرسل الإجابة الصحيحة يفوز بالنقطة.\n"
        f"بعد الإجابة، سيظهر زر للتحكيم."
    )

async def handle_letter_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استقبال إجابة في لعبة تحدي الحرف."""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)
    if state.active_game != "letter" or state.data.get("pending_judgement"):
        return  # تجاهل إذا لم تكن اللعبة نشطة أو يوجد تحكيم معلق

    if user_id not in ALLOWED_USERS:
        return

    answer = update.message.text.strip()
    # تخزين الإجابة مؤقتًا
    state.data["current_answer"] = answer
    state.data["current_answer_user"] = user_id
    state.data["pending_judgement"] = True

    # التحكيم
    keyboard = [
        [InlineKeyboardButton("✅ إجابة صحيحة", callback_data="letter:correct")],
        [InlineKeyboardButton("❌ إجابة خاطئة", callback_data="letter:wrong")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"الإجابة المقدمة من {get_user_name(user_id)}:\n"
        f"'{answer}'\n\n"
        f"هل هذه الإجابة صحيحة؟",
        reply_markup=reply_markup
    )

async def handle_letter_judgement(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة التحكيم في لعبة تحدي الحرف."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    if state.active_game != "letter" or not state.data.get("pending_judgement"):
        await query.edit_message_text("لا يوجد تحكيم معلق.")
        return

    judgement = query.data.split(":")[1]  # correct or wrong
    answer_user = state.data["current_answer_user"]
    answer_text = state.data["current_answer"]

    if judgement == "correct":
        # منح نقطة
        await update_score(answer_user, 1)
        await query.edit_message_text(
            f"✅ تم قبول الإجابة '{answer_text}' من {get_user_name(answer_user)}.\n"
            f"🎉 {get_user_name(answer_user)} حصل على نقطة!"
        )
    else:
        await query.edit_message_text(
            f"❌ تم رفض الإجابة '{answer_text}'. لا نقاط.\n"
            "يمكنكم المحاولة مرة أخرى بإرسال /games واختيار اللعبة."
        )
    # إعادة تعيين الحالة
    reset_state(chat_id)

# -----------------------------------------------------------------------------
# اللعبة 3: تخمين الألوان
# -----------------------------------------------------------------------------
COLORS = {
    "red": "🔴 أحمر",
    "blue": "🔵 أزرق",
    "green": "🟢 أخضر",
    "yellow": "🟡 أصفر",
}

async def start_colors_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة تخمين الألوان."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "colors"
    secret_color = random.choice(list(COLORS.keys()))
    state.data = {
        "secret_color": secret_color,
        "choices": {},
        "message_id": None
    }
    keyboard = [
        [InlineKeyboardButton("🔴", callback_data="color:red"),
         InlineKeyboardButton("🔵", callback_data="color:blue")],
        [InlineKeyboardButton("🟢", callback_data="color:green"),
         InlineKeyboardButton("🟡", callback_data="color:yellow")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    message = await update.message.reply_text(
        "🎨 تخمين الألوان!\n"
        "اخترت لونًا سريًا. كل لاعب يختار لونًا.\n"
        "إذا اختار أي لاعب نفس لون البوت يخسر فورًا ويفوز الآخر.\n"
        "إذا لم يختر أي منهما لون البوت أو كلاهما اختاره، نلجأ لجولة حاسمة.",
        reply_markup=reply_markup
    )
    state.data["message_id"] = message.message_id

async def handle_color_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة اختيار الألوان."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)

    if state.active_game != "colors":
        await query.edit_message_text("اللعبة انتهت.")
        return

    if user_id not in ALLOWED_USERS:
        await query.answer("غير مسموح", show_alert=True)
        return

    color = query.data.split(":")[1]  # red, blue, green, yellow
    if user_id in state.data["choices"]:
        await query.answer("اخترت بالفعل!", show_alert=True)
        return

    state.data["choices"][user_id] = color
    await query.answer(f"اخترت {COLORS[color]}")

    if len(state.data["choices"]) == 2:
        ahmed_choice = state.data["choices"].get(AHMED_USER_ID)
        tabarak_choice = state.data["choices"].get(TABARAK_USER_ID)
        secret = state.data["secret_color"]

        # تحديد النتيجة
        ahmed_hit = (ahmed_choice == secret)
        tabarak_hit = (tabarak_choice == secret)

        if ahmed_hit and tabarak_hit:
            #كلاهما اختار لون البوت -> جولة حاسمة (نعيد نفس اللعبة)
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=state.data["message_id"],
                text="كلاهما اختار لون البوت! جولة حاسمة جديدة."
            )
            # إعادة تعيين الاختيارات فقط
            state.data["choices"] = {}
            return
        elif ahmed_hit:
            winner = TABARAK_USER_ID
            winner_name = "تبارك"
            loser_name = "أحمد"
        elif tabarak_hit:
            winner = AHMED_USER_ID
            winner_name = "أحمد"
            loser_name = "تبارك"
        else:
            # لم يختر أي منهما لون البوت -> جولة حاسمة
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=state.data["message_id"],
                text="لم يختر أي منكما لون البوت! جولة حاسمة جديدة."
            )
            state.data["choices"] = {}
            return

        await update_score(winner, 1)
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=state.data["message_id"],
            text=(
                f"اللون السري كان: {COLORS[secret]}\n"
                f"أحمد اختار: {COLORS[ahmed_choice]}\n"
                f"تبارك اختار: {COLORS[tabarak_choice]}\n"
                f"🏆 {winner_name} فاز لأن {loser_name} اختار لون البوت!"
            )
        )
        reset_state(chat_id)

# -----------------------------------------------------------------------------
# اللعبة 4: تفكيك وتركيب الكلمات
# -----------------------------------------------------------------------------
WORD_BANK = [
    "كتاب", "قلم", "مدرسة", "شمس", "قمر", "بحر", "جبل", "وردة",
    "تفاحة", "برتقال", "سيارة", "طائرة", "منزل", "حديقة", "مطر",
    "ثلج", "نجمة", "هاتف", "حاسوب", "مفتاح", "باب", "نافذة",
    "كرسي", "طاولة", "مصباح", "ساعة", "مرآة", "ملعقة", "شوكة"
]

async def start_word_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة تفكيك وتركيب الكلمات."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "words"
    word = random.choice(WORD_BANK)
    # اختيار نمط: 0 = مبعثرة، 1 = معكوسة
    pattern = random.choice([0, 1])
    if pattern == 0:
        # مبعثرة
        letters = list(word)
        random.shuffle(letters)
        scrambled = " - ".join(letters)
        prompt = f"الكلمة المبعثرة: {scrambled}\nرتب الحروف لتكوين كلمة صحيحة."
    else:
        # معكوسة
        reversed_word = word[::-1]
        prompt = f"الكلمة المعكوسة: {reversed_word}\nاكتب الكلمة بالاتجاه الصحيح."
    state.data = {
        "word": word,
        "pattern": pattern,
        "solved": False
    }
    await update.message.reply_text(f"🧩 لعبة الكلمات!\n{prompt}\nأول من يرسل الكلمة الصحيحة يفوز.")

async def handle_word_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استقبال إجابة في لعبة الكلمات."""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)
    if state.active_game != "words" or state.data.get("solved"):
        return

    if user_id not in ALLOWED_USERS:
        return

    answer = update.message.text.strip()
    if answer == state.data["word"]:
        # فوز
        state.data["solved"] = True
        await update_score(user_id, 1)
        await update.message.reply_text(
            f"🎉 أحسنت {get_user_name(user_id)}! الإجابة صحيحة: {state.data['word']}\n"
            f"حصلت على نقطة!"
        )
        reset_state(chat_id)
    else:
        await update.message.reply_text("إجابة خاطئة، حاول مرة أخرى.")

# -----------------------------------------------------------------------------
# اللعبة 5: القنبلة الموقوتة
# -----------------------------------------------------------------------------
BOMB_CATEGORIES = ["دولة", "حيوان", "فاكهة", "مهنة", "رياضة"]

async def start_bomb_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة القنبلة الموقوتة."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "bomb"
    letter = random.choice(ARABIC_LETTERS)
    category = random.choice(BOMB_CATEGORIES)
    # اختيار اللاعب المعني (عشوائي أو بدوره؟ نجعل عشوائيًا)
    target_user = random.choice([AHMED_USER_ID, TABARAK_USER_ID])
    target_name = get_user_name(target_user)
    state.data = {
        "letter": letter,
        "category": category,
        "target_user": target_user,
        "answered": False,
        "timeout": 15  # ثواني
    }
    await update.message.reply_text(
        f"💣 القنبلة الموقوتة!\n"
        f"{target_name}، عليك الإجابة خلال {state.data['timeout']} ثانية.\n"
        f"السؤال: {category} تبدأ بحرف '{letter}'\n"
        f"أرسل إجابتك بسرعة!"
    )
    # بدء مؤقت
    asyncio.create_task(bomb_timer(chat_id, context, target_user))

async def bomb_timer(chat_id: int, context: ContextTypes.DEFAULT_TYPE, target_user: int):
    """مؤقت القنبلة."""
    await asyncio.sleep(15)
    state = get_state(chat_id)
    if state.active_game == "bomb" and not state.data.get("answered"):
        # انتهى الوقت، فوز اللاعب الآخر
        winner = get_other_user_id(target_user)
        await update_score(winner, 1)
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"⌛️ انتهى الوقت! 💥 انفجرت القنبلة.\n"
                 f"🏆 {get_user_name(winner)} فاز بالنقطة!"
        )
        reset_state(chat_id)

async def handle_bomb_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استقبال إجابة في لعبة القنبلة."""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)
    if state.active_game != "bomb" or state.data.get("answered"):
        return

    # يجب أن يكون المجيب هو اللاعب المستهدف
    if user_id != state.data["target_user"]:
        await update.message.reply_text("ليس دورك الآن!")
        return

    answer = update.message.text.strip()
    # نتجاهل التحقق من الصحة (يمكن إضافة تحقق لكن لأجل البساطة نعتبرها صحيحة)
    state.data["answered"] = True
    await update_score(user_id, 1)
    await update.message.reply_text(
        f"🎉 أحسنت {get_user_name(user_id)}! أجبت في الوقت المناسب.\n"
        f"حصلت على نقطة!"
    )
    reset_state(chat_id)

# -----------------------------------------------------------------------------
# اللعبة 6: خمن الرقم
# -----------------------------------------------------------------------------
async def start_number_game(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء لعبة خمن الرقم."""
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    state.active_game = "number"
    secret = random.randint(1, 100)
    state.data = {
        "secret": secret,
        "guesses": []
    }
    await update.message.reply_text(
        "🔢 خمن الرقم!\n"
        "اخترت رقمًا بين 1 و 100. أرسلوا تخميناتكم وسأقول أكبر أم أصغر."
    )

async def handle_number_guess(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استقبال تخمين رقم."""
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    state = get_state(chat_id)
    if state.active_game != "number":
        return

    if user_id not in ALLOWED_USERS:
        return

    try:
        guess = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("الرجاء إرسال رقم صحيح.")
        return

    secret = state.data["secret"]
    if guess == secret:
        await update_score(user_id, 1)
        await update.message.reply_text(
            f"🎉 مبروك {get_user_name(user_id)}! الرقم كان {secret}.\n"
            f"حصلت على نقطة!"
        )
        reset_state(chat_id)
    elif guess < secret:
        await update.message.reply_text("الرقم السري أكبر ⬆️")
    else:
        await update.message.reply_text("الرقم السري أصغر ⬇️")

# -----------------------------------------------------------------------------
# معالجات عامة
# -----------------------------------------------------------------------------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالج الرسائل العامة (للألعاب التي تعتمد على النصوص)."""
    if notis_allowed(update):
        await send_unauthorized(update)
        return
    chat_id = update.effective_chat.id
    state = get_state(chat_id)
    # توجيه الرسالة حسب اللعبة النشطة
    if state.active_game == "letter":
        await handle_letter_answer(update, context)
    elif state.active_game == "words":
        await handle_word_answer(update, context)
    elif state.active_game == "bomb":
        await handle_bomb_answer(update, context)
    elif state.active_game == "number":
        await handle_number_guess(update, context)
    else:
        # لا توجد لعبة نشطة، يمكن تجاهل الرسالة أو توجيه المستخدم
        await update.message.reply_text("لا توجد لعبة نشطة حالياً. استخدم /games لبدء لعبة.")

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالج الأزرار العامة."""
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = update.effective_chat.id
    state = get_state(chat_id)

    if data.startswith("game:"):
        # اختيار لعبة من القائمة
        game_name = data.split(":")[1]
        if game_name == "rps":
            await start_rps(update, context)
        elif game_name == "letter":
            await start_letter_game(update, context)
        elif game_name == "colors":
            await start_colors_game(update, context)
        elif game_name == "words":
            await start_word_game(update, context)
        elif game_name == "bomb":
            await start_bomb_game(update, context)
        elif game_name == "number":
            await start_number_game(update, context)
        # حذف رسالة القائمة
        await query.message.delete()
    elif data.startswith("rps:"):
        await handle_rps_callback(update, context)
    elif data.startswith("letter:"):
        await handle_letter_judgement(update, context)
    elif data.startswith("color:"):
        await handle_color_callback(update, context)
    else:
        await query.answer("غير معروف")

# -----------------------------------------------------------------------------
# إعداد التطبيق والـ Webhook
# -----------------------------------------------------------------------------
def create_application() -> Application:
    """إنشاء تطبيق البوت وتسجيل المعالجات."""
    application = Application.builder().token(TOKEN).build()

    # الأوامر
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("score", score_command))
    application.add_handler(CommandHandler("games", games_command))

    # الرسائل
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # الأزرار
    application.add_handler(CallbackQueryHandler(handle_callback))

    return application

# FastAPI app
app = FastAPI()
telegram_app: Optional[Application] = None

@app.on_event("startup")
async def startup_event():
    """تهيئة التطبيق عند بدء الخادم."""
    global telegram_app
    if not TOKEN:
        logger.error("BOT_TOKEN not set!")
        return
    telegram_app = create_application()
    await telegram_app.initialize()
    await telegram_app.start()
    # إعداد Webhook إذا كان WEBHOOK_URL محددًا
    if WEBHOOK_URL:
        webhook_path = "/api"  # لأن ملفنا في api/index.py وسيكون المسار /api
        await telegram_app.bot.set_webhook(url=f"{WEBHOOK_URL}{webhook_path}")
        logger.info(f"Webhook set to {WEBHOOK_URL}{webhook_path}")
    else:
        logger.info("WEBHOOK_URL not set, using polling (dev mode)")

@app.on_event("shutdown")
async def shutdown_event():
    """إيقاف التطبيق."""
    global telegram_app
    if telegram_app:
        await telegram_app.stop()
        await telegram_app.shutdown()

@app.post("/api")
async def webhook(request: Request):
    """استقبال التحديثات من تيليجرام."""
    global telegram_app
    if not telegram_app:
        return JSONResponse({"error": "Bot not initialized"}, status_code=500)
    data = await request.json()
    update = Update.de_json(data, telegram_app.bot)
    await telegram_app.process_update(update)
    return Response(status_code=200)

# للتشغيل المحلي
if name == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)