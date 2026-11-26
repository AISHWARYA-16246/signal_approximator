"""All linear-algebra routines are implemented by hand (no np.fft / np.polynomial / np.trapz)."""
import numpy as np

N = 4001                                   # samples per signal
T = np.linspace(-np.pi, np.pi, N)          # common time grid [-pi, pi]
MAX_K = 50

def trapz(y, x):
    """Trapezoidal rule: sum of (y[i]+y[i+1])/2 * dx."""
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2.0)

def inner(f, g, x):
    """<f, g> = integral f(x) g(x) dx."""
    return trapz(f * g, x)

def fourier_basis(k, x):
    """1, cos x, sin x, cos 2x, sin 2x, ... (first k functions, orthogonal on [-pi, pi])."""
    B, names, m = [np.ones_like(x)], ["1"], 1
    while len(B) < k:
        B.append(np.cos(m * x)); names.append(f"cos({m}x)")
        if len(B) < k:
            B.append(np.sin(m * x)); names.append(f"sin({m}x)")
        m += 1
    return np.array(B), names

def legendre_basis(k, x):
    """P0=1, P1=x, (n+1)P_{n+1} = (2n+1) x P_n - n P_{n-1}  (orthogonal, NOT orthonormal, on [-1, 1])."""
    P = [np.ones_like(x), x.copy()]
    for n in range(1, k - 1):
        P.append(((2 * n + 1) * x * P[n] - n * P[n - 1]) / (n + 1))
    return np.array(P[:k]), [f"P{n}(x)" for n in range(k)]

def get_basis(basis, k):
    """Returns (functions, names, integration grid). Legendre lives on x = t/pi in [-1, 1]."""
    if basis == "fourier":
        B, names = fourier_basis(k, T); return B, names, T
    if basis == "legendre":
        x = T / np.pi
        B, names = legendre_basis(k, x); return B, names, x
    raise ValueError("basis must be 'fourier' or 'legendre'")

def project(y, basis, k):
    """c_i = <f, g_i> / <g_i, g_i>;  f_k = sum c_i g_i  (first k basis functions, in basis order)."""
    B, names, x = get_basis(basis, k)
    ips = np.array([inner(y, g, x) for g in B])
    norms = np.array([inner(g, g, x) for g in B])
    c = ips / norms
    return c, ips, c @ B, names

def rmse(f, fk):
    return float(np.sqrt(np.mean((f - fk) ** 2)))

def rmse_curve(y, basis, K):
    c, _, _, _ = project(y, basis, K)
    B, _, _ = get_basis(basis, K)
    approx, out = np.zeros_like(y), []
    for i in range(K):
        approx = approx + c[i] * B[i]
        out.append(rmse(y, approx))
    return out

def rank_by_magnitude(c):
    """Selection sort on |c_i| (analysis only; does NOT change the basis order). Returns rank (1 = largest)."""
    idx = list(range(len(c)))
    for i in range(len(idx)):
        m = max(range(i, len(idx)), key=lambda j: abs(c[idx[j]]))
        idx[i], idx[m] = idx[m], idx[i]
    rank = [0] * len(c)
    for pos, i in enumerate(idx):
        rank[i] = pos + 1
    return rank

def gram_schmidt(n, x):
    """Orthogonalise 1, x, x^2, ... : u_i = v_i - sum_j <u_i,u_j>/<u_j,u_j> u_j. Also tracks monomial coefficients."""
    ortho, coefs = [], []
    for i in range(n):
        u, c = x ** i, np.zeros(n)
        c[i] = 1.0
        for w, wc in zip(ortho, coefs):
            r = inner(u, w, x) / inner(w, w, x)
            u = u - r * w; c = c - r * wc
        ortho.append(u); coefs.append(c)
    return np.array(ortho), np.array(coefs)

def poly_str(c):
    terms = []
    for p in range(len(c) - 1, -1, -1):
        a = round(float(c[p]), 4)
        if a == 0: continue
        mono = "" if p == 0 else ("x" if p == 1 else f"x^{p}")
        terms.append(f"{a:g}{mono}" if mono == "" else (f"{a:g}{mono}" if abs(a) != 1 else ("-" if a < 0 else "") + mono))
    return " + ".join(terms).replace("+ -", "- ") or "0"

def make_signal(kind, amplitude, frequency):
    if kind == "square":
        return amplitude * np.sign(np.sin(frequency * T))
    if kind == "sawtooth":
        return amplitude * (2 * ((frequency * T / (2 * np.pi) + 0.5) % 1.0) - 1)
    raise ValueError("unknown signal type")

def gram_matrix(B, x):
    n = len(B)
    G = np.zeros((n, n))
    for i in range(n):
        for j in range(i, n):
            G[i, j] = G[j, i] = inner(B[i], B[j], x)
    return G
