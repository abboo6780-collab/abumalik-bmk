
from flask import Flask, request, redirect, render_template_string, session
from flask_socketio import SocketIO, join_room, emit
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.environ.get("BMK_SECRET", "change-this-development-key")
socketio = SocketIO(app)

def db():
    conn = sqlite3.connect("users.db")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL,
            recipient TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(messages)")]

    if "status" not in columns:
        conn.execute("ALTER TABLE messages ADD COLUMN status TEXT DEFAULT 'sent'")

    conn.commit()
    return conn

HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>أبو مالك BMK</title>
<style>
body {background:#e9f0ed;font-family:Arial;margin:0;text-align:center}
header {background:#075e46;color:white;padding:20px}
.box {background:white;margin:20px auto;padding:20px;
max-width:450px;border-radius:15px}
input,button {padding:12px;margin:7px;width:85%;
border-radius:8px;border:1px solid #ccc}
button {background:#087e5b;color:white;border:0}
a {color:#087e5b}
.msg {background:#e1f5e9;padding:10px;margin:8px;border-radius:10px}
</style>
</head>
<body>
<header>
<h1>أبو مالك BMK</h1>
<p>عالم التواصل والمحادثات</p>
</header>
<div class="box">
{% if not email %}
<h2>إنشاء حساب</h2>
<form action="/register" method="post">
<input name="email" type="email" placeholder="البريد الإلكتروني" required>
<input name="password" type="password" placeholder="كلمة المرور (8 أحرف على الأقل)" required>
<button>إنشاء حساب</button>
</form>
<hr>
<h2>تسجيل الدخول</h2>
<form action="/login" method="post">
<input name="email" type="email" placeholder="البريد الإلكتروني" required>
<input name="password" type="password" placeholder="كلمة المرور" required>
<button>دخول</button>
</form>
{% else %}
<h3>مرحباً {{ email }}</h3>
<a href="/logout">تسجيل الخروج</a>
<hr>
<h3>المستخدمون</h3>
{% for user in users %}
{% if user['email'] != email %}
<p><a href="/chat/{{ user['email'] }}">{{ user['email'] }}</a></p>
{% endif %}
{% endfor %}
{% endif %}
<p>{{ message }}</p>
</div>
</body>
</html>
"""

CHAT = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>محادثة BMK</title>
<style>
*{box-sizing:border-box}
body{font-family:Arial;background:#dce8e2;margin:0;text-align:center}
header{background:#075e46;color:white;padding:15px}
.box{background:#f7f9f7;max-width:500px;margin:15px auto;padding:15px;border-radius:14px}
#messages{height:350px;overflow-y:auto;text-align:right;padding:10px}
.msg{background:#fff;padding:12px;margin:10px 0;border-radius:12px 12px 12px 3px;text-align:right;box-shadow:0 1px 2px #bbb;overflow-wrap:anywhere}.mine{background:#d9fdd3;margin-right:35px;border-radius:12px 12px 3px 12px}.theirs{background:#fff;margin-left:35px}
input{width:70%;padding:12px;border:1px solid #ccc;border-radius:20px}
button{padding:12px 20px;background:#087e5b;color:white;border:0;border-radius:20px}
a{color:#087e5b}.tick{display:inline-block;margin:5px;color:#8696a0;font-weight:bold}.tick.read{color:#168bd2}.sent-time{display:block;font-size:11px;color:#777;margin-top:6px}
</style>
</head>
<body>
<header><h2>أبو مالك BMK</h2>
<p>محادثة مع {{ recipient }}</p></header>
<div class="box">
<a href="/">العودة للمستخدمين</a>
<div id="messages">
{% for m in history %}
<div class="msg {{ 'mine' if m['sender'] == email else 'theirs' }}"><b>{{ m['sender'] }}</b><br>{{ m['message'] }}
<small class="sent-time">{{ m['sent_at'] }}</small>
{% if m['sender'] == email %}<span class="tick {{ m['status'] }}" data-message-id="{{ m['id'] }}">{{ '✓' if m['status'] == 'sent' else '✓✓' }}</span>{% endif %}</div>
{% endfor %}
</div>
<input id="text" placeholder="اكتب رسالتك">
<button onclick="sendMessage()">إرسال</button>
<p id="status"></p>
</div>
<script src="https://cdn.socket.io/4.8.1/socket.io.min.js"></script>
<script>
const socket = io();
const recipient = {{ recipient|tojson }};
const myEmail = {{ email|tojson }};

socket.on("connect", () => {
    socket.emit("join");
    socket.emit("messages_read", {sender: recipient});
});

socket.on("new_message", data => {
    const box = document.getElementById("messages");
    const item = document.createElement("div");
    item.className = "msg " + (data.sender === myEmail ? "mine" : "theirs");

    const sender = document.createElement("b");
    sender.textContent = data.sender;
    const content = document.createElement("div");
    content.textContent = data.message;
    item.appendChild(sender);
    item.appendChild(content);

    const sentTime = document.createElement("small");
    sentTime.className = "sent-time";
    sentTime.textContent = data.sent_at || "";
    item.appendChild(sentTime);

    if (data.sender === myEmail) {
        const tick = document.createElement("span");
        tick.className = "tick sent";
        tick.dataset.messageId = data.id;
        tick.textContent = "✓";
        item.appendChild(tick);
    } else {
        socket.emit("message_delivered", {message_id: data.id});

        if (data.sender === recipient) {
            socket.emit("messages_read", {sender: data.sender});
        }
    }

    box.appendChild(item);
    box.scrollTop = box.scrollHeight;
});

socket.on("status_update", data => {
    const tick = document.querySelector(
        '[data-message-id="' + data.id + '"]'
    );
    if (tick) {
        tick.className = "tick " + data.status;
        tick.textContent = data.status === "sent" ? "✓" : "✓✓";
    }
});

function sendMessage() {
    const field = document.getElementById("text");
    const message = field.value.trim();
    if (!message) return;
    socket.emit("send_message", {
        recipient: recipient,
        message: message
    });
    field.value = "";
}
</script>
</body>
</html>
"""

@app.route("/")
def home():
    if not session.get("email"):
        return render_template_string(HTML, email=None,
                                      users=[], message=request.args.get("message", ""))
    conn = db()
    users = conn.execute("SELECT email FROM users").fetchall()
    conn.close()
    return render_template_string(HTML, email=session["email"],
                                  users=users, message="")

@app.route("/register", methods=["POST"])
def register():
    email = request.form["email"].strip().lower()
    password = request.form["password"]
    if len(password) < 8:
        return redirect("/?message=كلمة المرور قصيرة")
    conn = db()
    try:
        conn.execute("INSERT INTO users(email,password) VALUES (?,?)",
                     (email, generate_password_hash(password)))
        conn.commit()
        session["email"] = email
        return redirect("/")
    except sqlite3.IntegrityError:
        return redirect("/?message=البريد مسجل مسبقاً")
    finally:
        conn.close()

@app.route("/login", methods=["POST"])
def login():
    email = request.form["email"].strip().lower()
    conn = db()
    user = conn.execute("SELECT password FROM users WHERE email=?",
                        (email,)).fetchone()
    conn.close()
    if user and check_password_hash(user["password"], request.form["password"]):
        session["email"] = email
        return redirect("/")
    return redirect("/?message=بيانات الدخول غير صحيحة")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/chat/<recipient>")
def chat(recipient):
    if not session.get("email"):
        return redirect("/")
    conn = db()
    exists = conn.execute("SELECT id FROM users WHERE email=?",
                          (recipient,)).fetchone()
    if not exists or recipient == session["email"]:
        conn.close()
        return redirect("/")
    history = conn.execute("""
        SELECT id, sender, message, status,
        strftime('%d/%m/%Y %H:%M', created_at, '+3 hours') AS sent_at
        FROM messages
        WHERE (sender=? AND recipient=?)
        OR (sender=? AND recipient=?)
        ORDER BY id
    """, (session["email"], recipient, recipient, session["email"])).fetchall()
    conn.close()
    return render_template_string(CHAT, recipient=recipient,
                                   email=session["email"], history=history)

@socketio.on("join")
def on_join():
    if session.get("email"):
        join_room("user:" + session["email"])

@socketio.on("send_message")
def send_message(data):
    sender = session.get("email")
    if not sender:
        return
    recipient = str(data.get("recipient", "")).strip().lower()
    message = str(data.get("message", "")).strip()
    if not message or len(message) > 2000 or recipient == sender:
        return

    conn = db()
    exists = conn.execute("SELECT id FROM users WHERE email=?",
                          (recipient,)).fetchone()
    if not exists:
        conn.close()
        return

    cursor = conn.execute(
        "INSERT INTO messages(sender,recipient,message) VALUES (?,?,?)",
        (sender, recipient, message)
    )
    message_id = cursor.lastrowid
    sent_at = conn.execute(
        "SELECT strftime('%d/%m/%Y %H:%M', created_at, '+3 hours') FROM messages WHERE id=?",
        (message_id,)
    ).fetchone()[0]
    conn.commit()
    conn.close()

    result = {
        "id": message_id,
        "sender": sender,
        "message": message,
        "status": "sent",
        "sent_at": sent_at
    }
    emit("new_message", result, room="user:" + recipient)
    emit("new_message", result, room="user:" + sender)


@socketio.on("message_delivered")
def message_delivered(data):
    recipient = session.get("email")
    if not recipient:
        return

    try:
        message_id = int(data.get("message_id"))
    except (TypeError, ValueError):
        return

    conn = db()
    row = conn.execute(
        "SELECT sender FROM messages WHERE id=? AND recipient=?",
        (message_id, recipient)
    ).fetchone()

    if row:
        conn.execute(
            "UPDATE messages SET status='delivered' WHERE id=? AND status='sent'",
            (message_id,)
        )
        conn.commit()
        emit(
            "status_update",
            {"id": message_id, "status": "delivered"},
            room="user:" + row["sender"]
        )

    conn.close()

@socketio.on("messages_read")
def messages_read(data):
    recipient = session.get("email")
    if not recipient:
        return

    sender = str(data.get("sender", "")).strip().lower()
    if not sender or sender == recipient:
        return

    conn = db()
    rows = conn.execute(
        "SELECT id FROM messages WHERE sender=? AND recipient=? AND status!='read'",
        (sender, recipient)
    ).fetchall()

    conn.execute(
        "UPDATE messages SET status='read' WHERE sender=? AND recipient=?",
        (sender, recipient)
    )
    conn.commit()
    conn.close()

    for row in rows:
        emit(
            "status_update",
            {"id": row["id"], "status": "read"},
            room="user:" + sender
        )


if __name__ == "__main__":
    db().close()
    socketio.run(app, host="0.0.0.0", port=5000)

