import telebot
from telebot import types
import psycopg2
from psycopg2 import Error
from datetime import datetime, timedelta
import os
from functools import wraps
import re
from dotenv import load_dotenv


load_dotenv()


BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_URI = os.environ.get("DB_URI")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")  
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")  

bot = telebot.TeleBot(BOT_TOKEN)

# دیکشنری برای ذخیره وضعیت لاگین کاربران و داده‌های موقت
user_sessions = {}

def check_login(chat_id):
    """بررسی آیا کاربر لاگین کرده است"""
    return user_sessions.get(chat_id, False)

def login_required(func):
    """دکوراتور برای بررسی لاگین"""
    @wraps(func)
    def wrapper(message, *args, **kwargs):
        if not check_login(message.chat.id):
            bot.send_message(message.chat.id, "لطفاً ابتدا وارد سیستم شوید.")
            ask_for_username(message)
            return
        return func(message, *args, **kwargs)
    return wrapper

def get_db_connection():
    try:
        connection = psycopg2.connect(DB_URI)
        return connection
    except Error as e:
        print(f"خطا در اتصال به پایگاه داده: {e}")
        return None

def create_tables():
    conn = get_db_connection()
    if conn is None:
        return
    try:
        cur = conn.cursor()
        
        cur.execute("""
            CREATE TABLE IF NOT EXISTS classes (
                class_id SERIAL PRIMARY KEY,
                capacity INT NOT NULL CHECK (capacity > 0),
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                class_time VARCHAR(50) NOT NULL,
                class_days VARCHAR(50) NOT NULL,
                CONSTRAINT valid_dates CHECK (end_date >= start_date),
                CONSTRAINT valid_capacity CHECK (capacity <= 100)
            );
        """)
        
        cur.execute("""
            CREATE TABLE IF NOT EXISTS students (
                membership_id SERIAL PRIMARY KEY,
                first_name VARCHAR(50) NOT NULL,
                last_name VARCHAR(50) NOT NULL,
                national_id VARCHAR(10) UNIQUE NOT NULL,
                birth_date DATE NOT NULL,
                phone_number VARCHAR(15) UNIQUE NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                province VARCHAR(50) NOT NULL,
                city VARCHAR(50) NOT NULL,
                street VARCHAR(100) NOT NULL,
                plaque VARCHAR(20) NOT NULL,
                CONSTRAINT valid_email CHECK (email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'),
                CONSTRAINT valid_phone CHECK (phone_number ~ '^09[0-9]{9}$'),
                CONSTRAINT age_check CHECK (EXTRACT(YEAR FROM AGE(birth_date)) >= 5)
            );
        """)
        
        cur.execute("""
            CREATE TABLE IF NOT EXISTS registrations (
                registration_id SERIAL PRIMARY KEY,
                registration_date DATE NOT NULL DEFAULT CURRENT_DATE,
                membership_id INT NOT NULL,
                class_id INT NOT NULL,
                FOREIGN KEY (membership_id) 
                    REFERENCES students(membership_id)
                    ON DELETE CASCADE
                    ON UPDATE CASCADE,
                FOREIGN KEY (class_id) 
                    REFERENCES classes(class_id)
                    ON DELETE CASCADE,
                CONSTRAINT valid_registration_date CHECK (registration_date <= CURRENT_DATE),
                UNIQUE(membership_id, class_id)
            );
        """)
        
        conn.commit()
        print("جداول با موفقیت ایجاد یا بررسی شدند.")
        cur.close()
    except Error as e:
        print(f"خطا در ایجاد جداول: {e}")
    finally:
        if conn:
            conn.close()

def login_menu():
    """منوی لاگین"""
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    btn = types.KeyboardButton('ورود به سیستم')
    markup.add(btn)
    return markup

def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton('نمایش کلاس‌ها')
    btn2 = types.KeyboardButton('نمایش دانش‌آموزان')
    btn3 = types.KeyboardButton('اضافه کردن کلاس')
    btn4 = types.KeyboardButton('ثبت نام دانش‌آموز')
    btn5 = types.KeyboardButton('ثبت‌نام در کلاس')
    btn6 = types.KeyboardButton('لغو ثبت‌نام')
    btn7 = types.KeyboardButton('جستجوی کلاس')
    btn8 = types.KeyboardButton('جستجوی دانش‌آموز')
    btn9 = types.KeyboardButton('نمایش کلاس‌های دانش‌آموز')
    btn10 = types.KeyboardButton('نمایش دانش‌آموزان کلاس')
    btn11 = types.KeyboardButton('خروج از سیستم')
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6, btn7, btn8, btn9, btn10, btn11)
    return markup

def search_class_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton('جستجوی کلاس براساس روز')
    btn2 = types.KeyboardButton('جستجوی کلاس براساس تاریخ')
    btn3 = types.KeyboardButton('بازگشت به منوی اصلی')
    markup.add(btn1, btn2, btn3)
    return markup

def search_student_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton('جستجو با نام')
    btn2 = types.KeyboardButton('جستجو با کدملی')
    btn3 = types.KeyboardButton('جستجو با ایمیل')
    btn4 = types.KeyboardButton('بازگشت به منوی اصلی')
    markup.add(btn1, btn2, btn3, btn4)
    return markup

@bot.message_handler(commands=['start', 'login'])
def start_command(message):
    """شروع ربات و درخواست لاگین"""
    chat_id = message.chat.id
    
    if check_login(chat_id):
        send_welcome(message)
        return
    
    welcome_text = """
به سیستم مدیریت آموزشگاه خوش آمدید!
لطفاً برای ادامه وارد سیستم شوید.
برای ورود دکمه زیر را فشار دهید:
"""
    bot.send_message(chat_id, welcome_text, reply_markup=login_menu())

@bot.message_handler(func=lambda message: message.text == 'ورود به سیستم')
def ask_for_username(message):
    """درخواست نام کاربری"""
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "نام کاربری را وارد کنید:", reply_markup=types.ReplyKeyboardRemove())
    bot.register_next_step_handler(msg, process_username)

def process_username(message):
    """پردازش نام کاربری و درخواست رمز عبور"""
    chat_id = message.chat.id
    username = message.text.strip()
    
    if 'temp_data' not in user_sessions:
        user_sessions['temp_data'] = {}
    user_sessions['temp_data'][chat_id] = {'username': username}
    
    msg = bot.send_message(chat_id, "رمز عبور را وارد کنید:")
    bot.register_next_step_handler(msg, process_password, username)

def process_password(message, username):
    """بررسی نام کاربری و رمز عبور"""
    chat_id = message.chat.id
    password = message.text.strip()
    
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        user_sessions[chat_id] = True
        bot.send_message(chat_id, " ورود موفقیت‌آمیز بود!")
        send_welcome(message)
    else:
        bot.send_message(chat_id, " نام کاربری یا رمز عبور اشتباه است.")
        ask_for_username(message)

@bot.message_handler(func=lambda message: message.text == 'خروج از سیستم')
@login_required
def logout_command(message):
    """خروج از سیستم"""
    chat_id = message.chat.id
    if chat_id in user_sessions:
        del user_sessions[chat_id]
    
    if 'temp_data' in user_sessions and chat_id in user_sessions['temp_data']:
        del user_sessions['temp_data'][chat_id]
    
    bot.send_message(chat_id, " با موفقیت از سیستم خارج شدید.", reply_markup=login_menu())

@bot.message_handler(commands=['menu', 'help'])
@login_required
def send_welcome(message):
    chat_id = message.chat.id
    welcome_text = """
 سیستم مدیریت آموزشگاه
لطفاً یکی از گزینه‌های زیر را انتخاب کنید:
"""
    bot.send_message(chat_id, welcome_text, reply_markup=main_menu())

@bot.message_handler(func=lambda message: message.text == 'نمایش کلاس‌ها')
@login_required
def show_classes(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                c.class_id,
                c.capacity,
                c.start_date,
                c.end_date,
                c.class_time,
                c.class_days,
                COUNT(r.registration_id) as registered_count
            FROM classes c
            LEFT JOIN registrations r ON c.class_id = r.class_id
            GROUP BY c.class_id
            ORDER BY c.start_date
        """)
        classes = cur.fetchall()
        
        if not classes:
            bot.send_message(message.chat.id, "هیچ کلاسی ثبت نشده است.")
            return
        
        response = " لیست کلاس‌ها:\n\n"
        for cls in classes:
            start_date = cls[2].strftime('%Y/%m/%d')
            end_date = cls[3].strftime('%Y/%m/%d')
            available = cls[1] - cls[6]
            status = " ظرفیت دارد" if available > 0 else " تکمیل شده"
            
            response += f" کلاس کد: {cls[0]}\n"
            response += f" تاریخ: {start_date} تا {end_date}\n"
            response += f" ساعت: {cls[4]}\n"
            response += f" روزها: {cls[5]}\n"
            response += f" ظرفیت: {available}/{cls[1]}\n"
            response += f" وضعیت: {status}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(message.chat.id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'نمایش دانش‌آموزان')
@login_required
def show_students(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.birth_date,
                s.phone_number,
                s.email,
                COUNT(r.registration_id) as class_count
            FROM students s
            LEFT JOIN registrations r ON s.membership_id = r.membership_id
            GROUP BY s.membership_id
            ORDER BY s.last_name, s.first_name
        """)
        students = cur.fetchall()
        
        if not students:
            bot.send_message(message.chat.id, "هیچ دانش‌آموزی ثبت‌نام نکرده است.")
            return
        
        response = "📋 لیست دانش‌آموزان:\n\n"
        for student in students:
            birth_date = student[4].strftime('%Y/%m/%d')
            
            response += f"{student[1]} {student[2]}\n"
            response += f" کدملی: {student[3]}\n"
            response += f"تاریخ تولد: {birth_date}\n"
            response += f"تلفن: {student[5]}\n"
            response += f" ایمیل: {student[6]}\n"
            response += f" تعداد کلاس‌ها: {student[7]}\n"
            response += f" کد عضویت: {student[0]}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(message.chat.id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجو با کدملی')
@login_required
def search_student_by_national_id_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد ملی دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, search_student_by_national_id)

def search_student_by_national_id(message):
    chat_id = message.chat.id
    national_id = message.text.strip()
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.birth_date,
                s.phone_number,
                s.email
            FROM students s
            WHERE s.national_id = %s
        """, (national_id,))
        
        student = cur.fetchone()
        
        if not student:
            bot.send_message(chat_id, "دانش‌آموزی با این کد ملی یافت نشد.")
            return
        
        birth_date = student[4].strftime('%Y/%m/%d')
        
        response = f" نتایج جستجو برای کد ملی '{national_id}':\n\n"
        response += f" {student[1]} {student[2]}\n"
        response += f" کدملی: {student[3]}\n"
        response += f" تاریخ تولد: {birth_date}\n"
        response += f" تلفن: {student[5]}\n"
        response += f" ایمیل: {student[6]}\n"
        response += f" کد عضویت: {student[0]}\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'اضافه کردن کلاس')
@login_required
def add_class_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً ظرفیت کلاس را وارد کنید (حداکثر 100 نفر):")
    bot.register_next_step_handler(msg, process_class_capacity)

def process_class_capacity(message):
    chat_id = message.chat.id
    try:
        capacity = int(message.text.strip())
        if capacity < 1 or capacity > 100:
            bot.send_message(chat_id, "ظرفیت باید بین 1 تا 100 نفر باشد.")
            return
    except:
        bot.send_message(chat_id, "ظرفیت باید عدد باشد.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً تاریخ شروع کلاس را وارد کنید (YYYY-MM-DD):")
    bot.register_next_step_handler(msg, process_class_start_date, capacity)

def process_class_start_date(message, capacity):
    chat_id = message.chat.id
    start_date = message.text.strip()
    
    try:
        datetime.strptime(start_date, '%Y-%m-%d')
    except:
        bot.send_message(chat_id, "فرت تاریخ نادرست است. لطفاً به فرمت YYYY-MM-DD وارد کنید.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً تاریخ پایان کلاس را وارد کنید (YYYY-MM-DD):")
    bot.register_next_step_handler(msg, process_class_end_date, capacity, start_date)

def process_class_end_date(message, capacity, start_date):
    chat_id = message.chat.id
    end_date = message.text.strip()
    
    try:
        start = datetime.strptime(start_date, '%Y-%m-%d')
        end = datetime.strptime(end_date, '%Y-%m-%d')
        if end < start:
            bot.send_message(chat_id, "تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد.")
            return
    except:
        bot.send_message(chat_id, "فرت تاریخ نادرست است.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً ساعت کلاس را وارد کنید (مثال: 14:30-16:30):")
    bot.register_next_step_handler(msg, process_class_time, capacity, start_date, end_date)

def process_class_time(message, capacity, start_date, end_date):
    chat_id = message.chat.id
    class_time = message.text.strip()
    
    msg = bot.send_message(chat_id, "لطفاً روزهای برگزاری کلاس را وارد کنید (مثال: شنبه-دوشنبه-چهارشنبه):")
    bot.register_next_step_handler(msg, process_class_days, capacity, start_date, end_date, class_time)

def process_class_days(message, capacity, start_date, end_date, class_time):
    chat_id = message.chat.id
    class_days = message.text.strip()
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO classes (capacity, start_date, end_date, class_time, class_days)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING class_id
        """, (capacity, start_date, end_date, class_time, class_days))
        
        class_id = cur.fetchone()[0]
        conn.commit()
        
        bot.send_message(chat_id, f" کلاس جدید با موفقیت ثبت شد!\n کد کلاس: {class_id}")
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f" خطا در ثبت کلاس: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'ثبت نام دانش‌آموز')
@login_required
def add_student_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً نام دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_first_name)

def process_student_first_name(message):
    chat_id = message.chat.id
    first_name = message.text.strip()
    
    if not first_name or len(first_name) < 2:
        bot.send_message(chat_id, "نام وارد شده معتبر نیست.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً نام خانوادگی دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_last_name, first_name)

def process_student_last_name(message, first_name):
    chat_id = message.chat.id
    last_name = message.text.strip()
    
    if not last_name or len(last_name) < 2:
        bot.send_message(chat_id, "نام خانوادگی معتبر نیست.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً کد ملی (10 رقم) را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_national_id, first_name, last_name)

def process_student_national_id(message, first_name, last_name):
    chat_id = message.chat.id
    national_id = message.text.strip()
    
    if not national_id.isdigit() or len(national_id) != 10:
        bot.send_message(chat_id, "کد ملی باید 10 رقم باشد.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً تاریخ تولد را وارد کنید (YYYY-MM-DD):")
    bot.register_next_step_handler(msg, process_student_birth_date, first_name, last_name, national_id)

def process_student_birth_date(message, first_name, last_name, national_id):
    chat_id = message.chat.id
    birth_date = message.text.strip()
    
    try:
        birth = datetime.strptime(birth_date, '%Y-%m-%d')
        age = datetime.now().year - birth.year
        if age < 5:
            bot.send_message(chat_id, "حداقل سن برای ثبت‌نام 5 سال است.")
            return
    except:
        bot.send_message(chat_id, "فرت تاریخ نادرست است.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً شماره تلفن را وارد کنید (با 09 شروع شود):")
    bot.register_next_step_handler(msg, process_student_phone, first_name, last_name, national_id, birth_date)

def process_student_phone(message, first_name, last_name, national_id, birth_date):
    chat_id = message.chat.id
    phone_number = message.text.strip()
    
    if not re.match(r'^09[0-9]{9}$', phone_number):
        bot.send_message(chat_id, "شماره تلفن باید با 09 شروع شده و 11 رقم باشد.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً ایمیل را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_email, first_name, last_name, national_id, birth_date, phone_number)

def process_student_email(message, first_name, last_name, national_id, birth_date, phone_number):
    chat_id = message.chat.id
    email = message.text.strip()
    
    if not re.match(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$', email, re.IGNORECASE):
        bot.send_message(chat_id, "فرمت ایمیل نامعتبر است.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً استان را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_province, first_name, last_name, national_id, birth_date, phone_number, email)

def process_student_province(message, first_name, last_name, national_id, birth_date, phone_number, email):
    chat_id = message.chat.id
    province = message.text.strip()
    
    msg = bot.send_message(chat_id, "لطفاً شهر را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_city, first_name, last_name, national_id, birth_date, phone_number, email, province)

def process_student_city(message, first_name, last_name, national_id, birth_date, phone_number, email, province):
    chat_id = message.chat.id
    city = message.text.strip()
    
    msg = bot.send_message(chat_id, "لطفاً نام خیابان را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_street, first_name, last_name, national_id, birth_date, phone_number, email, province, city)

def process_student_street(message, first_name, last_name, national_id, birth_date, phone_number, email, province, city):
    chat_id = message.chat.id
    street = message.text.strip()
    
    msg = bot.send_message(chat_id, "لطفاً پلاک را وارد کنید:")
    bot.register_next_step_handler(msg, process_student_plaque, first_name, last_name, national_id, birth_date, phone_number, email, province, city, street)

def process_student_plaque(message, first_name, last_name, national_id, birth_date, phone_number, email, province, city, street):
    chat_id = message.chat.id
    plaque = message.text.strip()
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO students (first_name, last_name, national_id, birth_date, phone_number, email, province, city, street, plaque)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING membership_id
        """, (first_name, last_name, national_id, birth_date, phone_number, email, province, city, street, plaque))
        
        membership_id = cur.fetchone()[0]
        conn.commit()
        
        bot.send_message(chat_id, f" دانش‌آموز جدید با موفقیت ثبت شد!\n کد عضویت: {membership_id}")
        cur.close()
    except Error as e:
        error_msg = str(e)
        if "unique constraint" in error_msg.lower():
            if "national_id" in error_msg:
                bot.send_message(chat_id, " این کد ملی قبلاً ثبت شده است.")
            elif "phone_number" in error_msg:
                bot.send_message(chat_id, " این شماره تلفن قبلاً ثبت شده است.")
            elif "email" in error_msg:
                bot.send_message(chat_id, " این ایمیل قبلاً ثبت شده است.")
        else:
            bot.send_message(chat_id, f" خطا در ثبت دانش‌آموز: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'ثبت‌نام در کلاس')
@login_required
def register_student_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, process_register_student_id)

def process_register_student_id(message):
    chat_id = message.chat.id
    student_id = message.text.strip()
    
    if not student_id.isdigit():
        bot.send_message(chat_id, "کد دانش‌آموز باید عدد باشد.")
        return
    
    msg = bot.send_message(chat_id, "لطفاً کد کلاس را وارد کنید:")
    bot.register_next_step_handler(msg, process_register_class_id, int(student_id))

def process_register_class_id(message, student_id):
    chat_id = message.chat.id
    class_id = message.text.strip()
    
    if not class_id.isdigit():
        bot.send_message(chat_id, "کد کلاس باید عدد باشد.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        
        # بررسی وجود دانش‌آموز
        cur.execute("SELECT first_name, last_name FROM students WHERE membership_id = %s", (student_id,))
        student_info = cur.fetchone()
        
        if not student_info:
            bot.send_message(chat_id, "دانش‌آموزی با این کد یافت نشد.")
            return
        
        # بررسی وجود کلاس
        cur.execute("""
            SELECT c.capacity, c.start_date, c.end_date, c.class_time, c.class_days,
                   COUNT(r.registration_id) as registered_count
            FROM classes c
            LEFT JOIN registrations r ON c.class_id = r.class_id
            WHERE c.class_id = %s
            GROUP BY c.class_id
        """, (int(class_id),))
        
        class_info = cur.fetchone()
        
        if not class_info:
            bot.send_message(chat_id, "کلاسی با این کد یافت نشد.")
            return
        
        # بررسی ظرفیت کلاس
        if class_info[5] >= class_info[0]:
            bot.send_message(chat_id, " این کلاس ظرفیت کامل است.")
            return
        
        # بررسی ثبت‌نام تکراری
        cur.execute("SELECT registration_id FROM registrations WHERE membership_id = %s AND class_id = %s", 
                   (student_id, int(class_id)))
        existing_registration = cur.fetchone()
        
        if existing_registration:
            bot.send_message(chat_id, " این دانش‌آموز قبلاً در این کلاس ثبت‌نام کرده است.")
            return
        
        # ثبت‌نام در کلاس
        cur.execute("""
            INSERT INTO registrations (membership_id, class_id)
            VALUES (%s, %s)
            RETURNING registration_id
        """, (student_id, int(class_id)))
        
        registration_id = cur.fetchone()[0]
        conn.commit()
        
        bot.send_message(chat_id, f"ثبت‌نام با موفقیت انجام شد!\n کد ثبت‌نام: {registration_id}\n دانش‌آموز: {student_info[0]} {student_info[1]}\n کد کلاس: {class_id}")
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f" خطا در ثبت‌نام: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'لغو ثبت‌نام')
@login_required
def unregister_student_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, process_unregister_student_id)

def process_unregister_student_id(message):
    chat_id = message.chat.id
    student_id = message.text.strip()
    
    if not student_id.isdigit():
        bot.send_message(chat_id, "کد دانش‌آموز باید عدد باشد.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        
        # نمایش کلاس‌های ثبت‌نام شده دانش‌آموز
        cur.execute("""
            SELECT r.registration_id, c.class_id, c.start_date, c.end_date, c.class_time
            FROM registrations r
            JOIN classes c ON r.class_id = c.class_id
            WHERE r.membership_id = %s
        """, (int(student_id),))
        
        registrations = cur.fetchall()
        
        if not registrations:
            bot.send_message(chat_id, "این دانش‌آموز در هیچ کلاسی ثبت‌نام نکرده است.")
            return
        
        response = "کلاس‌های ثبت‌نام شده:\n\n"
        for reg in registrations:
            start_date = reg[2].strftime('%Y/%m/%d')
            response += f" کد ثبت‌نام: {reg[0]}\n"
            response += f" کد کلاس: {reg[1]}\n"
            response += f" تاریخ: {start_date}\n"
            response += f" ساعت: {reg[4]}\n"
            response += "-" * 20 + "\n"
        
        bot.send_message(chat_id, response)
        
        msg = bot.send_message(chat_id, "لطفاً کد ثبت‌نام مورد نظر برای لغو را وارد کنید:")
        bot.register_next_step_handler(msg, process_unregister_id, int(student_id))
        
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا: {e}")
    finally:
        if conn:
            conn.close()

def process_unregister_id(message, student_id):
    chat_id = message.chat.id
    registration_id = message.text.strip()
    
    if not registration_id.isdigit():
        bot.send_message(chat_id, "کد ثبت‌نام باید عدد باشد.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        
        # حذف ثبت‌نام
        cur.execute("""
            DELETE FROM registrations 
            WHERE registration_id = %s AND membership_id = %s
            RETURNING registration_id
        """, (int(registration_id), student_id))
        
        deleted = cur.fetchone()
        
        if not deleted:
            bot.send_message(chat_id, " ثبت‌نامی با این مشخصات یافت نشد.")
            return
        
        conn.commit()
        
        bot.send_message(chat_id, " ثبت‌نام با موفقیت لغو شد.")
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f" خطا در لغو ثبت‌نام: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجوی کلاس')
@login_required
def search_class_menu_command(message):
    bot.send_message(message.chat.id, "لطفاً نوع جستجو را انتخاب کنید:", 
                     reply_markup=search_class_menu())

@bot.message_handler(func=lambda message: message.text == 'جستجوی کلاس براساس روز')
@login_required
def search_class_by_days_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً روز مورد نظر را وارد کنید (مثال: شنبه):")
    bot.register_next_step_handler(msg, search_class_by_days)

def search_class_by_days(message):
    chat_id = message.chat.id
    day = message.text.strip()
    keyword = f"%{day}%"
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                c.class_id,
                c.capacity,
                c.start_date,
                c.end_date,
                c.class_time,
                c.class_days,
                COUNT(r.registration_id) as registered_count
            FROM classes c
            LEFT JOIN registrations r ON c.class_id = r.class_id
            WHERE c.class_days ILIKE %s
            GROUP BY c.class_id
            ORDER BY c.start_date
        """, (keyword,))
        
        classes = cur.fetchall()
        
        if not classes:
            bot.send_message(chat_id, f"کلاسی در روز {day} یافت نشد.")
            return
        
        response = f"نتایج جستجو برای روز '{day}':\n\n"
        for cls in classes:
            start_date = cls[2].strftime('%Y/%m/%d')
            end_date = cls[3].strftime('%Y/%m/%d')
            available = cls[1] - cls[6]
            status = "... ظرفیت دارد" if available > 0 else " تکمیل شده"
            
            response += f" کلاس کد: {cls[0]}\n"
            response += f" تاریخ: {start_date} تا {end_date}\n"
            response += f" ساعت: {cls[4]}\n"
            response += f" روزها: {cls[5]}\n"
            response += f" ظرفیت: {available}/{cls[1]}\n"
            response += f" وضعیت: {status}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجوی کلاس براساس تاریخ')
@login_required
def search_class_by_date_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً تاریخ را وارد کنید (YYYY-MM-DD):")
    bot.register_next_step_handler(msg, search_class_by_date)

def search_class_by_date(message):
    chat_id = message.chat.id
    search_date = message.text.strip()
    
    try:
        datetime.strptime(search_date, '%Y-%m-%d')
    except:
        bot.send_message(chat_id, "فرت تاریخ نادرست است.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                c.class_id,
                c.capacity,
                c.start_date,
                c.end_date,
                c.class_time,
                c.class_days,
                COUNT(r.registration_id) as registered_count
            FROM classes c
            LEFT JOIN registrations r ON c.class_id = r.class_id
            WHERE c.start_date <= %s AND c.end_date >= %s
            GROUP BY c.class_id
            ORDER BY c.start_date
        """, (search_date, search_date))
        
        classes = cur.fetchall()
        
        if not classes:
            bot.send_message(chat_id, f"کلاسی در تاریخ {search_date} یافت نشد.")
            return
        
        response = f"کلاس‌های فعال در تاریخ {search_date}:\n\n"
        for cls in classes:
            start_date = cls[2].strftime('%Y/%m/%d')
            end_date = cls[3].strftime('%Y/%m/%d')
            available = cls[1] - cls[6]
            status = "... ظرفیت دارد" if available > 0 else " تکمیل شده"
            
            response += f" کلاس کد: {cls[0]}\n"
            response += f" تاریخ: {start_date} تا {end_date}\n"
            response += f" ساعت: {cls[4]}\n"
            response += f" روزها: {cls[5]}\n"
            response += f" ظرفیت: {available}/{cls[1]}\n"
            response += f" وضعیت: {status}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجوی دانش‌آموز')
@login_required
def search_student_menu_command(message):
    bot.send_message(message.chat.id, "لطفاً نوع جستجو را انتخاب کنید:", 
                     reply_markup=search_student_menu())

@bot.message_handler(func=lambda message: message.text == 'جستجو با نام')
@login_required
def search_student_by_name_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً نام یا نام خانوادگی دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, search_student_by_name)

def search_student_by_name(message):
    chat_id = message.chat.id
    keyword = f"%{message.text.strip()}%"
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.phone_number,
                s.email
            FROM students s
            WHERE s.first_name ILIKE %s OR s.last_name ILIKE %s
            ORDER BY s.last_name, s.first_name
        """, (keyword, keyword))
        
        students = cur.fetchall()
        
        if not students:
            bot.send_message(chat_id, "دانش‌آموزی با این نام یافت نشد.")
            return
        
        response = f"نتایج جستجو برای '{message.text.strip()}':\n\n"
        for student in students:
            response += f" {student[1]} {student[2]}\n"
            response += f" کدملی: {student[3]}\n"
            response += f" تلفن: {student[4]}\n"
            response += f" ایمیل: {student[5]}\n"
            response += f" کد عضویت: {student[0]}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجو با کدملی')
@login_required
def search_student_by_national_id_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد ملی دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, search_student_by_national_id)

def search_student_by_national_id(message):
    chat_id = message.chat.id
    national_id = message.text.strip()
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.birth_date,
                s.phone_number,
                s.email
            FROM students s
            WHERE s.national_id = %s
        """, (national_id,))
        
        student = cur.fetchone()
        
        if not student:
            bot.send_message(chat_id, "دانش‌آموزی با این کد ملی یافت نشد.")
            return
        
        birth_date = student[4].strftime('%Y/%m/%d')
        age = datetime.now().year - student[4].year
        
        response = f"نتایج جستجو برای کد ملی '{national_id}':\n\n"
        response += f" {student[1]} {student[2]}\n"
        response += f" کدملی: {student[3]}\n"
        response += f" تاریخ تولد: {birth_date} (سن: {age} سال)\n"
        response += f" تلفن: {student[5]}\n"
        response += f" ایمیل: {student[6]}\n"
        response += f" کد عضویت: {student[0]}\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'جستجو با ایمیل')
@login_required
def search_student_by_email_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً ایمیل دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, search_student_by_email)

def search_student_by_email(message):
    chat_id = message.chat.id
    email = message.text.strip()
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.phone_number,
                s.email
            FROM students s
            WHERE s.email = %s
        """, (email,))
        
        student = cur.fetchone()
        
        if not student:
            bot.send_message(chat_id, "دانش‌آموزی با این ایمیل یافت نشد.")
            return
        
        response = f"نتایج جستجو برای ایمیل '{email}':\n\n"
        response += f" {student[1]} {student[2]}\n"
        response += f" کدملی: {student[3]}\n"
        response += f" تلفن: {student[4]}\n"
        response += f" ایمیل: {student[5]}\n"
        response += f" کد عضویت: {student[0]}\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در جستجو: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'نمایش کلاس‌های دانش‌آموز')
@login_required
def show_student_classes_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد دانش‌آموز را وارد کنید:")
    bot.register_next_step_handler(msg, show_student_classes)

def show_student_classes(message):
    chat_id = message.chat.id
    student_id = message.text.strip()
    
    if not student_id.isdigit():
        bot.send_message(chat_id, "کد دانش‌آموز باید عدد باشد.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        
        # اطلاعات دانش‌آموز
        cur.execute("SELECT first_name, last_name FROM students WHERE membership_id = %s", (int(student_id),))
        student_info = cur.fetchone()
        
        if not student_info:
            bot.send_message(chat_id, "دانش‌آموزی با این کد یافت نشد.")
            return
        
        # کلاس‌های ثبت‌نام شده
        cur.execute("""
            SELECT 
                c.class_id,
                c.start_date,
                c.end_date,
                c.class_time,
                c.class_days,
                r.registration_date
            FROM registrations r
            JOIN classes c ON r.class_id = c.class_id
            WHERE r.membership_id = %s
            ORDER BY c.start_date
        """, (int(student_id),))
        
        classes = cur.fetchall()
        
        if not classes:
            bot.send_message(chat_id, f"{student_info[0]} {student_info[1]} در هیچ کلاسی ثبت‌نام نکرده است.")
            return
        
        response = f" کلاس‌های {student_info[0]} {student_info[1]}:\n\n"
        for cls in classes:
            start_date = cls[1].strftime('%Y/%m/%d')
            end_date = cls[2].strftime('%Y/%m/%d')
            reg_date = cls[5].strftime('%Y/%m/%d')
            
            response += f" کلاس کد: {cls[0]}\n"
            response += f" تاریخ: {start_date} تا {end_date}\n"
            response += f" ساعت: {cls[3]}\n"
            response += f" روزها: {cls[4]}\n"
            response += f" تاریخ ثبت‌نام: {reg_date}\n"
            response += "-" * 30 + "\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'نمایش دانش‌آموزان کلاس')
@login_required
def show_class_students_command(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "لطفاً کد کلاس را وارد کنید:")
    bot.register_next_step_handler(msg, show_class_students)

def show_class_students(message):
    chat_id = message.chat.id
    class_id = message.text.strip()
    
    if not class_id.isdigit():
        bot.send_message(chat_id, "کد کلاس باید عدد باشد.")
        return
    
    conn = get_db_connection()
    if conn is None:
        bot.send_message(chat_id, "خطا در اتصال به پایگاه داده.")
        return
    
    try:
        cur = conn.cursor()
        
        # اطلاعات کلاس
        cur.execute("""
            SELECT c.capacity, c.start_date, c.end_date, c.class_time, c.class_days,
                   COUNT(r.registration_id) as registered_count
            FROM classes c
            LEFT JOIN registrations r ON c.class_id = r.class_id
            WHERE c.class_id = %s
            GROUP BY c.class_id
        """, (int(class_id),))
        
        class_info = cur.fetchone()
        
        if not class_info:
            bot.send_message(chat_id, "کلاسی با این کد یافت نشد.")
            return
        
        # دانش‌آموزان ثبت‌نام شده
        cur.execute("""
            SELECT 
                s.membership_id,
                s.first_name,
                s.last_name,
                s.national_id,
                s.phone_number,
                r.registration_date
            FROM registrations r
            JOIN students s ON r.membership_id = s.membership_id
            WHERE r.class_id = %s
            ORDER BY s.last_name, s.first_name
        """, (int(class_id),))
        
        students = cur.fetchall()
        
        start_date = class_info[1].strftime('%Y/%m/%d')
        end_date = class_info[2].strftime('%Y/%m/%d')
        
        response = f" دانش‌آموزان کلاس کد {class_id}:\n\n"
        response += f" تاریخ: {start_date} تا {end_date}\n"
        response += f" ساعت: {class_info[3]}\n"
        response += f" روزها: {class_info[4]}\n"
        response += f" تعداد ثبت‌نامی: {class_info[5]}/{class_info[0]}\n"
        response += "-" * 30 + "\n"
        
        if not students:
            response += "هنوز هیچ دانش‌آموزی در این کلاس ثبت‌نام نکرده است."
        else:
            for student in students:
                reg_date = student[5].strftime('%Y/%m/%d')
                response += f" {student[1]} {student[2]}\n"
                response += f" کدملی: {student[3]}\n"
                response += f" تلفن: {student[4]}\n"
                response += f" تاریخ ثبت‌نام: {reg_date}\n"
                response += f" کد عضویت: {student[0]}\n"
                response += "-" * 20 + "\n"
        
        bot.send_message(chat_id, response, parse_mode='Markdown')
        cur.close()
    except Error as e:
        bot.send_message(chat_id, f"خطا در دریافت اطلاعات: {e}")
    finally:
        if conn:
            conn.close()

@bot.message_handler(func=lambda message: message.text == 'بازگشت به منوی اصلی')
@login_required
def back_to_main_menu(message):
    send_welcome(message)

if __name__ == '__main__':
    create_tables()
    print(" ربات سیستم مدیریت آموزشگاه فعال است...")

    bot.polling(none_stop=True, timeout=30)

