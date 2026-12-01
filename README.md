# Tasks Manager API

A REST API for personal task management, built with **FastAPI** and **SQLAlchemy**. Each user has their own private task list, protected by token-based authentication, optional two-factor authentication (TOTP), and a password reset flow.

## Features

- **User accounts**: registration and login with hashed passwords
- **Bearer token authentication** for all protected endpoints
- **Two-factor authentication (2FA)**: TOTP-based, compatible with Google Authenticator, Authy, 1Password, etc.
- **Password reset**: short-lived, single-use, hashed reset tokens
- **Task CRUD**: users can only see and modify their own tasks
- **Automatic interactive docs** via Swagger UI and ReDoc

## Tech Stack

- [FastAPI](https://fastapi.tiangolo.com/)
- [SQLAlchemy](https://www.sqlalchemy.org/) (2.x style `select()` queries)
- [Pydantic](https://docs.pydantic.dev/) schemas
- [PyOTP](https://github.com/pyauth/pyotp) for TOTP 2FA
- [Uvicorn](https://www.uvicorn.org/) as the ASGI server

## Project Structure

```
.
├── main.py        # FastAPI app and route definitions
├── models.py      # SQLAlchemy models (User, Task, PasswordResetToken)
├── schemas.py     # Pydantic request/response schemas
├── database.py    # Engine, Base, and get_db dependency
└── security.py    # Password hashing, token creation, get_current_user
```

> Adjust file names above if your layout differs.

## Getting Started

### Prerequisites

- Python 3.10+

### Installation

```bash
git clone <your-repo-url>
cd <your-repo-folder>

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install fastapi uvicorn sqlalchemy pyotp pydantic[email]
```

Add any additional packages used by `security.py` (for example, a JWT library and a password hashing library) to a `requirements.txt` file.

### Configuration

Configure your database URL and token-signing secret in `database.py` / `security.py` (or via environment variables, if you have set that up). Never commit real secrets to version control.

### Run the server

```bash
uvicorn main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

Tables are created automatically on startup via `Base.metadata.create_all()`. This is a temporary measure; Alembic migrations are planned.

## API Overview

### Health

| Method | Endpoint  | Description  | Auth |
|--------|-----------|--------------|------|
| GET    | `/health` | Health check | No   |

### Authentication

| Method | Endpoint                | Description                              | Auth |
|--------|-------------------------|------------------------------------------|------|
| POST   | `/auth/register`        | Create a new account                     | No   |
| POST   | `/auth/login`           | Log in and receive an access token       | No   |
| POST   | `/auth/forgot-password` | Request a password reset token           | No   |
| POST   | `/auth/reset-password`  | Set a new password using a reset token   | No   |

### Two-Factor Authentication

| Method | Endpoint            | Description                                     | Auth |
|--------|---------------------|-------------------------------------------------|------|
| POST   | `/auth/2fa/setup`   | Generate a TOTP secret and `otpauth://` URI     | Yes  |
| POST   | `/auth/2fa/enable`  | Confirm setup with a code from your authenticator | Yes |
| POST   | `/auth/2fa/disable` | Disable 2FA (requires password and a valid code) | Yes |

### Tasks

| Method | Endpoint           | Description                   | Auth |
|--------|--------------------|-------------------------------|------|
| GET    | `/tasks`           | List your tasks               | Yes  |
| GET    | `/tasks/{task_id}` | Get a single task             | Yes  |
| POST   | `/tasks`           | Create a task                 | Yes  |
| PUT    | `/tasks/{task_id}` | Update a task's title/status  | Yes  |
| DELETE | `/tasks/{task_id}` | Delete a task                 | Yes  |

Requests to a task that belongs to another user return `404 Task not found`.

## Usage Examples

### Register

```bash
curl -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "a-strong-password"}'
```

### Log in

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "a-strong-password"}'
```

Response:

```json
{ "access_token": "<token>", "token_type": "bearer" }
```

If 2FA is enabled on the account, include the current code:

```json
{ "email": "you@example.com", "password": "a-strong-password", "otp_code": "123456" }
```

### Create a task

```bash
curl -X POST http://127.0.0.1:8000/tasks \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"title": "Write the README"}'
```

### List tasks

```bash
curl http://127.0.0.1:8000/tasks -H "Authorization: Bearer <token>"
```

## Two-Factor Authentication Flow

1. Call `POST /auth/2fa/setup` while logged in. The response includes a `secret` and an `otpauth_uri`.
2. Add the secret to your authenticator app (scan the URI as a QR code, or enter the secret manually).
3. Call `POST /auth/2fa/enable` with the 6-digit code from the app to activate 2FA.
4. From then on, `POST /auth/login` requires the `otp_code` field.
5. To turn it off, call `POST /auth/2fa/disable` with your password and a current code.

## Password Reset Flow

1. `POST /auth/forgot-password` with the account email. The response is identical whether or not the account exists, to prevent email enumeration.
2. A reset token is generated, valid for **15 minutes**, and stored only as a hash. Issuing a new token invalidates any earlier ones.
3. `POST /auth/reset-password` with the token and a new password. On success, all of the user's reset tokens are deleted, so each token is single use.

> **Development note:** there is no email service yet. The reset token is written to the server log at `WARNING` level. Replace this with real email delivery before going to production.

## Security Notes

- Passwords are stored hashed, never in plain text.
- Reset tokens are stored hashed and expire after 15 minutes.
- TOTP verification allows a ±1 time-step window to tolerate clock drift.
- Emails are normalized to lowercase for registration and login.
- Disabling 2FA requires both the account password and a valid TOTP code.

## Roadmap

- [ ] Replace `create_all()` with Alembic migrations
- [ ] Send password reset links via a real email service
- [ ] Add tests
- [ ] Rate limiting on auth endpoints

## License

Add your license here (e.g., MIT).
