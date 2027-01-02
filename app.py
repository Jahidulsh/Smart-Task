from flask import Flask, request, jsonify, render_template, session, redirect, url_for, abort
from flask_mysqldb import MySQL
from MySQLdb import IntegrityError
from apscheduler.schedulers.background import BackgroundScheduler
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from functools import wraps
import os

from dotenv import load_dotenv

load_dotenv()  # read settings from the .env file

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or os.urandom(32)

# --- MySQL config (XAMPP default) ---
app.config['MYSQL_HOST'] = os.environ.get('MYSQL_HOST', 'localhost')
app.config['MYSQL_USER'] = os.environ.get('MYSQL_USER', 'root')
app.config['MYSQL_PASSWORD'] = os.environ.get('MYSQL_PASSWORD', '')  # empty by default in XAMPP
app.config['MYSQL_DB'] = os.environ.get('MYSQL_DB', 'smarttask_db')
app.config['MYSQL_PORT'] = int(os.environ.get('MYSQL_PORT', '3306'))

mysql = MySQL(app)
VALID_STATUSES = ['pending', 'missed', 'completed']

# --- Scheduler Setup ---
scheduler = BackgroundScheduler()
scheduler.start()

def check_and_send_reminders():
    with app.app_context():
        cur = mysql.connection.cursor()
        now = datetime.now()
        print(f"[Scheduler] Checking at {now}")
        try:
            cur.execute(
                "SELECT id, task_name FROM tasks WHERE status='pending' AND reminder_sent=FALSE AND task_datetime <= %s",
                (now,)
            )
            tasks = cur.fetchall()
            for task_id, task_name in tasks:
                print(f"🔔 Reminder: '{task_name}' is due!")
                cur.execute("UPDATE tasks SET reminder_sent=TRUE WHERE id=%s", (task_id,))
            mysql.connection.commit()
        except Exception as e:
            print(f"[Scheduler Error]: {e}")
        finally:
            cur.close()

scheduler.add_job(check_and_send_reminders, 'interval', minutes=1)

# --- Admin Decorator ---
def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('is_admin') is None:
            cur = mysql.connection.cursor()
            cur.execute("SELECT is_admin FROM users WHERE id=%s", (session['user_id'],))
            user = cur.fetchone()
            cur.close()
            if not user or not user[0]:
                abort(403)
            session['is_admin'] = bool(user[0])
        elif not session.get('is_admin'):
            abort(403)
        return func(*args, **kwargs)
    return wrapper

# --- Ensure Admin Exists ---
def ensure_admin_user():
    with app.app_context():
        cur = mysql.connection.cursor()
        cur.execute("SELECT id FROM users WHERE is_admin=TRUE LIMIT 1")
        admin = cur.fetchone()
        if not admin:
            admin_password = os.environ.get('ADMIN_PASSWORD')
            if not admin_password:
                print("[Setup] No admin account yet. Set ADMIN_PASSWORD in .env and restart.")
                cur.close()
                return
            password_hash = generate_password_hash(admin_password)
            cur.execute("INSERT INTO users (username, password_hash, is_admin) VALUES (%s, %s, TRUE)", ("admin", password_hash))
            mysql.connection.commit()
            print("[Setup] Admin user created: username=admin")
        cur.close()

# --- Routes ---
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT is_admin FROM users WHERE id=%s", (session['user_id'],))
    user = cur.fetchone()
    cur.close()
    if user and user[0]:
        return redirect(url_for('admin_dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        if not username or not password:
            return jsonify({'error': 'Invalid credentials'}), 401

        cur = mysql.connection.cursor()
        cur.execute("SELECT id, password_hash, is_admin FROM users WHERE username=%s", (username,))
        user = cur.fetchone()
        cur.close()

        if user and check_password_hash(user[1], password):
            session['user_id'] = user[0]
            session['username'] = username
            session['is_admin'] = bool(user[2])
            if user[2]:
                return jsonify({'message': 'Admin login successful', 'redirect': '/admin/dashboard'}), 200
            return jsonify({'message': 'Login successful', 'redirect': '/'}), 200
        return jsonify({'error': 'Invalid credentials'}), 401
    return render_template('interface.html')

@app.route('/signup', methods=['POST'])
def signup():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    password_hash = generate_password_hash(password)
    try:
        cur = mysql.connection.cursor()
        cur.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)", (username, password_hash))
        mysql.connection.commit()
        cur.close()
        return jsonify({'message': 'Signup successful'}), 201
    except IntegrityError:
        return jsonify({'error': 'This user name is already taken'}), 409
    except Exception:
        return jsonify({'error': 'Could not create the account'}), 500

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- Tasks ---
@app.route('/tasks', methods=['GET', 'POST'])
def tasks():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    cur = mysql.connection.cursor()
    user_id = session['user_id']

    if request.method == 'POST':
        data = request.get_json()
        task_name = data.get('task_name')
        task_datetime_str = data.get('task_datetime')
        is_recurring = data.get('is_recurring', False)
        status = data.get('status', 'pending')
        if not task_name or not task_datetime_str or status not in VALID_STATUSES:
            return jsonify({'error': 'All fields required'}), 400
        try:
            task_datetime = datetime.strptime(task_datetime_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            return jsonify({'error': 'Invalid datetime format'}), 400
        try:
            cur.execute(
                "INSERT INTO tasks (task_name, task_datetime, is_recurring, status, reminder_sent, user_id) VALUES (%s, %s, %s, %s, FALSE, %s)",
                (task_name, task_datetime, is_recurring, status, user_id)
            )
            mysql.connection.commit()
            return jsonify({'message': 'Task added'}), 201
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            cur.close()

    try:
        cur.execute("SELECT id, task_name, task_datetime, status, is_recurring FROM tasks WHERE user_id=%s ORDER BY task_datetime", (user_id,))
        tasks = cur.fetchall()
    except Exception as e:
        cur.close()
        return jsonify({'error': str(e)}), 500
    cur.close()

    return jsonify([
        {
            'id': t[0],
            'task_name': t[1],
            'task_datetime': t[2].strftime("%Y-%m-%d %H:%M"),
            'status': t[3],
            'is_recurring': bool(t[4])
        } for t in tasks
    ])

@app.route('/tasks/<int:task_id>', methods=['PUT', 'DELETE'])
def update_delete_task(task_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    cur = mysql.connection.cursor()
    user_id = session['user_id']

    if request.method == 'PUT':
        data = request.get_json()
        task_name = data.get('task_name')
        task_datetime_str = data.get('task_datetime')
        status = data.get('status')
        is_recurring = data.get('is_recurring')
        if not all([task_name, task_datetime_str, status]) or is_recurring is None:
            return jsonify({'error': 'All fields required'}), 400
        if status not in VALID_STATUSES:
            return jsonify({'error': 'Invalid status'}), 400
        try:
            task_datetime = datetime.strptime(task_datetime_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            return jsonify({'error': 'Invalid datetime format'}), 400
        try:
            cur.execute(
                """UPDATE tasks SET task_name=%s, task_datetime=%s, status=%s, is_recurring=%s, reminder_sent=FALSE
                   WHERE id=%s AND user_id=%s""",
                (task_name, task_datetime, status, is_recurring, task_id, user_id)
            )
            mysql.connection.commit()
            return jsonify({'message': 'Task updated'})
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            cur.close()

    if request.method == 'DELETE':
        try:
            cur.execute("DELETE FROM tasks WHERE id=%s AND user_id=%s", (task_id, user_id))
            mysql.connection.commit()
            return jsonify({'message': 'Task deleted'})
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            cur.close()

# --- Feedback ---
@app.route('/feedback', methods=['POST'])
def feedback():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.get_json()
    feedback_text = (data.get('feedback') or '').strip()
    if not feedback_text:
        return jsonify({'error': 'Feedback cannot be empty'}), 400
    try:
        cur = mysql.connection.cursor()
        cur.execute("INSERT INTO feedback (user_id, feedback_text) VALUES (%s, %s)", (session['user_id'], feedback_text))
        mysql.connection.commit()
        cur.close()
        return jsonify({'message': 'Feedback saved'}), 201
    except Exception:
        return jsonify({'error': 'Database error'}), 500

@app.route('/feedback/all', methods=['GET'])
def all_feedback():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    cur = mysql.connection.cursor()
    try:
        cur.execute("SELECT f.id, f.feedback_text, u.username, f.user_id FROM feedback f JOIN users u ON f.user_id=u.id ORDER BY f.id DESC")
        feedbacks = cur.fetchall()
        return jsonify([{'id': f[0], 'feedback_text': f[1], 'username': f[2], 'user_id': f[3]} for f in feedbacks])
    finally:
        cur.close()

@app.route('/feedback/<int:feedback_id>', methods=['DELETE'])
def delete_feedback(feedback_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    cur = mysql.connection.cursor()
    try:
        cur.execute("DELETE FROM feedback WHERE id=%s AND user_id=%s", (feedback_id, session['user_id']))
        mysql.connection.commit()
        if not cur.rowcount:
            return jsonify({'error': 'You can delete only your own feedback'}), 403
        return jsonify({'message': 'Feedback deleted'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cur.close()

# --- User Profile ---
@app.route('/user/profile', methods=['GET'])
def user_profile():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user_id = session['user_id']
    cur = mysql.connection.cursor()
    try:
        cur.execute("SELECT username, email, date_of_birth, age FROM users WHERE id=%s", (user_id,))
        user = cur.fetchone()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        return jsonify({
            'username': user[0],
            'email': user[1] or '',
            'date_of_birth': user[2].strftime("%Y-%m-%d") if user[2] else '',
            'age': user[3] or ''
        })
    finally:
        cur.close()

@app.route('/user/profile/update', methods=['POST'])
def update_profile():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.get_json()
    email = data.get('email') or None
    date_of_birth = data.get('date_of_birth')
    age = data.get('age')
    try:
        dob = datetime.strptime(date_of_birth, "%Y-%m-%d") if date_of_birth else None
    except ValueError:
        return jsonify({'error': 'Invalid date format'}), 400
    try:
        age = int(age) if age not in (None, '') else None
    except (TypeError, ValueError):
        return jsonify({'error': 'Age must be a number'}), 400
    cur = mysql.connection.cursor()
    try:
        cur.execute("UPDATE users SET email=%s, date_of_birth=%s, age=%s WHERE id=%s", (email, dob, age, session['user_id']))
        mysql.connection.commit()
        return jsonify({'message': 'Profile updated successfully'}), 200
    finally:
        cur.close()

# --- Admin Dashboard ---
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/admin/tasks', methods=['GET', 'PUT', 'DELETE'])
@admin_required
def admin_tasks():
    cur = mysql.connection.cursor()
    if request.method == 'GET':
        cur.execute("SELECT t.id, t.task_name, t.task_datetime, t.status, u.username FROM tasks t JOIN users u ON t.user_id=u.id ORDER BY t.task_datetime")
        tasks = cur.fetchall()
        cur.close()
        return jsonify([{'id': t[0], 'task_name': t[1], 'task_datetime': t[2].strftime("%Y-%m-%d %H:%M"), 'status': t[3], 'username': t[4]} for t in tasks])
    if request.method == 'PUT':
        data = request.get_json()
        task_id = data.get('id')
        task_name = data.get('task_name')
        task_datetime_str = data.get('task_datetime')
        status = data.get('status')
        try:
            task_datetime = datetime.strptime(task_datetime_str or '', "%Y-%m-%dT%H:%M")
        except ValueError:
            cur.close()
            return jsonify({'error': 'Invalid datetime format'}), 400
        if not task_name or status not in VALID_STATUSES:
            cur.close()
            return jsonify({'error': 'Invalid name or status'}), 400
        try:
            cur.execute("UPDATE tasks SET task_name=%s, task_datetime=%s, status=%s WHERE id=%s", (task_name, task_datetime, status, task_id))
            mysql.connection.commit()
            return jsonify({'message': 'Task updated'})
        finally:
            cur.close()
    if request.method == 'DELETE':
        task_id = request.args.get('id')
        try:
            cur.execute("DELETE FROM tasks WHERE id=%s", (task_id,))
            mysql.connection.commit()
            return jsonify({'message': 'Task deleted'})
        finally:
            cur.close()

@app.route('/admin/feedback', methods=['GET'])
@admin_required
def admin_feedback():
    cur = mysql.connection.cursor()
    try:
        cur.execute("SELECT f.id, f.feedback_text, f.created_at, u.username FROM feedback f JOIN users u ON f.user_id=u.id ORDER BY f.created_at DESC")
        feedbacks = cur.fetchall()
        return jsonify([{'id': f[0], 'feedback_text': f[1], 'created_at': f[2].strftime("%Y-%m-%d %H:%M"), 'username': f[3]} for f in feedbacks])
    finally:
        cur.close()

@app.route('/admin/users', methods=['GET', 'DELETE'])
@admin_required
def admin_users():
    cur = mysql.connection.cursor()
    if request.method == 'GET':
        cur.execute("SELECT id, username, is_admin FROM users ORDER BY username")
        users = cur.fetchall()
        cur.close()
        return jsonify([{'id': u[0], 'username': u[1], 'is_admin': u[2]} for u in users])
    if request.method == 'DELETE':
        user_id = request.args.get('id')
        if user_id == str(session['user_id']):
            cur.close()
            return jsonify({'error': 'You cannot delete your own admin account'}), 400
        try:
            cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
            mysql.connection.commit()
            return jsonify({'message': 'User deleted'})
        finally:
            cur.close()

# --- Run App ---
if __name__ == '__main__':
    with app.app_context():
        ensure_admin_user()
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
