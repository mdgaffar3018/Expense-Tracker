import os
import csv
import io
import re
import logging
import random
import secrets
from datetime import datetime, timedelta, date
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, jsonify, Response, abort)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         login_required, current_user)
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# APP CONFIG
# ═══════════════════════════════════════════════════════════════════════════════

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///expensetrack.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

CATEGORIES = [
    'Food & Dining', 'Transport', 'Books & Supplies', 'Entertainment',
    'Clothing', 'Health', 'Technology', 'Rent & Bills', 'Subscriptions',
    'Education', 'Travel', 'Others'
]
INCOME_CATEGORIES = [
    'Salary', 'Freelance', 'Part-time Job', 'Allowance', 'Scholarship',
    'Investment', 'Gift', 'Refund', 'Other Income'
]
PAYMENT_METHODS = ['Cash', 'UPI', 'Credit Card', 'Debit Card', 'Net Banking', 'Wallet']
RECURRING_FREQUENCIES = ['Daily', 'Weekly', 'Monthly', 'Yearly']
CURRENCIES = [
    ('₹', 'INR'), ('$', 'USD'), ('€', 'EUR'), ('£', 'GBP'),
    ('¥', 'JPY'), ('A$', 'AUD'), ('C$', 'CAD')
]

# ═══════════════════════════════════════════════════════════════════════════════
# MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    currency = db.Column(db.String(5), default='₹')
    theme = db.Column(db.String(10), default='dark')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, default=datetime.utcnow)

    expenses = db.relationship('Expense', backref='user', lazy=True, cascade='all, delete-orphan')
    budgets = db.relationship('Budget', backref='user', lazy=True, cascade='all, delete-orphan')
    incomes = db.relationship('Income', backref='user', lazy=True, cascade='all, delete-orphan')
    goals = db.relationship('SavingsGoal', backref='user', lazy=True, cascade='all, delete-orphan')
    recurring = db.relationship('RecurringExpense', backref='user', lazy=True, cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='user', lazy=True, cascade='all, delete-orphan')
    activity_logs = db.relationship('ActivityLog', backref='user', lazy=True, cascade='all, delete-orphan')

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)
    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    payment_method = db.Column(db.String(50), default='Cash')
    notes = db.Column(db.Text, default='')
    is_recurring = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Income(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Budget(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    monthly_limit = db.Column(db.Float, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)

class SavingsGoal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    target_amount = db.Column(db.Float, nullable=False)
    saved_amount = db.Column(db.Float, default=0)
    deadline = db.Column(db.Date, nullable=True)
    icon = db.Column(db.String(50), default='target')
    color = db.Column(db.String(20), default='#8b5cf6')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def percentage(self):
        return min(round(self.saved_amount / self.target_amount * 100, 1), 100) if self.target_amount > 0 else 0
    @property
    def remaining(self):
        return max(self.target_amount - self.saved_amount, 0)
    @property
    def days_left(self):
        if not self.deadline: return None
        return max((self.deadline - date.today()).days, 0)

class RecurringExpense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    frequency = db.Column(db.String(20), nullable=False)
    payment_method = db.Column(db.String(50), default='Cash')
    next_date = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    icon = db.Column(db.String(50), default='bell')
    type = db.Column(db.String(20), default='info')
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(200), nullable=False)
    details = db.Column(db.Text, default='')
    ip_address = db.Column(db.String(45), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

@login_manager.user_loader
def load_user(uid):
    try:
        return User.query.get(int(uid))
    except Exception:
        return None

def safe_parse_date(date_str, fallback=None):
    """Safely parse a date string, returning fallback on failure."""
    if not date_str:
        return fallback or date.today()
    try:
        return datetime.strptime(date_str.strip(), '%Y-%m-%d').date()
    except (ValueError, AttributeError):
        return fallback or date.today()

def validate_email(email):
    return bool(re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email))

def log_activity(user_id, action, details=''):
    try:
        db.session.add(ActivityLog(user_id=user_id, action=action, details=details,
                                   ip_address=request.remote_addr or ''))
    except Exception as e:
        logger.error(f'Failed to log activity: {e}')

def send_notification(user_id, title, message, icon='bell', ntype='info'):
    try:
        db.session.add(Notification(user_id=user_id, title=title, message=message,
                                    icon=icon, type=ntype))
    except Exception as e:
        logger.error(f'Failed to send notification: {e}')

@app.context_processor
def inject_globals():
    unread = 0
    try:
        if current_user.is_authenticated:
            unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    except Exception:
        pass
    return {
        'now': datetime.utcnow(), 'categories': CATEGORIES,
        'income_categories': INCOME_CATEGORIES, 'payment_methods': PAYMENT_METHODS,
        'frequencies': RECURRING_FREQUENCIES, 'currencies': CURRENCIES,
        'unread_count': unread,
    }

def process_recurring(uid):
    today = date.today()
    items = RecurringExpense.query.filter(
        RecurringExpense.user_id == uid,
        RecurringExpense.is_active == True,
        RecurringExpense.next_date <= today).all()
    for r in items:
        while r.next_date <= today:
            db.session.add(Expense(user_id=uid, title=r.title, amount=r.amount,
                                   category=r.category, date=r.next_date,
                                   payment_method=r.payment_method, is_recurring=True))
            if r.frequency == 'Daily': r.next_date += timedelta(days=1)
            elif r.frequency == 'Weekly': r.next_date += timedelta(weeks=1)
            elif r.frequency == 'Monthly':
                m, y = r.next_date.month + 1, r.next_date.year
                if m > 12: m, y = 1, y + 1
                try: r.next_date = r.next_date.replace(month=m, year=y)
                except: r.next_date = r.next_date.replace(month=m, year=y, day=28)
            elif r.frequency == 'Yearly':
                try: r.next_date = r.next_date.replace(year=r.next_date.year + 1)
                except: r.next_date = r.next_date.replace(year=r.next_date.year + 1, day=28)
    db.session.commit()

def generate_insights(uid):
    today = date.today()
    fom = today.replace(day=1)
    prev_end = fom - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    insights = []

    cur = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id == uid, Expense.date >= fom).scalar() or 0
    prev = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id == uid, Expense.date >= prev_start, Expense.date <= prev_end).scalar() or 0

    if prev > 0:
        chg = ((cur - prev) / prev) * 100
        if chg > 20:
            insights.append({'type': 'warning', 'icon': 'trending-up', 'title': 'Spending Spike',
                'message': f'You\'ve spent {abs(chg):.0f}% more this month vs last month.', 'priority': 'high'})
        elif chg < -10:
            insights.append({'type': 'success', 'icon': 'trending-down', 'title': 'Great Savings!',
                'message': f'Spending is down {abs(chg):.0f}% from last month!', 'priority': 'medium'})

    top = db.session.query(Expense.category, func.sum(Expense.amount).label('t')).filter(
        Expense.user_id == uid, Expense.date >= fom
    ).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    if top:
        insights.append({'type': 'info', 'icon': 'tag', 'title': f'Top: {top[0]}',
            'message': f'₹{top[1]:.0f} spent on {top[0]} this month.', 'priority': 'low'})

    budgets = Budget.query.filter_by(user_id=uid, month=today.month, year=today.year).all()
    for b in budgets:
        s = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id == uid, Expense.category == b.category, Expense.date >= fom).scalar() or 0
        pct = (s / b.monthly_limit * 100) if b.monthly_limit > 0 else 0
        if pct >= 90:
            insights.append({'type': 'danger', 'icon': 'alert-triangle',
                'title': f'{b.category} Budget Alert',
                'message': f'{pct:.0f}% used (₹{s:.0f}/₹{b.monthly_limit:.0f}).', 'priority': 'high'})

    days_passed = max((today - fom).days, 1)
    if cur > 0:
        predicted = (cur / days_passed) * 30
        insights.append({'type': 'info', 'icon': 'calculator', 'title': 'Monthly Prediction',
            'message': f'Projected ~₹{predicted:.0f} this month (₹{cur / days_passed:.0f}/day).', 'priority': 'low'})

    insights.sort(key=lambda x: {'high': 0, 'medium': 1, 'low': 2}.get(x['priority'], 3))
    return insights[:6]


# ═══════════════════════════════════════════════════════════════════════════════
# AUTH
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        try:
            user = User.query.filter_by(email=email).first()
            if user and user.check_password(password):
                login_user(user, remember=True)
                user.last_login = datetime.utcnow()
                log_activity(user.id, 'Login', 'User logged in')
                db.session.commit()
                flash(f'Welcome back, {user.username}!', 'success')
                return redirect(request.args.get('next') or url_for('dashboard'))
            else:
                flash('Invalid email or password.', 'danger')
        except Exception as e:
            db.session.rollback()
            logger.error(f'Login error: {e}')
            flash('Something went wrong. Please try again.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'danger')
        elif not validate_email(email):
            flash('Please enter a valid email address.', 'danger')
        elif len(username) < 3 or len(username) > 30:
            flash('Username must be 3-30 characters.', 'danger')
        elif password != confirm:
            flash('Passwords do not match.', 'danger')
        elif len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
        elif User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
        elif User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
        else:
            try:
                user = User(username=username, email=email)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                log_activity(user.id, 'Registration', 'New account created')
                # No longer sending sample data or initial notifications to keep a clean slate
                db.session.commit()
                login_user(user, remember=True)
                flash('Account created! Welcome to ExpenseTrack.', 'success')
                return redirect(url_for('dashboard'))
            except Exception as e:
                db.session.rollback()
                logger.error(f'Registration error: {e}')
                flash('Registration failed. Please try again.', 'danger')
    return render_template('register.html')




@app.route('/logout')
@login_required
def logout():
    log_activity(current_user.id, 'Logout', 'User logged out')
    db.session.commit()
    logout_user()
    flash('Logged out.', 'info')
    return redirect(url_for('login'))


# ═══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/')
@login_required
def dashboard():
    process_recurring(current_user.id)
    today = date.today()
    fom = today.replace(day=1)
    uid = current_user.id

    total_spent = db.session.query(func.sum(Expense.amount)).filter_by(user_id=uid).scalar() or 0
    month_spent = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id == uid, Expense.date >= fom).scalar() or 0
    month_income = db.session.query(func.sum(Income.amount)).filter(
        Income.user_id == uid, Income.date >= fom).scalar() or 0
    total_income = db.session.query(func.sum(Income.amount)).filter_by(user_id=uid).scalar() or 0

    expense_count = Expense.query.filter_by(user_id=uid).count()
    first_exp = Expense.query.filter_by(user_id=uid).order_by(Expense.date.asc()).first()
    days = max((today - first_exp.date).days, 1) if first_exp else 1
    daily_avg = total_spent / days

    top_q = db.session.query(Expense.category, func.sum(Expense.amount).label('t')).filter_by(
        user_id=uid).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    top_cat = top_q[0] if top_q else 'N/A'

    recent = Expense.query.filter_by(user_id=uid).order_by(Expense.date.desc()).limit(5).all()
    insights = generate_insights(uid)
    goals = SavingsGoal.query.filter_by(user_id=uid).limit(3).all()

    return render_template('dashboard.html',
        total_spent=total_spent, month_spent=month_spent, daily_avg=daily_avg,
        top_category=top_cat, expense_count=expense_count, recent_expenses=recent,
        month_income=month_income, total_income=total_income,
        balance=total_income - total_spent, month_balance=month_income - month_spent,
        insights=insights, goals=goals)

@app.route('/api/dashboard-data')
@login_required
def dashboard_data():
    today = date.today()
    uid = current_user.id
    monthly = []
    for i in range(5, -1, -1):
        d = today.replace(day=1) - timedelta(days=i * 30)
        ms = d.replace(day=1)
        me = (ms.replace(month=ms.month + 1, day=1) if ms.month < 12
              else ms.replace(year=ms.year + 1, month=1, day=1)) - timedelta(days=1)
        exp = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id == uid, Expense.date >= ms, Expense.date <= me).scalar() or 0
        inc = db.session.query(func.sum(Income.amount)).filter(
            Income.user_id == uid, Income.date >= ms, Income.date <= me).scalar() or 0
        monthly.append({'month': ms.strftime('%b %Y'), 'expenses': round(exp, 2), 'income': round(inc, 2)})

    cats = db.session.query(Expense.category, func.sum(Expense.amount).label('t')).filter_by(
        user_id=uid).group_by(Expense.category).all()
    return jsonify({
        'monthly': monthly,
        'categories': [{'category': c[0], 'total': round(c[1], 2)} for c in cats]
    })


# ═══════════════════════════════════════════════════════════════════════════════
# EXPENSES CRUD
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/add', methods=['GET', 'POST'])
@login_required
def add_expense():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()[:200]
        amount = request.form.get('amount', 0, type=float)
        category = request.form.get('category', 'Others')
        pm = request.form.get('payment_method', 'Cash')
        notes = request.form.get('notes', '').strip()[:500]
        if not title or amount <= 0:
            flash('Valid title and amount required.', 'danger')
        elif amount > 10000000:
            flash('Amount exceeds maximum limit.', 'danger')
        else:
            try:
                exp_date = safe_parse_date(request.form.get('date', ''))
                db.session.add(Expense(user_id=current_user.id, title=title, amount=amount,
                                       category=category, date=exp_date, payment_method=pm, notes=notes))
                log_activity(current_user.id, 'Add Expense', f'₹{amount} on {title}')
                db.session.commit()
                flash('Expense added!', 'success')
                return redirect(url_for('expenses'))
            except Exception as e:
                db.session.rollback()
                logger.error(f'Add expense error: {e}')
                flash('Failed to add expense. Please try again.', 'danger')
    return render_template('add_expense.html', expense=None)

@app.route('/edit/<int:eid>', methods=['GET', 'POST'])
@login_required
def edit_expense(eid):
    e = Expense.query.get_or_404(eid)
    if e.user_id != current_user.id: abort(403)
    if request.method == 'POST':
        try:
            e.title = request.form.get('title', '').strip()[:200]
            e.amount = request.form.get('amount', 0, type=float)
            e.category = request.form.get('category', 'Others')
            e.date = safe_parse_date(request.form.get('date', ''), fallback=e.date)
            e.payment_method = request.form.get('payment_method', 'Cash')
            e.notes = request.form.get('notes', '').strip()[:500]
            if not e.title or e.amount <= 0:
                flash('Valid title and amount required.', 'danger')
                return render_template('add_expense.html', expense=e)
            log_activity(current_user.id, 'Edit Expense', f'Updated #{eid}')
            db.session.commit()
            flash('Expense updated!', 'success')
            return redirect(url_for('expenses'))
        except Exception as ex:
            db.session.rollback()
            logger.error(f'Edit expense error: {ex}')
            flash('Failed to update. Please try again.', 'danger')
    return render_template('add_expense.html', expense=e)

@app.route('/delete/<int:eid>', methods=['POST'])
@login_required
def delete_expense(eid):
    e = Expense.query.get_or_404(eid)
    if e.user_id != current_user.id: abort(403)
    try:
        log_activity(current_user.id, 'Delete Expense', f'Deleted: {e.title}')
        db.session.delete(e)
        db.session.commit()
        flash('Expense deleted.', 'success')
    except Exception as ex:
        db.session.rollback()
        logger.error(f'Delete expense error: {ex}')
        flash('Failed to delete. Please try again.', 'danger')
    return redirect(url_for('expenses'))




@app.route('/expenses')
@login_required
def expenses():
    page = request.args.get('page', 1, type=int)
    q = Expense.query.filter_by(user_id=current_user.id)
    s = request.args.get('search', '').strip()
    cf = request.args.get('category', '')
    df = request.args.get('date_from', '')
    dt = request.args.get('date_to', '')
    sort = request.args.get('sort', 'date_desc')
    if s: q = q.filter(Expense.title.ilike(f'%{s}%'))
    if cf: q = q.filter_by(category=cf)
    if df: q = q.filter(Expense.date >= datetime.strptime(df, '%Y-%m-%d').date())
    if dt: q = q.filter(Expense.date <= datetime.strptime(dt, '%Y-%m-%d').date())
    order = {'amount_asc': Expense.amount.asc(), 'amount_desc': Expense.amount.desc(),
             'date_asc': Expense.date.asc()}.get(sort, Expense.date.desc())
    q = q.order_by(order)
    pag = q.paginate(page=page, per_page=10, error_out=False)
    return render_template('expenses.html', pagination=pag, expenses=pag.items,
                           search=s, category_filter=cf, date_from=df, date_to=dt, sort_by=sort)


# ═══════════════════════════════════════════════════════════════════════════════
# INCOME
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/income')
@login_required
def income_list():
    pag = Income.query.filter_by(user_id=current_user.id).order_by(
        Income.date.desc()).paginate(page=request.args.get('page', 1, type=int), per_page=10, error_out=False)
    ti = db.session.query(func.sum(Income.amount)).filter_by(user_id=current_user.id).scalar() or 0
    mi = db.session.query(func.sum(Income.amount)).filter(
        Income.user_id == current_user.id, Income.date >= date.today().replace(day=1)).scalar() or 0
    return render_template('income.html', pagination=pag, incomes=pag.items,
                           total_income=ti, month_income=mi)

@app.route('/income/add', methods=['GET', 'POST'])
@login_required
def add_income():
    if request.method == 'POST':
        t = request.form.get('title', '').strip()
        a = request.form.get('amount', 0, type=float)
        c = request.form.get('category', 'Other Income')
        ds = request.form.get('date', '')
        n = request.form.get('notes', '').strip()
        if t and a > 0:
            d = datetime.strptime(ds, '%Y-%m-%d').date() if ds else date.today()
            db.session.add(Income(user_id=current_user.id, title=t, amount=a, category=c, date=d, notes=n))
            log_activity(current_user.id, 'Add Income', f'₹{a} from {t}')
            db.session.commit()
            flash('Income added!', 'success')
            return redirect(url_for('income_list'))
    return render_template('add_income.html', income=None)

@app.route('/income/edit/<int:iid>', methods=['GET', 'POST'])
@login_required
def edit_income(iid):
    inc = Income.query.get_or_404(iid)
    if inc.user_id != current_user.id: abort(403)
    if request.method == 'POST':
        inc.title = request.form.get('title', '').strip()
        inc.amount = request.form.get('amount', 0, type=float)
        inc.category = request.form.get('category', 'Other Income')
        ds = request.form.get('date', '')
        inc.date = datetime.strptime(ds, '%Y-%m-%d').date() if ds else inc.date
        inc.notes = request.form.get('notes', '').strip()
        db.session.commit()
        flash('Income updated!', 'success')
        return redirect(url_for('income_list'))
    return render_template('add_income.html', income=inc)

@app.route('/income/delete/<int:iid>', methods=['POST'])
@login_required
def delete_income(iid):
    inc = Income.query.get_or_404(iid)
    if inc.user_id != current_user.id: abort(403)
    db.session.delete(inc)
    db.session.commit()
    flash('Income deleted.', 'success')
    return redirect(url_for('income_list'))


# ═══════════════════════════════════════════════════════════════════════════════
# ANALYTICS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/analytics')
@login_required
def analytics():
    uid = current_user.id
    ts = db.session.query(func.sum(Expense.amount)).filter_by(user_id=uid).scalar() or 0
    ti = db.session.query(func.sum(Income.amount)).filter_by(user_id=uid).scalar() or 0
    ec = Expense.query.filter_by(user_id=uid).count()
    avg = ts / ec if ec else 0
    hi = Expense.query.filter_by(user_id=uid).order_by(Expense.amount.desc()).first()
    sr = ((ti - ts) / ti * 100) if ti > 0 else 0
    return render_template('analytics.html', total_spent=ts, total_income=ti,
                           expense_count=ec, avg_expense=avg,
                           highest_amount=hi.amount if hi else 0, savings_rate=sr)

@app.route('/api/analytics-data')
@login_required
def analytics_data():
    today = date.today()
    uid = current_user.id
    monthly = []
    for i in range(11, -1, -1):
        d = today.replace(day=1) - timedelta(days=i * 30)
        ms = d.replace(day=1)
        me = (ms.replace(month=ms.month + 1, day=1) if ms.month < 12
              else ms.replace(year=ms.year + 1, month=1, day=1)) - timedelta(days=1)
        exp = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id == uid, Expense.date >= ms, Expense.date <= me).scalar() or 0
        inc = db.session.query(func.sum(Income.amount)).filter(
            Income.user_id == uid, Income.date >= ms, Income.date <= me).scalar() or 0
        monthly.append({'month': ms.strftime('%b %y'), 'expenses': round(exp, 2), 'income': round(inc, 2)})

    cats = db.session.query(Expense.category, func.sum(Expense.amount).label('t')).filter_by(
        user_id=uid).group_by(Expense.category).all()
    all_exp = Expense.query.filter_by(user_id=uid).all()
    day_t = [0] * 7
    for e in all_exp: day_t[e.date.weekday()] += e.amount
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    pay = db.session.query(Expense.payment_method, func.sum(Expense.amount).label('t')).filter_by(
        user_id=uid).group_by(Expense.payment_method).all()
    inc_cats = db.session.query(Income.category, func.sum(Income.amount).label('t')).filter_by(
        user_id=uid).group_by(Income.category).all()

    return jsonify({
        'monthly': monthly,
        'categories': [{'category': c[0], 'total': round(c[1], 2)} for c in cats],
        'daily': [{'day': days[i], 'total': round(day_t[i], 2)} for i in range(7)],
        'payments': [{'method': p[0], 'total': round(p[1], 2)} for p in pay],
        'income_breakdown': [{'category': c[0], 'total': round(c[1], 2)} for c in inc_cats]
    })


# ═══════════════════════════════════════════════════════════════════════════════
# BUDGETS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/budgets', methods=['GET', 'POST'])
@login_required
def budgets():
    today = date.today()
    cm, cy = today.month, today.year
    if request.method == 'POST':
        cat = request.form.get('category', '')
        lim = request.form.get('monthly_limit', 0, type=float)
        if cat and lim > 0:
            ex = Budget.query.filter_by(user_id=current_user.id, category=cat, month=cm, year=cy).first()
            if ex: ex.monthly_limit = lim
            else: db.session.add(Budget(user_id=current_user.id, category=cat, monthly_limit=lim, month=cm, year=cy))
            db.session.commit()
            flash(f'Budget for {cat} updated!', 'success')
        return redirect(url_for('budgets'))

    fom = today.replace(day=1)
    bdata = []
    tb = tbs = 0
    for b in Budget.query.filter_by(user_id=current_user.id, month=cm, year=cy).all():
        sp = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id == current_user.id, Expense.category == b.category, Expense.date >= fom).scalar() or 0
        pct = min((sp / b.monthly_limit * 100), 100) if b.monthly_limit > 0 else 0
        tb += b.monthly_limit; tbs += sp
        bdata.append({'id': b.id, 'category': b.category, 'limit': b.monthly_limit,
                      'spent': round(sp, 2), 'percentage': round(pct, 1),
                      'over': sp > b.monthly_limit, 'remaining': round(max(b.monthly_limit - sp, 0), 2)})
    return render_template('budgets.html', budget_data=bdata,
                           current_month=today.strftime('%B %Y'), total_budget=tb, total_budget_spent=tbs)

@app.route('/delete-budget/<int:bid>', methods=['POST'])
@login_required
def delete_budget(bid):
    b = Budget.query.get_or_404(bid)
    if b.user_id != current_user.id: abort(403)
    db.session.delete(b)
    db.session.commit()
    flash('Budget removed.', 'success')
    return redirect(url_for('budgets'))


# ═══════════════════════════════════════════════════════════════════════════════
# GOALS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/goals')
@login_required
def goals():
    gs = SavingsGoal.query.filter_by(user_id=current_user.id).order_by(SavingsGoal.created_at.desc()).all()
    return render_template('goals.html', goals=gs,
                           total_saved=sum(g.saved_amount for g in gs),
                           total_target=sum(g.target_amount for g in gs))

@app.route('/goals/add', methods=['POST'])
@login_required
def add_goal():
    t = request.form.get('title', '').strip()
    ta = request.form.get('target_amount', 0, type=float)
    ds = request.form.get('deadline', '')
    if t and ta > 0:
        dl = datetime.strptime(ds, '%Y-%m-%d').date() if ds else None
        db.session.add(SavingsGoal(user_id=current_user.id, title=t, target_amount=ta, deadline=dl,
                                    icon=request.form.get('icon', 'target'),
                                    color=request.form.get('color', '#8b5cf6')))
        db.session.commit()
        flash(f'Goal "{t}" created!', 'success')
    return redirect(url_for('goals'))

@app.route('/goals/contribute/<int:gid>', methods=['POST'])
@login_required
def contribute_goal(gid):
    g = SavingsGoal.query.get_or_404(gid)
    if g.user_id != current_user.id: abort(403)
    a = request.form.get('amount', 0, type=float)
    if a > 0:
        g.saved_amount = min(g.saved_amount + a, g.target_amount)
        if g.saved_amount >= g.target_amount:
            send_notification(current_user.id, f'🎉 Goal "{g.title}" completed!',
                              f'You\'ve reached your savings goal of ₹{g.target_amount:.0f}!',
                              'trophy', 'success')
        db.session.commit()
        flash(f'₹{a:.0f} added!', 'success')
    return redirect(url_for('goals'))

@app.route('/goals/delete/<int:gid>', methods=['POST'])
@login_required
def delete_goal(gid):
    g = SavingsGoal.query.get_or_404(gid)
    if g.user_id != current_user.id: abort(403)
    db.session.delete(g)
    db.session.commit()
    flash('Goal deleted.', 'success')
    return redirect(url_for('goals'))


# ═══════════════════════════════════════════════════════════════════════════════
# RECURRING
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/recurring')
@login_required
def recurring_list():
    items = RecurringExpense.query.filter_by(user_id=current_user.id).order_by(RecurringExpense.next_date.asc()).all()
    tm = sum(r.amount * {'Daily': 30, 'Weekly': 4, 'Monthly': 1, 'Yearly': 1 / 12}.get(r.frequency, 1)
             for r in items if r.is_active)
    return render_template('recurring.html', items=items, total_monthly=round(tm, 2))

@app.route('/recurring/add', methods=['POST'])
@login_required
def add_recurring():
    t = request.form.get('title', '').strip()
    a = request.form.get('amount', 0, type=float)
    if t and a > 0:
        ds = request.form.get('next_date', '')
        nd = datetime.strptime(ds, '%Y-%m-%d').date() if ds else date.today()
        db.session.add(RecurringExpense(user_id=current_user.id, title=t, amount=a,
            category=request.form.get('category', 'Others'),
            frequency=request.form.get('frequency', 'Monthly'),
            payment_method=request.form.get('payment_method', 'Cash'), next_date=nd))
        db.session.commit()
        flash(f'Recurring "{t}" added!', 'success')
    return redirect(url_for('recurring_list'))

@app.route('/recurring/toggle/<int:rid>', methods=['POST'])
@login_required
def toggle_recurring(rid):
    r = RecurringExpense.query.get_or_404(rid)
    if r.user_id != current_user.id: abort(403)
    r.is_active = not r.is_active
    db.session.commit()
    flash(f'"{r.title}" {"activated" if r.is_active else "paused"}.', 'success')
    return redirect(url_for('recurring_list'))

@app.route('/recurring/delete/<int:rid>', methods=['POST'])
@login_required
def delete_recurring(rid):
    r = RecurringExpense.query.get_or_404(rid)
    if r.user_id != current_user.id: abort(403)
    db.session.delete(r)
    db.session.commit()
    flash('Removed.', 'success')
    return redirect(url_for('recurring_list'))


# ═══════════════════════════════════════════════════════════════════════════════
# NOTIFICATIONS
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/api/notifications')
@login_required
def get_notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.created_at.desc()).limit(20).all()
    return jsonify([{
        'id': n.id, 'title': n.title, 'message': n.message, 'icon': n.icon,
        'type': n.type, 'is_read': n.is_read,
        'time': n.created_at.strftime('%b %d, %H:%M')
    } for n in notifs])

@app.route('/api/notifications/read', methods=['POST'])
@login_required
def mark_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'ok': True})

@app.route('/api/notifications/clear', methods=['POST'])
@login_required
def clear_notifications():
    Notification.query.filter_by(user_id=current_user.id).delete()
    db.session.commit()
    return jsonify({'ok': True})


# ═══════════════════════════════════════════════════════════════════════════════
# PROFILE
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        act = request.form.get('action', '')
        if act == 'update_profile':
            un = request.form.get('username', '').strip()
            em = request.form.get('email', '').strip()
            cu = request.form.get('currency', '₹')
            if un and un != current_user.username:
                if User.query.filter_by(username=un).first():
                    flash('Username taken.', 'danger')
                    return redirect(url_for('profile'))
                current_user.username = un
            if em and em != current_user.email:
                if User.query.filter_by(email=em).first():
                    flash('Email in use.', 'danger')
                    return redirect(url_for('profile'))
                current_user.email = em
            current_user.currency = cu
            log_activity(current_user.id, 'Update Profile', 'Profile updated')
            db.session.commit()
            flash('Profile updated!', 'success')
        elif act == 'change_password':
            if not current_user.check_password(request.form.get('current_password', '')):
                flash('Current password incorrect.', 'danger')
            elif request.form.get('new_password', '') != request.form.get('confirm_new_password', ''):
                flash('New passwords do not match.', 'danger')
            elif len(request.form.get('new_password', '')) < 6:
                flash('Min 6 characters.', 'danger')
            else:
                current_user.set_password(request.form.get('new_password'))
                log_activity(current_user.id, 'Change Password', 'Password changed')
                db.session.commit()
                flash('Password changed!', 'success')
        elif act == 'delete_account':
            log_activity(current_user.id, 'Delete Account', 'Account deleted')
            db.session.delete(current_user)
            db.session.commit()
            logout_user()
            flash('Account deleted.', 'info')
            return redirect(url_for('login'))
        return redirect(url_for('profile'))

    te = Expense.query.filter_by(user_id=current_user.id).count()
    ts = db.session.query(func.sum(Expense.amount)).filter_by(user_id=current_user.id).scalar() or 0
    ti = db.session.query(func.sum(Income.amount)).filter_by(user_id=current_user.id).scalar() or 0
    logs = ActivityLog.query.filter_by(user_id=current_user.id).order_by(ActivityLog.created_at.desc()).limit(10).all()
    return render_template('profile.html', total_expenses=te, total_spent=ts,
                           total_income=ti, member_since=current_user.created_at.strftime('%B %d, %Y'),
                           activity_logs=logs)

@app.route('/api/toggle-theme', methods=['POST'])
@login_required
def toggle_theme():
    current_user.theme = 'light' if current_user.theme == 'dark' else 'dark'
    db.session.commit()
    return jsonify({'theme': current_user.theme})


# ═══════════════════════════════════════════════════════════════════════════════
# EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/export')
@login_required
def export_csv():
    exps = Expense.query.filter_by(user_id=current_user.id).order_by(Expense.date.desc()).all()
    si = io.StringIO()
    w = csv.writer(si)
    w.writerow(['Date', 'Title', 'Amount', 'Category', 'Payment Method', 'Notes', 'Recurring'])
    for e in exps:
        w.writerow([e.date.strftime('%Y-%m-%d'), e.title, e.amount, e.category, e.payment_method, e.notes,
                     'Yes' if e.is_recurring else 'No'])
    log_activity(current_user.id, 'Export CSV', f'{len(exps)} expenses exported')
    db.session.commit()
    return Response(si.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=expensetrack_export.csv'})


# ═══════════════════════════════════════════════════════════════════════════════
# ERROR HANDLERS
# ═══════════════════════════════════════════════════════════════════════════════

@app.errorhandler(403)
def forbidden(e):
    return render_template('errors/403.html'), 403

@app.errorhandler(404)
def not_found(e):
    return render_template('errors/404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('errors/500.html'), 500



# ═══════════════════════════════════════════════════════════════════════════════
# RUN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)
