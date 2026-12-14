from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.packaging.schemas import (
    BrandCreate,
    BrandOut,
    FinishedAdjustmentCreate,
    FinishedBatchCreate,
    FinishedBatchOut,
    FinishedGoodsCreate,
    FinishedGoodsOut,
    FinishedMovementOut,
    FinishedTransferCreate,
    GradeCreate,
    GradeOut,
    PackagingTypeCreate,
    PackagingTypeOut,
)
from app.packaging.service import packaging_service

router = APIRouter(prefix="/packaging", tags=["Finished Goods & Packaging"])
PACKAGING_ROLES = ("packaging", "supervisor", "admin", "owner")


def _err(e: Exception) -> HTTPException:
    if isinstance(e, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _batch_out(b) -> FinishedBatchOut:
    return FinishedBatchOut(
        id=b.id,
        batch_number=b.batch_number,
        packed_date=b.packed_date,
        finished_goods_id=b.finished_goods_id,
        sku_name=b.finished_goods.name if b.finished_goods else None,
        godown_id=b.godown_id,
        milling_batch_id=b.milling_batch_id,
        total_bags=b.total_bags,
        available_bags=b.available_bags,
        reserved_bags=b.reserved_bags,
        net_weight_kg=b.net_weight_kg,
        available_weight_kg=b.available_weight_kg,
        status=b.status,
        notes=b.notes,
    )


@router.post("/brands", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(payload: BrandCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return packaging_service.create_brand(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/brands", response_model=list[BrandOut])
def list_brands(db: Session = Depends(get_db), _: User = Depends(require_roles(*PACKAGING_ROLES))):
    return packaging_service.list_brands(db)


@router.post("/grades", response_model=GradeOut, status_code=status.HTTP_201_CREATED)
def create_grade(payload: GradeCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return packaging_service.create_grade(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/grades", response_model=list[GradeOut])
def list_grades(db: Session = Depends(get_db), _: User = Depends(require_roles(*PACKAGING_ROLES))):
    return packaging_service.list_grades(db)


@router.get("/types", response_model=list[PackagingTypeOut])
def list_packaging_types(db: Session = Depends(get_db), _: User = Depends(require_roles(*PACKAGING_ROLES))):
    return packaging_service.list_packaging_types(db)


@router.post("/types", response_model=PackagingTypeOut, status_code=status.HTTP_201_CREATED)
def create_packaging_type(payload: PackagingTypeCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return packaging_service.create_packaging_type(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/items", response_model=FinishedGoodsOut, status_code=status.HTTP_201_CREATED)
def create_finished_goods(payload: FinishedGoodsCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return packaging_service.create_finished_goods(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/items", response_model=list[FinishedGoodsOut])
def list_finished_goods(db: Session = Depends(get_db), _: User = Depends(require_roles(*PACKAGING_ROLES))):
    return packaging_service.list_finished_goods(db)


@router.post("/batches", response_model=FinishedBatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(payload: FinishedBatchCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return _batch_out(packaging_service.create_batch(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/batches", response_model=list[FinishedBatchOut])
def list_batches(
    finished_goods_id: Optional[int] = Query(default=None),
    available_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*PACKAGING_ROLES)),
):
    return [_batch_out(b) for b in packaging_service.list_batches(db, finished_goods_id=finished_goods_id, available_only=available_only)]


@router.post("/transfer", response_model=FinishedBatchOut)
def transfer_stock(payload: FinishedTransferCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return _batch_out(packaging_service.transfer_stock(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/adjust", response_model=FinishedBatchOut)
def adjust_stock(payload: FinishedAdjustmentCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*PACKAGING_ROLES))):
    try:
        return _batch_out(packaging_service.adjust_stock(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/movements", response_model=list[FinishedMovementOut])
def list_movements(batch_id: Optional[int] = Query(default=None), db: Session = Depends(get_db), _: User = Depends(require_roles(*PACKAGING_ROLES))):
    return packaging_service.list_movements(db, batch_id=batch_id)
