# Botero 2.0

API REST para gestión de portafolios, indicadores de mercado y backtesting de estrategias crypto, desarrollada en Python con Flask y arquitectura MVC + servicios.

## Descripción general

Botero 2.0 es un proyecto orientado a análisis cuantitativo y administración de cartera. Integra:

- autenticación con JWT,
- control de roles y permisos,
- gestión de usuarios,
- creación y seguimiento de portafolios,
- registro de precios históricos,
- cálculo de señales de mercado (regime, momentum),
- comparación de estrategias mediante backtesting,
- auditoría de eventos del sistema.

La aplicación también incluye un dashboard web embebido en HTML/JS que permite interactuar con la API sin necesidad de un frontend separado.

## Stack tecnológico

- Python 3
- Flask 3
- Flask-SQLAlchemy
- Flask-JWT-Extended
- MariaDB / MySQL
- NumPy y Pandas
- Chart.js para la UI embebida

## Arquitectura

El proyecto sigue una estructura MVC con una capa de servicios y un patrón de factory para la aplicación:

- `app/__init__.py`: creación de la app, inicialización de SQLAlchemy y JWT, registro de blueprints y seed de roles.
- `app/controllers`: controladores de Flask (blueprints) que exponen los endpoints HTTP.
- `app/services`: lógica de negocio separada de la capa HTTP.
- `app/models`: modelos ORM de SQLAlchemy.
- `app/events`: bus de eventos para emitir y escuchar acciones del sistema.
- `app/views/templates`: dashboard web integrado.

## Características principales

### 1. Autenticación y autorización

La app usa JWT para proteger rutas. Los usuarios pueden registrarse, iniciar sesión y consultar su perfil.

Roles base creados al iniciar la app:

- `admin`
- `user` (lectura y gestión de sus propios portafolios)

Permisos granulares como:

- `users.read`
- `users.create`
- `portfolio.read`
- `portfolio.write`
- `backtest.run`
- `audit.read`

### 2. Gestión de portafolios

Permite crear carteras, registrar posiciones, consultar equity y mantener un historial diario de rendimiento.

Funciones relevantes:

- creación de portafolio
- adición de posiciones
- cálculo de valor total y equity
- registro de historial de equity
- consulta de precios
- registro de acciones y ETF, con históricos de Yahoo Finance y divisa USD
- ejecución simulada de órdenes según el modelo cuantitativo Momentum + Régimen + Volatilidad

La ejecución del modelo está disponible únicamente para portafolios `paper`.
Usa los precios diarios persistidos (mínimo 200 por símbolo), toma decisiones
con la señal calculada al cierre anterior y ejecuta al último cierre guardado.
El universo predeterminado es BTC/USDT, ETH/USDT, SOL/USDT, AVAX/USDT y
LINK/USDT; las posiciones existentes también se incluyen para poder rebalancear.
Las compras/ventas y comisiones se guardan como órdenes del portafolio. No se
envían órdenes a un exchange. La ejecución automática actual sigue limitada a
cripto; las acciones y ETF se pueden probar por backtest y añadir como posiciones
manuales.

### 3. Señales del mercado

La API expone endpoints para detectar régimen de mercado y momentum, usando indicadores simples basados en medias móviles y retornos recientes.

### 4. Backtesting

El backend compara múltiples enfoques de estrategia para medir rendimiento usando métricas como:

- CAGR
- total return
- Sharpe
- Sortino
- max drawdown
- Calmar

### 5. Auditoría

Los eventos del sistema se registran para trazabilidad y monitoreo.

## Estructura del repositorio

```text
botero_mvc/
├── app/
│   ├── controllers/
│   ├── events/
│   ├── models/
│   ├── services/
│   ├── views/
│   └── __init__.py
├── .venv/
├── config.py
├── requirements.txt
├── run.py
├── README.md
└── .specify/
```

## Requisitos

- Python 3.10 o superior
- MariaDB o MySQL disponible localmente
- entorno virtual opcional

## Instalación

1. Clona el repositorio:

```bash
git clone <url-del-repo>
cd botero_mvc
```

2. Crea un entorno virtual:

```bash
python -m venv .venv
```

3. Activa el entorno:

En Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

4. Instala dependencias:

```bash
pip install -r requirements.txt
```

5. Configura la base de datos y secrets:

Edita `config.py` y ajusta la conexión a la base de datos y la clave JWT.

Ejemplo de configuración:

```python
class Config:
    SQLALCHEMY_DATABASE_URI = "mysql+pymysql://usuario:password@localhost/botero_mvc"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = "cambia-este-valor-en-produccion"
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)
```

6. Ejecuta la aplicación:

```bash
python run.py
```

La app quedará disponible en:

```text
http://localhost:5000
```

## Endpoints principales

### Autenticación

#### Registro

```http
POST /auth/register
```

Body:

```json
{
  "username": "admin",
  "email": "admin@example.com",
  "password": "secret123",
  "role": "admin"
}
```

#### Login

```http
POST /auth/login
```

Body:

```json
{
  "username": "admin",
  "password": "secret123"
}
```

Respuesta:

```json
{
  "access_token": "...",
  "user": {
    "id": 1,
    "username": "admin",
    "email": "admin@example.com",
    "role": "admin"
  }
}
```

#### Perfil actual

```http
GET /auth/me
```

Requiere JWT.

### Portafolio y precios

```http
GET /portfolio/
POST /portfolio/
GET /portfolio/<portfolio_id>
POST /portfolio/<portfolio_id>/positions
POST /portfolio/<portfolio_id>/execute
GET  /portfolio/<portfolio_id>/orders
POST /portfolio/prices/fetch
GET /portfolio/prices/latest
GET /portfolio/prices/<symbol>
GET  /portfolio/assets
POST /portfolio/assets
POST /portfolio/<portfolio_id>/equity
GET /portfolio/<portfolio_id>/history
```

Las acciones y ETF se registran con `POST /portfolio/assets`, enviando
`{"symbol":"AAPL","asset_type":"stock"}` o
`{"symbol":"SPY","asset_type":"etf"}`. Luego se carga el histórico con
`POST /portfolio/prices/fetch` y `{"symbols":["AAPL"],"since_date":"2018-01-01"}`.
En el dashboard se pueden ingresar varios símbolos separados por coma; el tipo
seleccionado se aplica a todos, cada resultado se informa individualmente y los
activos con datos cargados se agregan al campo de backtest.
Cripto continúa usando Binance/CCXT; acciones y ETF usan Yahoo Finance con
precios ajustados por splits y dividendos. La comparación, walk-forward y Monte
Carlo aceptan la lista `symbols` para probar instrumentos registrados que
tengan al menos 200 observaciones diarias.
No se deben mezclar cripto y acciones/ETF en una misma ejecución, porque sus
calendarios de negociación (365/252 días) son distintos.

### Backtesting

```http
POST /backtest/compare
POST /backtest/walk-forward
POST /backtest/montecarlo
GET  /backtest/results
GET /backtest/strategies
POST /backtest/strategies
GET  /backtest/paper-trader
```

El dashboard muestra la última ejecución guardada por estrategia y ofrece
gráficas de walk-forward y Monte Carlo. Para publicar la curva del paper trader,
el proceso Flask debe poder leer `data/paper_trading/trades.json` (archivo
generado por `app/research/paper_trader.py`). En el VPS se puede indicar otra
ruta absoluta con la variable de entorno `PAPER_TRADER_STATE_PATH`.

### Señales

```http
POST /signals/regime
POST /signals/momentum
```

### Usuarios y roles

```http
GET /users/
POST /users/
GET /roles/
POST /roles/
```

## Ejemplo de uso rápido

### 1. Registrar usuario

```bash
curl -X POST http://localhost:5000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","email":"demo@example.com","password":"demo123","role":"user"}'
```

### 2. Iniciar sesión

```bash
curl -X POST http://localhost:5000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","password":"demo123"}'
```

### 3. Consumir un endpoint protegido

```bash
curl -X GET http://localhost:5000/auth/me \
  -H "Authorization: Bearer <TOKEN>"
```

## Dashboard integrado

La aplicación sirve el dashboard principal en la raíz `/` y ofrece una interfaz visual para:

- ver métricas del portafolio,
- comparar modelos de backtest,
- administrar usuarios y roles,
- revisar auditoría,
- consultar señales y eventos.

## Seguridad

- La base de datos no debe exponerse públicamente.
- El `JWT_SECRET_KEY` debe cambiarse antes de producción.
- Las contraseñas se almacenan con hash mediante Werkzeug.
- En producción, conviene usar variables de entorno en vez de valores fijos en `config.py`.

## Observaciones de desarrollo

Este proyecto está pensado como una aplicación backend con lógica de negocio distribuida en servicios, no como un monolito de UI tradicional. La separación entre controladores, servicios y modelos ayuda a mantener el código modular y extensible.
