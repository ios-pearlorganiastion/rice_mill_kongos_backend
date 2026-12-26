import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

import firebase_admin
from firebase_admin import credentials, messaging
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.models import Role, User
from app.core.config import settings
from app.notifications.models import PushNotification, UserFcmToken

logger = logging.getLogger(__name__)


def _ensure_firebase_initialized() -> bool:
    """Initialize Firebase Admin SDK once from FIREBASE_SERVICE_ACCOUNT_JSON in .env."""
    if firebase_admin._apps:
        return True

    raw = (settings.FIREBASE_SERVICE_ACCOUNT_JSON or "").strip()
    if not raw:
        return False

    # Strip surrounding quotes if present in .env
    if (raw.startswith("'") and raw.endswith("'")) or (raw.startswith('"') and raw.endswith('"')):
        raw = raw[1:-1].strip()

    try:
        cred_dict = json.loads(raw)
        if "private_key" in cred_dict and isinstance(cred_dict["private_key"], str):
            cred_dict["private_key"] = cred_dict["private_key"].replace("\\n", "\n")
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
        return True
    except Exception as exc:
        logger.warning("Failed to initialize Firebase Admin SDK: %s", exc)
        return False


class NotificationService:
    def update_fcm_token(
        self,
        db: Session,
        *,
        user_id: int,
        fcm_token: str,
        device_type: str = "web",
    ) -> UserFcmToken:
        """Save or reassign an FCM device token for the logged-in user."""
        token_clean = fcm_token.strip()
        now = datetime.now(timezone.utc)
        existing = (
            db.query(UserFcmToken)
            .filter(UserFcmToken.fcm_token == token_clean)
            .first()
        )
        if existing:
            existing.user_id = user_id
            existing.device_type = (device_type or "web").strip().lower()
            existing.is_active = True
            existing.is_deleted = False
            existing.last_used_at = now
            existing.updated_by = user_id
            db.commit()
            db.refresh(existing)
            return existing

        row = UserFcmToken(
            user_id=user_id,
            fcm_token=token_clean,
            device_type=(device_type or "web").strip().lower(),
            is_active=True,
            last_used_at=now,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    def deactivate_fcm_token(self, db: Session, *, user_id: int, fcm_token: str) -> bool:
        """Deactivate a device token (e.g., on logout)."""
        row = (
            db.query(UserFcmToken)
            .filter(
                UserFcmToken.fcm_token == fcm_token.strip(),
                UserFcmToken.user_id == user_id,
            )
            .first()
        )
        if not row:
            return False
        row.is_active = False
        row.updated_by = user_id
        db.commit()
        return True

    def _send_fcm_multicast(
        self,
        db: Session,
        tokens: list[str],
        *,
        title: str,
        body: str,
        data: Optional[dict[str, Any]] = None,
    ) -> int:
        """Send push notification via Firebase multicast and auto-deactivate dead tokens."""
        if not tokens:
            return 0
        if not _ensure_firebase_initialized():
            logger.info("FIREBASE_SERVICE_ACCOUNT_JSON not configured; skipping FCM push.")
            return 0

        str_data = {str(k): str(v) for k, v in (data or {}).items() if v is not None}
        msg = messaging.MulticastMessage(
            notification=messaging.Notification(title=title, body=body),
            data=str_data,
            tokens=tokens,
        )
        try:
            batch_resp = messaging.send_each_for_multicast(msg)
        except Exception as exc:
            logger.warning("FCM send_each_for_multicast failed: %s", exc)
            return 0

        dead_tokens = []
        for idx, resp in enumerate(batch_resp.responses):
            if not resp.success and resp.exception is not None:
                code = getattr(resp.exception, "code", "") or ""
                name = type(resp.exception).__name__
                if "UNREGISTERED" in str(code).upper() or "UnregisteredError" in name or "InvalidArgumentError" in name:
                    dead_tokens.append(tokens[idx])

        if dead_tokens:
            db.query(UserFcmToken).filter(UserFcmToken.fcm_token.in_(dead_tokens)).update(
                {"is_active": False}, synchronize_session=False
            )
            db.commit()

        return batch_resp.success_count

    def send_push_to_user(
        self,
        db: Session,
        *,
        user_id: int,
        title: str,
        body: str,
        notification_type: str = "GENERAL",
        data: Optional[dict[str, Any]] = None,
        target_role: Optional[str] = None,
    ) -> dict:
        """Persist notification in DB and push to all active FCM tokens of a user."""
        token_rows = (
            db.query(UserFcmToken)
            .filter(
                UserFcmToken.user_id == user_id,
                UserFcmToken.is_active.is_(True),
                UserFcmToken.is_deleted.is_(False),
            )
            .all()
        )
        tokens = [r.fcm_token for r in token_rows]
        sent_count = self._send_fcm_multicast(db, tokens, title=title, body=body, data=data)

        notif = PushNotification(
            recipient_user_id=user_id,
            target_role=target_role,
            title=title,
            body=body,
            notification_type=notification_type,
            data_json=json.dumps(data) if data else None,
            is_read=False,
            fcm_sent=sent_count > 0,
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)
        return {"notification_id": notif.id, "tokens_targeted": len(tokens), "fcm_success_count": sent_count}

    def send_push_to_roles(
        self,
        db: Session,
        *,
        roles: list[str],
        title: str,
        body: str,
        notification_type: str = "GENERAL",
        data: Optional[dict[str, Any]] = None,
    ) -> dict:
        """Persist notifications and send FCM push to all active users having any of the given roles."""
        norm_roles = [r.strip().lower() for r in roles if r and r.strip()]
        if not norm_roles:
            return {"users_notified": 0, "tokens_targeted": 0, "fcm_success_count": 0}

        users = (
            db.query(User)
            .join(Role, User.role_id == Role.id)
            .filter(
                User.is_active.is_(True),
                User.is_deleted.is_(False),
                func.lower(Role.name).in_(norm_roles),
            )
            .all()
        )
        if not users:
            return {"users_notified": 0, "tokens_targeted": 0, "fcm_success_count": 0}

        user_ids = [u.id for u in users]
        token_rows = (
            db.query(UserFcmToken)
            .filter(
                UserFcmToken.user_id.in_(user_ids),
                UserFcmToken.is_active.is_(True),
                UserFcmToken.is_deleted.is_(False),
            )
            .all()
        )
        tokens = [r.fcm_token for r in token_rows]
        sent_count = self._send_fcm_multicast(db, tokens, title=title, body=body, data=data)

        serialized_data = json.dumps(data) if data else None
        for u in users:
            db.add(
                PushNotification(
                    recipient_user_id=u.id,
                    target_role=u.role.name if u.role else None,
                    title=title,
                    body=body,
                    notification_type=notification_type,
                    data_json=serialized_data,
                    is_read=False,
                    fcm_sent=sent_count > 0,
                )
            )
        db.commit()
        return {
            "users_notified": len(users),
            "tokens_targeted": len(tokens),
            "fcm_success_count": sent_count,
        }

    def list_my_notifications(
        self,
        db: Session,
        *,
        user_id: int,
        unread_only: bool = False,
        skip: int = 0,
        limit: int = 50,
    ) -> dict:
        q = db.query(PushNotification).filter(
            PushNotification.recipient_user_id == user_id,
            PushNotification.is_deleted.is_(False),
        )
        unread_count = q.filter(PushNotification.is_read.is_(False)).count()
        if unread_only:
            q = q.filter(PushNotification.is_read.is_(False))
        total = q.count()
        items = q.order_by(PushNotification.id.desc()).offset(max(0, skip)).limit(max(1, min(limit, 200))).all()
        return {"total": total, "unread_count": unread_count, "items": items}

    def mark_read(self, db: Session, *, user_id: int, notification_id: int) -> PushNotification:
        row = (
            db.query(PushNotification)
            .filter(
                PushNotification.id == notification_id,
                PushNotification.recipient_user_id == user_id,
                PushNotification.is_deleted.is_(False),
            )
            .first()
        )
        if not row:
            raise LookupError("Notification not found")
        if not row.is_read:
            row.is_read = True
            row.read_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(row)
        return row

    def mark_all_read(self, db: Session, *, user_id: int) -> int:
        now = datetime.now(timezone.utc)
        updated = (
            db.query(PushNotification)
            .filter(
                PushNotification.recipient_user_id == user_id,
                PushNotification.is_read.is_(False),
                PushNotification.is_deleted.is_(False),
            )
            .update({"is_read": True, "read_at": now}, synchronize_session=False)
        )
        db.commit()
        return int(updated)

    def notify_roles_safe(
        self,
        db: Session,
        *,
        roles: list[str],
        title: str,
        body: str,
        notification_type: str,
        data: Optional[dict[str, Any]] = None,
    ) -> None:
        """Fire-and-forget notification wrapper that never breaks the main business API."""
        try:
            self.send_push_to_roles(
                db,
                roles=roles,
                title=title,
                body=body,
                notification_type=notification_type,
                data=data,
            )
        except Exception as exc:
            logger.warning("notify_roles_safe(%s) failed: %s", notification_type, exc)


notification_service = NotificationService()
