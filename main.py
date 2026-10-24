import logging
import secrets
from datetime import datetime, timedelta, timezone

import pyotp
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import models, schemas
from database import Base, engine, get_db
from security import (
    create_access_token,
    get_current_user,
    hash_password,
    hash_token,
    verify_password,
)
Base.metadata.create_all(bind=engine)  # Alembic will replace this later

app = FastAPI(title="Tasks API")

logger = logging.getLogger("uvicorn.error")
RESET_TOKEN_MINUTES = 15


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- Auth ----------

@app.post("/auth/register", response_model=schemas.UserOut, status_code=201)
def register(data: schemas.UserCreate, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = models.User(email=email, hashed_password=hash_password(data.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/auth/login", response_model=schemas.TokenOut)
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(
        select(models.User).where(models.User.email == data.email.lower())
    )
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if user.totp_enabled:
        if not data.otp_code:
            raise HTTPException(status_code=401, detail="2FA code required")
        if not pyotp.TOTP(user.totp_secret).verify(data.otp_code, valid_window=1):
            raise HTTPException(status_code=401, detail="Invalid 2FA code")

    return {"access_token": create_access_token(user.id), "token_type": "bearer"}



@app.post("/auth/forgot-password")
def forgot_password(data: schemas.ForgotPasswordIn, db: Session = Depends(get_db)):
    user = db.scalar(
        select(models.User).where(models.User.email == data.email.lower())
    )
    if user:
        # Invalidate any earlier reset tokens for this user
        db.execute(
            delete(models.PasswordResetToken).where(
                models.PasswordResetToken.user_id == user.id
            )
        )
        token = secrets.token_urlsafe(32)
        db.add(
            models.PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=datetime.now(timezone.utc)
                + timedelta(minutes=RESET_TOKEN_MINUTES),
            )
        )
        db.commit()
        # No email service yet: print the token. Replace with real email later.
        logger.warning("PASSWORD RESET TOKEN for %s: %s", user.email, token)

    # Same response whether or not the email exists
    return {"message": "If that account exists, a reset link has been sent"}

@app.post("/auth/reset-password")
def reset_password(data: schemas.ResetPasswordIn, db: Session = Depends(get_db)):
    record = db.scalar(
        select(models.PasswordResetToken).where(
            models.PasswordResetToken.token_hash == hash_token(data.token)
        )
    )
    if not record or record.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    user = db.get(models.User, record.user_id)
    user.hashed_password = hash_password(data.new_password)

    # Single use: delete every reset token for this user
    db.execute(
        delete(models.PasswordResetToken).where(
            models.PasswordResetToken.user_id == user.id
        )
    )
    db.commit()
    return {"message": "Password updated. You can now log in."}
# ---------- 2FA ----------

@app.post("/auth/2fa/setup")
def setup_2fa(
    user: models.User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA is already enabled")
    secret = pyotp.random_base32()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Tasks API")
    return {"secret": secret, "otpauth_uri": uri}


@app.post("/auth/2fa/enable")
def enable_2fa(
    data: schemas.TwoFactorCode,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA is already enabled")
    if not user.totp_secret:
        raise HTTPException(status_code=400, detail="Call /auth/2fa/setup first")
    if not pyotp.TOTP(user.totp_secret).verify(data.code, valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid 2FA code")
    user.totp_enabled = True
    db.commit()
    return {"message": "2FA enabled"}


@app.post("/auth/2fa/disable")
def disable_2fa(
    data: schemas.TwoFactorDisable,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA is not enabled")
    if not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect password")
    if not pyotp.TOTP(user.totp_secret).verify(data.code, valid_window=1):
        raise HTTPException(status_code=401, detail="Invalid 2FA code")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    return {"message": "2FA disabled"}


# ---------- Tasks (each user only sees their own) ----------

def get_user_task(db: Session, task_id: int, user: models.User) -> models.Task:
    task = db.scalar(
        select(models.Task).where(
            models.Task.id == task_id, models.Task.owner_id == user.id
        )
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/tasks")
def get_tasks(
    db: Session = Depends(get_db), user: models.User = Depends(get_current_user)
):
    tasks = db.scalars(
        select(models.Task)
        .where(models.Task.owner_id == user.id)
        .order_by(models.Task.id)
    ).all()

    if not tasks:
        return {"message": "You have no tasks. Create one with POST /tasks.", "tasks": []}

    return {"tasks": [schemas.TaskOut.model_validate(t) for t in tasks]}

@app.get("/tasks/{task_id}", response_model=schemas.TaskOut)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    return get_user_task(db, task_id, user)


@app.post("/tasks", response_model=schemas.TaskOut, status_code=201)
def create_task(
    data: schemas.TaskCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    task = models.Task(title=data.title, owner_id=user.id)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.put("/tasks/{task_id}", response_model=schemas.TaskOut)
def update_task(
    task_id: int,
    data: schemas.TaskUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    task = get_user_task(db, task_id, user)
    task.title = data.title
    task.status = data.status
    db.commit()
    db.refresh(task)
    return task


@app.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    task = get_user_task(db, task_id, user)
    db.delete(task)
    db.commit()
    return {"message": "Task deleted successfully"}

