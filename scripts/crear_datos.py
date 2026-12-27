"""Genera la base de ejemplo (SQLite) de una tienda de tecnología FICTICIA.

Datos 100% inventados con una semilla fija: siempre se genera la misma base, así las
preguntas de evaluación (evals/) tienen respuestas exactas y repetibles.

Uso (desde la raíz del repo):  python scripts/crear_datos.py [ruta]   (por defecto datos/tienda.db)
"""
import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

RUTA_POR_DEFECTO = Path(__file__).resolve().parents[1] / "datos" / "tienda.db"

ESQUEMA = """
CREATE TABLE categorias (
    id      INTEGER PRIMARY KEY,
    nombre  TEXT NOT NULL UNIQUE
);
CREATE TABLE productos (
    id            INTEGER PRIMARY KEY,
    nombre        TEXT NOT NULL,
    marca         TEXT NOT NULL,
    categoria_id  INTEGER NOT NULL REFERENCES categorias(id),
    precio        REAL NOT NULL,     -- precio de lista en soles (S/)
    costo         REAL NOT NULL,     -- costo unitario en soles (S/)
    stock         INTEGER NOT NULL
);
CREATE TABLE vendedores (
    id      INTEGER PRIMARY KEY,
    nombre  TEXT NOT NULL,
    sede    TEXT NOT NULL            -- ciudad de la tienda
);
CREATE TABLE clientes (
    id              INTEGER PRIMARY KEY,
    nombre          TEXT NOT NULL,
    tipo            TEXT NOT NULL CHECK (tipo IN ('persona', 'empresa')),
    ciudad          TEXT NOT NULL,
    fecha_registro  TEXT NOT NULL    -- AAAA-MM-DD
);
CREATE TABLE ventas (
    id           INTEGER PRIMARY KEY,
    fecha        TEXT NOT NULL,      -- AAAA-MM-DD
    cliente_id   INTEGER NOT NULL REFERENCES clientes(id),
    vendedor_id  INTEGER REFERENCES vendedores(id),  -- NULL en ventas web
    canal        TEXT NOT NULL CHECK (canal IN ('tienda', 'web')),
    estado       TEXT NOT NULL CHECK (estado IN ('pagada', 'pendiente', 'anulada'))
);
CREATE TABLE detalle_ventas (
    id               INTEGER PRIMARY KEY,
    venta_id         INTEGER NOT NULL REFERENCES ventas(id),
    producto_id      INTEGER NOT NULL REFERENCES productos(id),
    cantidad         INTEGER NOT NULL,
    precio_unitario  REAL NOT NULL,  -- precio cobrado (puede tener descuento)
    descuento        REAL NOT NULL DEFAULT 0  -- 0.05 = 5 %
);
CREATE INDEX ix_ventas_fecha ON ventas(fecha);
CREATE INDEX ix_detalle_venta ON detalle_ventas(venta_id);
"""

# (categoría, [(producto, marca, precio)])
CATALOGO = [
    ("Laptops", [("Laptop Ultraligera 14", "Nébula", 3899), ("Laptop Gamer 16", "Titán", 6499),
                 ("Laptop Oficina 15", "Nébula", 2299), ("Laptop Estudiante 14", "Aria", 1799)]),
    ("Monitores", [("Monitor 24 FHD", "Visto", 549), ("Monitor 27 QHD", "Visto", 1199),
                   ("Monitor 34 Curvo", "Titán", 1999)]),
    ("Impresoras", [("Impresora Tinta Continua", "Plumo", 799), ("Impresora Láser B/N", "Plumo", 649),
                    ("Multifuncional Láser Color", "Plumo", 1899)]),
    ("Accesorios", [("Mouse Inalámbrico", "Aria", 59), ("Teclado Mecánico", "Titán", 289),
                    ("Audífonos Bluetooth", "Aria", 199), ("Webcam Full HD", "Visto", 229),
                    ("Mochila para Laptop", "Nébula", 149)]),
    ("Almacenamiento", [("Disco SSD 1 TB", "Rocca", 349), ("Disco Externo 2 TB", "Rocca", 329),
                        ("Memoria USB 128 GB", "Rocca", 49)]),
    ("Redes", [("Router Wi-Fi 6", "Enlace", 399), ("Switch 8 puertos", "Enlace", 189),
               ("Repetidor Wi-Fi", "Enlace", 129)]),
]
CIUDADES = ["Lima", "Lima", "Lima", "Arequipa", "Trujillo", "Cusco", "Piura", "Chiclayo"]
SEDES = ["Lima", "Lima", "Arequipa", "Trujillo"]
NOMBRES = ["Ana", "Luis", "María", "José", "Rosa", "Carlos", "Lucía", "Jorge", "Elena", "Diego",
           "Carmen", "Miguel", "Sofía", "Pedro", "Valeria", "Andrés", "Paola", "Raúl"]
APELLIDOS = ["Quispe", "Flores", "Rojas", "Huamán", "Torres", "Vargas", "Castillo", "Mendoza",
             "Chávez", "Ramos", "Salazar", "Paredes"]
EMPRESAS = ["Inversiones", "Corporación", "Comercial", "Servicios", "Distribuidora", "Consultora"]
RUBROS = ["Andina", "del Sur", "Pacífico", "Norte", "Lima Centro", "Integral", "Global", "Altiplano",
          "Amazónica", "Costa Verde", "Los Andes", "del Valle"]
SUFIJOS = ["S.A.C.", "E.I.R.L.", "S.A.", "S.R.L."]

INICIO = date(2025, 1, 1)
FIN = date(2026, 11, 30)
# Peso por mes: diciembre (campaña navideña) y marzo (regreso a clases) venden más.
ESTACIONALIDAD = {1: 0.8, 2: 0.85, 3: 1.3, 4: 0.9, 5: 0.95, 6: 0.9, 7: 1.1, 8: 0.95, 9: 0.9,
                  10: 1.0, 11: 1.15, 12: 1.6}


def crear(ruta: Path = RUTA_POR_DEFECTO) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists():
        ruta.unlink()
    rnd = random.Random(2026)
    con = sqlite3.connect(ruta)
    try:
        con.executescript(ESQUEMA)

        productos = []  # (id, categoria, precio)
        for cat_id, (categoria, items) in enumerate(CATALOGO, start=1):
            con.execute("INSERT INTO categorias (id, nombre) VALUES (?, ?)", (cat_id, categoria))
            for nombre, marca, precio in items:
                costo = round(precio * rnd.uniform(0.62, 0.78), 2)
                cur = con.execute(
                    "INSERT INTO productos (nombre, marca, categoria_id, precio, costo, stock) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (nombre, marca, cat_id, precio, costo, rnd.randint(0, 120)),
                )
                productos.append((cur.lastrowid, categoria, precio))

        vendedores = []
        for i in range(1, 9):
            sede = SEDES[(i - 1) % len(SEDES)]
            con.execute("INSERT INTO vendedores (id, nombre, sede) VALUES (?, ?, ?)",
                        (i, f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)}", sede))
            vendedores.append((i, sede))

        clientes = []
        usados = set()  # nombres únicos: dos clientes con el mismo nombre confunden cualquier análisis
        for i in range(1, 301):
            while True:
                if rnd.random() < 0.25:
                    tipo, nombre = "empresa", f"{rnd.choice(EMPRESAS)} {rnd.choice(RUBROS)} {rnd.choice(SUFIJOS)}"
                else:
                    tipo, nombre = "persona", f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)} {rnd.choice(APELLIDOS)}"
                if nombre not in usados:
                    usados.add(nombre)
                    break
            registro = INICIO - timedelta(days=200) + timedelta(days=rnd.randint(0, 600))
            con.execute("INSERT INTO clientes (id, nombre, tipo, ciudad, fecha_registro) VALUES (?, ?, ?, ?, ?)",
                        (i, nombre, tipo, rnd.choice(CIUDADES), min(registro, FIN).isoformat()))
            clientes.append((i, tipo))

        dias = (FIN - INICIO).days + 1
        venta_id = 0
        for d in range(dias):
            dia = INICIO + timedelta(days=d)
            # El 2026 crece ~15 % respecto al 2025; el canal web gana peso con el tiempo.
            crecimiento = 1.15 if dia.year == 2026 else 1.0
            esperado = 4.3 * ESTACIONALIDAD[dia.month] * crecimiento * (0.6 if dia.weekday() == 6 else 1.0)
            for _ in range(_poisson(rnd, esperado)):
                venta_id += 1
                cliente_id, tipo = rnd.choice(clientes)
                peso_web = 0.25 + 0.15 * (d / dias)
                canal = "web" if rnd.random() < peso_web else "tienda"
                vendedor_id = rnd.choice(vendedores)[0] if canal == "tienda" else None
                estado = rnd.choices(["pagada", "pendiente", "anulada"], weights=[88, 7, 5])[0]
                con.execute(
                    "INSERT INTO ventas (id, fecha, cliente_id, vendedor_id, canal, estado) VALUES (?, ?, ?, ?, ?, ?)",
                    (venta_id, dia.isoformat(), cliente_id, vendedor_id, canal, estado),
                )
                # Las empresas compran más unidades; marzo empuja laptops (regreso a clases).
                for producto_id, categoria, precio in rnd.sample(productos, k=rnd.choices([1, 2, 3], [60, 30, 10])[0]):
                    if categoria == "Laptops" and dia.month == 3 and rnd.random() < 0.3:
                        cantidad = 2
                    else:
                        cantidad = rnd.randint(1, 5) if tipo == "empresa" else rnd.choices([1, 2], [85, 15])[0]
                    descuento = rnd.choices([0, 0.05, 0.10], [75, 18, 7])[0]
                    con.execute(
                        "INSERT INTO detalle_ventas (venta_id, producto_id, cantidad, precio_unitario, descuento) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (venta_id, producto_id, cantidad, round(precio * (1 - descuento), 2), descuento),
                    )
        con.commit()
    finally:
        con.close()
    return ruta


def _poisson(rnd: random.Random, media: float) -> int:
    """Cantidad de ventas en un día (distribución de Poisson, método de Knuth)."""
    limite, k, p = pow(2.718281828459045, -media), 0, 1.0
    while True:
        p *= rnd.random()
        if p <= limite:
            return k
        k += 1


if __name__ == "__main__":
    destino = crear(Path(sys.argv[1]) if len(sys.argv) > 1 else RUTA_POR_DEFECTO)
    con = sqlite3.connect(destino)
    ventas, lineas = con.execute("SELECT (SELECT COUNT(*) FROM ventas), (SELECT COUNT(*) FROM detalle_ventas)").fetchone()
    con.close()
    print(f"Base creada en {destino}: {ventas} ventas, {lineas} líneas de detalle.")
