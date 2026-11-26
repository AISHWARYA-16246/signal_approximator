import json, re, sqlite3
import numpy as np
from flask import Flask, jsonify, request, render_template, g
import core

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
DB = "signals.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals(signal_id INTEGER PRIMARY KEY AUTOINCREMENT, signal_name TEXT, signal_type TEXT,
  sample_values BLOB, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS basis_sets(basis_id INTEGER PRIMARY KEY AUTOINCREMENT, basis_name TEXT, basis_type TEXT, interval TEXT);
CREATE TABLE IF NOT EXISTS approximations(approximation_id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id INTEGER, basis_id INTEGER,
  number_of_terms INTEGER, coefficients TEXT, approximation_data BLOB, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS errors(error_id INTEGER PRIMARY KEY AUTOINCREMENT, approximation_id INTEGER, number_of_terms INTEGER,
  rmse REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""

def init_db():
    con = sqlite3.connect(DB); con.executescript(SCHEMA)
    if not con.execute("SELECT COUNT(*) FROM basis_sets").fetchone()[0]:
        con.executemany("INSERT INTO basis_sets(basis_name,basis_type,interval) VALUES(?,?,?)",
                        [("Fourier", "fourier", "[-pi, pi]"), ("Legendre", "legendre", "[-1, 1]")])
    if not con.execute("SELECT COUNT(*) FROM signals").fetchone()[0]:
        for t in ("square", "sawtooth"):
            con.execute("INSERT INTO signals(signal_name,signal_type,sample_values) VALUES(?,?,?)",
                        (f"{t.title()} wave (A=1, f=1)", t, core.make_signal(t, 1, 1).tobytes()))
    con.commit(); con.close()

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def err(msg, code=400):
    return jsonify(error=msg), code

def load_signal(sid):
    row = db().execute("SELECT * FROM signals WHERE signal_id=?", (sid,)).fetchone()
    if row is None: return None, None
    return row, np.frombuffer(row["sample_values"], dtype=np.float64).copy()

def add_signal(name, kind, y):
    cur = db().execute("INSERT INTO signals(signal_name,signal_type,sample_values) VALUES(?,?,?)", (name, kind, y.tobytes()))
    db().commit(); return cur.lastrowid

# ---------- pages ----------
for path, tpl in {"": "index", "generator": "generator", "lab": "lab", "error": "error",
                  "orthogonality": "ortho", "theory": "theory"}.items():
    app.add_url_rule("/" + path, tpl, (lambda t: lambda: render_template(t + ".html"))(tpl))

# ---------- signals ----------
@app.get("/api/signals")
def signals():
    rows = db().execute("SELECT signal_id, signal_name, signal_type FROM signals ORDER BY signal_id").fetchall()
    return jsonify([dict(r) for r in rows])

@app.post("/api/signals/generate")
def generate():
    d = request.get_json(force=True)
    try:
        kind, A, f = d["type"], float(d["amplitude"]), float(d["frequency"])
    except (KeyError, ValueError, TypeError):
        return err("Provide type, amplitude and frequency.")
    if kind not in ("square", "sawtooth"): return err("Type must be square or sawtooth.")
    if not (0 < abs(A) <= 1000) or not (0 < f <= 20): return err("Amplitude must be 0 < |A| <= 1000 and frequency 0 < f <= 20.")
    y = core.make_signal(kind, A, f)
    sid = add_signal(f"{kind.title()} wave (A={A:g}, f={f:g})", kind, y)
    return jsonify(signal_id=sid, t=core.T.tolist(), y=y.tolist())

@app.post("/api/signals/upload")
def upload():
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith(".csv"): return err("Upload a .csv file.")
    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return err("File is not valid UTF-8 text.")
    vals = []
    for n, line in enumerate(text.splitlines()):
        toks = [t for t in re.split(r"[,;\s]+", line.strip()) if t]
        if not toks: continue
        try:
            vals.append(float(toks[-1]))          # last column = sample value
        except ValueError:
            if n == 0: continue                    # header row
            return err(f"Line {n + 1}: '{toks[-1]}' is not a number.")
    v = np.array(vals)
    if len(v) < 8: return err("Need at least 8 numeric samples.")
    if not np.all(np.isfinite(v)): return err("File contains NaN or infinite values.")
    y = np.interp(np.linspace(0, 1, core.N), np.linspace(0, 1, len(v)), v)   # resample onto the common grid
    sid = add_signal(f"Uploaded: {file.filename[:40]} ({len(v)} samples)", "uploaded", y)
    return jsonify(signal_id=sid, t=core.T.tolist(), y=y.tolist())

@app.get("/api/signals/<int:sid>")
def get_signal(sid):
    row, y = load_signal(sid)
    if row is None: return err("Signal not found.", 404)
    return jsonify(t=core.T.tolist(), y=y.tolist())

# ---------- approximation ----------
@app.post("/api/approximate")
def approximate():
    d = request.get_json(force=True)
    row, y = load_signal(d.get("signal_id"))
    basis = d.get("basis")
    if row is None: return err("Signal not found.", 404)
    if basis not in ("fourier", "legendre"): return err("Unknown basis.")
    try: k = int(d.get("k"))
    except (TypeError, ValueError): return err("k must be an integer.")
    if not 1 <= k <= core.MAX_K: return err(f"k must be between 1 and {core.MAX_K}.")
    c, ips, approx, names = core.project(y, basis, k)
    e = rmse_val = core.rmse(y, approx)
    if d.get("save"):
        b = db().execute("SELECT basis_id FROM basis_sets WHERE basis_type=?", (basis,)).fetchone()[0]
        cur = db().execute("INSERT INTO approximations(signal_id,basis_id,number_of_terms,coefficients,approximation_data) VALUES(?,?,?,?,?)",
                           (row["signal_id"], b, k, json.dumps(c.tolist()), approx.tobytes()))
        db().execute("INSERT INTO errors(approximation_id,number_of_terms,rmse) VALUES(?,?,?)", (cur.lastrowid, k, rmse_val))
        db().commit()
    return jsonify(t=core.T.tolist(), original=y.tolist(), approximation=approx.tolist(), error=(y - approx).tolist(),
                   rmse=rmse_val, names=names, coefficients=c.tolist(), inner_products=ips.tolist(),
                   rank=core.rank_by_magnitude(c))

@app.post("/api/error_analysis")
def error_analysis():
    d = request.get_json(force=True)
    row, y = load_signal(d.get("signal_id"))
    if row is None: return err("Signal not found.", 404)
    K = 30
    curves = {b: core.rmse_curve(y, b, K) for b in ("fourier", "legendre")}
    table = [{"k": k, "fourier": curves["fourier"][k - 1], "legendre": curves["legendre"][k - 1]} for k in (1, 2, 3, 5, 10, 15, 20)]
    return jsonify(ks=list(range(1, K + 1)), curves=curves, table=table)

# ---------- orthogonality ----------
@app.post("/api/orthogonality")
def orthogonality():
    d = request.get_json(force=True)
    try: n, tol = int(d.get("n", 6)), float(d.get("tol", 1e-3))
    except (TypeError, ValueError): return err("Invalid n or tolerance.")
    if not 2 <= n <= 12: return err("n must be between 2 and 12.")
    B, names, x = core.get_basis(d.get("basis"), n)
    G = core.gram_matrix(B, x)
    diag = np.sqrt(np.diag(G))
    normed = G / np.outer(diag, diag)             # scale-free so one tolerance fits every pair
    pairs = [{"pair": f"{names[i]}, {names[j]}", "inner": G[i, j], "ok": bool(abs(normed[i, j]) < tol)}
             for i in range(n) for j in range(i + 1, n)]
    return jsonify(names=names, matrix=G.tolist(), pairs=pairs, all_orthogonal=all(p["ok"] for p in pairs),
                   orthonormal=bool(np.allclose(np.diag(G), 1, atol=tol)), tol=tol)

@app.post("/api/gram_schmidt")
def gram_schmidt():
    n = int(request.get_json(force=True).get("n", 5))
    if not 2 <= n <= 8: return err("n must be between 2 and 8.")
    x = core.T / np.pi
    U, C = core.gram_schmidt(n, x)
    P, _ = core.legendre_basis(n, x)
    scale = P[:, -1] / U[:, -1]                   # compare at x = 1 (monic -> standard Legendre)
    diff = float(max(np.max(np.abs(U[i] * scale[i] - P[i])) for i in range(n)))
    return jsonify(x=x.tolist(), curves=U.tolist(), polys=[core.poly_str(c) for c in C], matrix=core.gram_matrix(U, x).tolist(),
                   scales=scale.tolist(), max_diff_vs_legendre=diff)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
