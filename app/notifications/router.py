from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_roles
from app.auth.models import User
from app.core.database import get_db
from app.notifications.schemas import (
    FcmTokenOut,
    FcmTokenUpdateRequest,
    NotificationListOut,
    NotificationOut,
    TestPushRequest,
)
from app.notifications.service import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications & FCM"])


@router.post("/fcm-token", response_model=FcmTokenOut)
def update_fcm_token(
    payload: FcmTokenUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Save or refresh the logged-in user's Firebase Cloud Messaging (FCM) token."""
    return notification_service.update_fcm_token(
        db,
        user_id=current_user.id,
        fcm_token=payload.fcm_token,
        device_type=payload.device_type,
    )


@router.delete("/fcm-token")
def deactivate_fcm_token(
    fcm_token: str = Query(..., min_length=10),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Deactivate an FCM token on logout."""
    deactivated = notification_service.deactivate_fcm_token(
        db, user_id=current_user.id, fcm_token=fcm_token
    )
    return {"deactivated": deactivated}


@router.get("", response_model=NotificationListOut)
def list_my_notifications(
    unread_only: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List in-app + push notifications for the logged-in user."""
    return notification_service.list_my_notifications(
        db, user_id=current_user.id, unread_only=unread_only, skip=skip, limit=limit
    )


@router.get("/unread-count")
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = notification_service.list_my_notifications(db, user_id=current_user.id, unread_only=True, limit=1)
    return {"unread_count": res["unread_count"]}


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return notification_service.mark_read(db, user_id=current_user.id, notification_id=notification_id)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    count = notification_service.mark_all_read(db, user_id=current_user.id)
    return {"marked_read": count}


@router.post("/test-push")
def send_test_push_notification(
    payload: TestPushRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "owner")),
):
    """Admin/Owner utility to test Firebase push delivery by user_id or roles."""
    if payload.roles:
        return notification_service.send_push_to_roles(
            db,
            roles=payload.roles,
            title=payload.title,
            body=payload.body,
            notification_type=payload.notification_type,
            data=payload.data,
        )
    target_uid = payload.user_id or current_user.id
    return notification_service.send_push_to_user(
        db,
        user_id=target_uid,
        title=payload.title,
        body=payload.body,
        notification_type=payload.notification_type,
        data=payload.data,
    )
