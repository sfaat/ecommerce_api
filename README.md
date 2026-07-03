# Ecommerce API — FastAPI

JWT auth (access + refresh) · Role-based access control (admin / staff / customer) ·
Products · Orders + order items with stock control · Notifications (DB + WebSocket) · Email.

## Run

```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # then set a real SECRET_KEY
uvicorn app.main:app --reload
```

Docs: http://127.0.0.1:8000/docs

## Create the first admin

Registration always creates `customer` accounts (roles are never client-controlled).
Promote your first admin directly:

```bash
python -c "
from app.db.database import SessionLocal
from app.db.models import User, UserRole
db = SessionLocal()
u = db.query(User).filter_by(email='you@example.com').first()
u.role = UserRole.admin; db.commit(); print('done')
"
```

## Endpoints

| Method | Path | Access |
|---|---|---|
| POST | /api/v1/auth/register | public |
| POST | /api/v1/auth/login | public |
| POST | /api/v1/auth/refresh | public (refresh token) |
| GET | /api/v1/auth/me | any authenticated |
| GET | /api/v1/products | public |
| POST/PATCH | /api/v1/products | admin, staff |
| DELETE | /api/v1/products/{id} | admin (soft delete) |
| POST | /api/v1/orders | authenticated |
| GET | /api/v1/orders/my | own orders |
| GET | /api/v1/orders | admin, staff |
| PATCH | /api/v1/orders/{id}/status | admin, staff |
| GET | /api/v1/notifications | own notifications |
| WS | /api/v1/notifications/ws?token= | live pushes |

## Production checklist

- PostgreSQL (`DATABASE_URL`) — enables real row locking for stock (`with_for_update`)
- Alembic migrations instead of `create_all`
- Strong `SECRET_KEY` from env, HTTPS only, exact CORS origins
- Rate-limit /auth/login (e.g. slowapi) against brute force
- Celery/RQ for email at volume; Redis pub/sub for WS across workers
- Refresh-token blacklist table if you need server-side logout
