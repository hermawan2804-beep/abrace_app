from flask import Flask, render_template, request, redirect, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
import shutil
from datetime import datetime


app = Flask(__name__)
app.secret_key = "secret123"

UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

print("DATABASE DI:", os.path.abspath("database.db"))

# ================= DATABASE =================
def init_db():
    conn = sqlite3.connect('database.db')

    conn.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        role TEXT
    )
    ''')

    conn.execute('''
    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        nama TEXT,
        tanggal_lahir TEXT,
        alamat TEXT,
        no_wa TEXT,
        bb REAL,
        tb REAL
    )
    ''')

    conn.execute('''
    CREATE TABLE IF NOT EXISTS media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        file TEXT,
        jenis TEXT,
        tanggal TEXT,
        bb REAL,
        tb REAL,
        catatan TEXT
    )
    ''')

    conn.commit()
    conn.close()

# ================= LOGIN =================
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = request.form["username"]
        pw = request.form["password"]

        conn = sqlite3.connect('database.db')
        data = conn.execute("SELECT * FROM users WHERE username=?", (user,)).fetchone()

        if data:
            if check_password_hash(data[2], pw):
                print("LOGIN BERHASIL")
                session["user"] = user
                session["role"] = data[3]
                return redirect("/dashboard")

        conn.close()

    return render_template("login.html")

# ================= DASHBOARD =================
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/")

    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row

    selected_user = request.args.get("user")

    # 🔥 ADMIN
    if session.get("role") == "admin":

        # ambil semua user untuk dropdown
        users = conn.execute("SELECT username FROM users").fetchall()

        # filter kalau dipilih
        if selected_user:
            patients = conn.execute("""
                SELECT patients.*, users.username 
                FROM patients
                LEFT JOIN users ON patients.user_id = users.username
                WHERE patients.user_id=?
            """, (selected_user,)).fetchall()
        else:
            patients = conn.execute("""
                SELECT patients.*, users.username 
                FROM patients
                LEFT JOIN users ON patients.user_id = users.username
            """).fetchall()

        # 🔥 statistik
        stats = conn.execute("""
            SELECT user_id, COUNT(*) as total
            FROM patients
            GROUP BY user_id
        """).fetchall()

    # 🔥 STAFF
    else:
        users = None
        stats = None

        patients = conn.execute("""
            SELECT * FROM patients WHERE user_id=?
        """, (session["user"],)).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        patients=patients,
        users=users,
        stats=stats,
        selected_user=selected_user
    )

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ================= ADD PATIENT =================
@app.route("/add_patient", methods=["GET", "POST"])
def add_patient():
    if request.method == "POST":
        conn = sqlite3.connect('database.db')

        conn.execute("""
        INSERT INTO patients (user_id, nama, tanggal_lahir, alamat, no_wa, bb, tb)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            session["user"],
            request.form["nama"],
            request.form["tanggal_lahir"],
            request.form["alamat"],
            request.form["no_wa"],
            request.form["bb"],
            request.form["tb"]
        ))

        conn.commit()
        conn.close()

        return redirect("/dashboard")

    return render_template("add_patient.html")

# ================= PATIENT DETAIL =================
@app.route("/patient/<int:id>")
def patient_detail(id):
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row

    patient = conn.execute(
        "SELECT * FROM patients WHERE id=?", (id,)
    ).fetchone()

    media = conn.execute("""
        SELECT * FROM media 
        WHERE patient_id=? 
        ORDER BY tanggal DESC
    """, (id,)).fetchall()

    conn.close()

    return render_template("patient_detail.html", patient=patient, media=media)

# ================= DELETE PATIENT =================
@app.route("/delete_patient/<int:id>")
def delete_patient(id):
    if "user" not in session:
        return redirect("/")

    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row

    patient = conn.execute(
        "SELECT * FROM patients WHERE id=?", (id,)
    ).fetchone()

    if not patient:
        return "Data tidak ditemukan"

    # 🔐 staff hanya boleh hapus miliknya
    if session.get("role") != "admin":
        if patient["user_id"] != session["user"]:
            return "Akses ditolak"

    conn.execute("DELETE FROM patients WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/dashboard")

# ================= UPLOAD =================
@app.route("/upload/<int:patient_id>", methods=["GET", "POST"])
def upload(patient_id):

    if request.method == "POST":
        file = request.files["file"]

        conn = sqlite3.connect('database.db')
        conn.row_factory = sqlite3.Row

        patient = conn.execute(
            "SELECT * FROM patients WHERE id=?", (patient_id,)
        ).fetchone()

        nama = patient["nama"].replace(" ", "_")

        folder = os.path.join(app.config['UPLOAD_FOLDER'], nama)
        os.makedirs(folder, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = file.filename.split('.')[-1]
        filename = f"{nama}_{timestamp}.{ext}"

        path = os.path.join(folder, filename)
        file.save(path)

        relative_path = f"{nama}/{filename}"

        conn.execute("""
INSERT INTO media (patient_id, file, jenis, tanggal, bb, tb, catatan)
VALUES (?, ?, ?, ?, ?, ?, ?)
""", (
    patient_id,
    relative_path,
    request.form.get("jenis"),
    request.form.get("tanggal"),
    request.form.get("bb"),
    request.form.get("tb"),
    request.form.get("catatan")
))

        conn.commit()
        conn.close()

        return redirect(f"/patient/{patient_id}")

    # 🔥 INI YANG FIX
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row

    patient = conn.execute(
        "SELECT * FROM patients WHERE id=?", (patient_id,)
    ).fetchone()

    conn.close()

    return render_template("upload_media.html", patient=patient)

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory('uploads', filename)

# ================= menu compare  =================

@app.route("/compare")
def compare():
    if "user" not in session:
        return redirect("/")

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row

    # ================= GET PARAM =================
    user_filter = request.args.get("user")
    keyword = request.args.get("q")
    selected_patient = request.args.get("patient_id")
    compare_ids = request.args.getlist("compare_ids")

    # ================= AMBIL PASIEN =================
    query = "SELECT * FROM patients WHERE 1=1"
    params = []

    # 🔐 STAFF → hanya miliknya
    if session.get("role") != "admin":
        query += " AND user_id=?"
        params.append(session["user"])

    # 👑 ADMIN → bisa filter user
    else:
        if user_filter:
            query += " AND user_id=?"
            params.append(user_filter)

    # 🔍 search nama
    if keyword:
        query += " AND nama LIKE ?"
        params.append(f"%{keyword}%")

    patients = conn.execute(query, params).fetchall()

    # ================= AMBIL DETAIL PASIEN =================
    patient = None
    media = []

    if selected_patient:

        # 🔐 SECURITY CHECK
        if session.get("role") != "admin":
            patient = conn.execute(
                "SELECT * FROM patients WHERE id=? AND user_id=?",
                (selected_patient, session["user"])
            ).fetchone()
        else:
            patient = conn.execute(
                "SELECT * FROM patients WHERE id=?",
                (selected_patient,)
            ).fetchone()

        if not patient:
            conn.close()
            return "Akses ditolak"

        # ambil semua media pasien
        media = conn.execute("""
            SELECT * FROM media
            WHERE patient_id=?
            ORDER BY tanggal DESC
        """, (selected_patient,)).fetchall()

    # ================= AMBIL DATA COMPARE =================
    selected_media = []

    if compare_ids:
        query = f"""
            SELECT * FROM media
            WHERE id IN ({','.join(['?']*len(compare_ids))})
        """
        selected_media = conn.execute(query, compare_ids).fetchall()

    # ================= USERS (ADMIN ONLY) =================
    users = None
    if session.get("role") == "admin":
        users = conn.execute("SELECT username FROM users").fetchall()

    conn.close()

    return render_template(
        "compare.html",
        patients=patients,
        patient=patient,
        media=media,
        users=users,
        selected_media=selected_media
    )

@app.route("/export_compare_pdf", methods=["POST"])
def export_compare_pdf():

    if "user" not in session:
        return redirect("/")

    compare_ids = request.form.getlist("compare_ids")

    if not compare_ids:
        return "Tidak ada data dipilih"

    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row

    # ================= AMBIL MEDIA =================
    media = []
    for cid in compare_ids:
        m = conn.execute("SELECT * FROM media WHERE id=?", (cid,)).fetchone()
        if m:
            media.append(m)

    if not media:
        return "Data media tidak ditemukan"

    # ================= AMBIL PATIENT =================
    patient_id = media[0]["patient_id"]

    patient = conn.execute(
        "SELECT * FROM patients WHERE id=?", (patient_id,)
    ).fetchone()

    if not patient:
        return "Pasien tidak ditemukan"

    conn.close()

    # ================= PDF =================
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4

    doc = SimpleDocTemplate("compare_report.pdf", pagesize=A4)
    styles = getSampleStyleSheet()

    elements = []

    # ================= HEADER =================
    logo_path = "static/logo.png"

    patient_info = [
        f"Nama: {patient['nama']}",
        f"Tanggal Lahir: {patient['tanggal_lahir']}",
        f"Alamat: {patient['alamat']}",
        f"No WA: {patient['no_wa']}",
        f"Berat Badan: {patient['bb']} kg",
        f"Tinggi Badan: {patient['tb']} cm",
    ]

    left_text = "<br/>".join(patient_info)
    left_para = Paragraph(f"<b>Pasien</b><br/>{left_text}", styles["Normal"])

    try:
        logo = Image(logo_path, width=100, height=100)
    except:
        logo = Paragraph("Logo", styles["Normal"])

    header_table = Table([[left_para, logo]], colWidths=[350, 150])

    elements.append(header_table)
    elements.append(Spacer(1, 20))

    # ================= MEDIA =================
    media_elements = []

    for m in media[:2]:
        img_path = os.path.join("uploads", m["file"])

        try:
            img = Image(img_path, width=220, height=320)
        except:
            img = Paragraph("Gambar tidak ditemukan", styles["Normal"])

        text = Paragraph(
            f"Tanggal: {m['tanggal']}<br/>BB: {m['bb']} kg | TB: {m['tb']} cm",
            styles["Normal"]
        )

        media_elements.append([img, text])

    if len(media_elements) == 1:
        media_elements.append(["", ""])

    compare_table = Table([
        [media_elements[0][0], media_elements[1][0]],
        [media_elements[0][1], media_elements[1][1]]
    ], colWidths=[250, 250])

    elements.append(compare_table)

    # ================= FOOTER =================
    elements.append(Spacer(1, 40))
    elements.append(
        Paragraph(f"Dibuat oleh: {session['user']}", styles["Normal"])
    )

    doc.build(elements)

    return send_from_directory(".", "compare_report.pdf", as_attachment=True)
# ================= USERS =================
@app.route("/users")
def users():
    if session.get("role") != "admin":
        return "Akses ditolak"

    conn = sqlite3.connect('database.db')
    users = conn.execute("SELECT * FROM users").fetchall()
    conn.close()

    return render_template("users.html", users=users)

@app.route("/add_user", methods=["POST"])
def add_user():
    conn = sqlite3.connect('database.db')

    conn.execute(
        "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
        (
            request.form["username"],
            generate_password_hash(request.form["password"]),
            request.form["role"]
        )
    )

    conn.commit()
    conn.close()

    return redirect("/users")

@app.route("/delete_user/<int:id>")
def delete_user(id):
    conn = sqlite3.connect('database.db')
    conn.execute("DELETE FROM users WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/users")

# ================= RUN =================
if __name__ == "__main__":
    os.makedirs("uploads", exist_ok=True)

    init_db()

    conn = sqlite3.connect('database.db')

    admin = conn.execute("SELECT * FROM users WHERE username='admin'").fetchone()

    if not admin:
        conn.execute("""
        INSERT INTO users (username, password, role)
        VALUES (?, ?, ?)
        """, ("admin", generate_password_hash("123"), "admin"))

        print("ADMIN DIBUAT: admin / 123")

    conn.commit()
    conn.close()

    app.run(debug=True)
    if __name__ == "__main__":
    app.run()