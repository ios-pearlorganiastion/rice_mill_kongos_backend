from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.topics import service
from app.topics.schemas import (
    SubtopicCreate,
    TopicCreate,
    TopicDetailOut,
    TopicDropdownOption,
    TopicOut,
    TopicToggleStatusOut,
    TopicTreeOut,
    TopicUpdate,
)

router = APIRouter(prefix="/admin/topics", tags=["Admin - Topics Management"])


# ---------- 1. Get All Topics Tree (Admin / Owner Only) ----------
@router.get(
    "",
    response_model=List[TopicTreeOut],
    summary="Admin: View All Topics (Hierarchy Tree)",
    description="Returns all main topics with their nested sub-topics.",
)
def get_all_topics(
    include_inactive: bool = Query(
        default=True,
        description="Whether to include inactive topics",
    ),
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    return service.get_all_topics_tree(db, include_inactive=include_inactive)


# ---------- 2. Create Main Topic (Admin / Owner Only) ----------
@router.post(
    "",
    response_model=TopicOut,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create Main Topic (e.g. HRMS -> route: 'hrms')",
    description="Create a root topic (e.g. Name: 'HRMS'). Automatically creates route 'hrms'.",
)
def create_main_topic(
    data: TopicCreate,
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    try:
        topic = service.create_topic(db, data, current_user.id)
        return topic
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- 3. Create Sub-topic under Parent Topic (Dynamic Endpoint per Topic) ----------
@router.post(
    "/{parent_slug}/subtopics",
    response_model=TopicOut,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Add Sub-topic under Topic (e.g. /admin/topics/hrms/subtopics)",
    description=(
        "Endpoint dynamically includes the parent topic's slug. "
        "Adding 'Attendance' under 'hrms' creates route 'hrms/attendance'."
    ),
)
def create_subtopic_under_parent(
    parent_slug: str,
    data: SubtopicCreate,
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    parent = service.get_topic_by_path_or_id(db, parent_slug)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Parent topic '{parent_slug}' was not found.",
        )

    topic_create = TopicCreate(
        name=data.name,
        slug=data.slug,
        route=data.route,
        order_index=data.order_index,
        is_active=data.is_active,
        parent_id=parent.id,
    )
    try:
        subtopic = service.create_topic(db, topic_create, current_user.id)
        return subtopic
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- 4. Flat Topic Dropdown Options for UI Forms ----------
@router.get(
    "/options/dropdown",
    response_model=List[TopicDropdownOption],
    summary="Admin: Get Flat Topic Options for Dropdowns/Selects",
    description="Returns a lightweight flat list of topics formatted with UI labels (e.g. 'HRMS > Attendance') for frontend select inputs.",
)
def get_topic_dropdown_options(
    only_active: bool = Query(default=True, description="Filter only active topics"),
    only_parents: bool = Query(default=False, description="Filter only parent topics (useful for parent-selector dropdown)"),
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    return service.get_topic_dropdown_options(
        db=db,
        only_active=only_active,
        only_parents=only_parents,
    )


# ---------- 5. Dynamic Endpoint: Get Topic / Sub-topic by its Route ----------
@router.get(
    "/{route_path:path}",
    response_model=TopicDetailOut,
    summary="Admin: Get Topic / Sub-topic by Route Path (e.g. /hrms or /hrms/attendance)",
    description=(
        "Call this endpoint directly using the topic's route path: "
        "- /admin/topics/hrms -> Returns HRMS and all its sub-topics\n"
        "- /admin/topics/hrms/attendance -> Returns Attendance sub-topic and parent breadcrumbs"
    ),
)
def get_topic_by_route(
    route_path: str,
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    topic = service.get_topic_by_path_or_id(db, route_path)
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Topic with route '{route_path}' was not found.",
        )
    return service.get_topic_context(topic)


# ---------- 6. Toggle Topic Status (Enable / Disable) ----------
@router.patch(
    "/{route_path:path}/status",
    response_model=TopicToggleStatusOut,
    summary="Admin: Toggle Topic Status (Enable / Disable)",
    description="Quickly enable or disable a topic from the sidebar. If a parent is deactivated, its child sub-topics are also deactivated.",
)
def toggle_topic_status(
    route_path: str,
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    topic = service.get_topic_by_path_or_id(db, route_path)
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Topic with route '{route_path}' was not found.",
        )
    updated = service.toggle_topic_status(db, topic, current_user.id)
    state_str = "activated" if updated.is_active else "deactivated"
    return {
        "id": updated.id,
        "name": updated.name,
        "route": updated.route,
        "is_active": updated.is_active,
        "message": f"Topic '{updated.name}' ({updated.route}) successfully {state_str}.",
    }


# ---------- 7. Dynamic Endpoint: Update Topic / Sub-topic by Route Path ----------
@router.put(
    "/{route_path:path}",
    response_model=TopicOut,
    summary="Admin: Update Topic / Sub-topic by Route Path (e.g. /hrms or /hrms/attendance)",
    description="Update a topic directly using its route path or ID.",
)
def update_topic_by_route(
    route_path: str,
    data: TopicUpdate,
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    topic = service.get_topic_by_path_or_id(db, route_path)
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Topic with route '{route_path}' was not found.",
        )
    try:
        updated = service.update_topic(db, topic, data, current_user.id)
        return updated
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- 8. Dynamic Endpoint: Delete Topic / Sub-topic by Route Path ----------
@router.delete(
    "/{route_path:path}",
    summary="Admin: Delete Topic / Sub-topic by Route Path (e.g. /hrms or /hrms/attendance)",
    description="Delete a topic or sub-topic using its route path or ID.",
)
def delete_topic_by_route(
    route_path: str,
    hard_delete: bool = Query(
        default=False,
        description="Permanently delete from database instead of soft delete",
    ),
    current_user: User = Depends(require_roles("admin", "owner")),
    db: Session = Depends(get_db),
):
    topic = service.get_topic_by_path_or_id(db, route_path)
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Topic with route '{route_path}' was not found.",
        )
    service.delete_topic(db, topic, current_user.id, hard_delete=hard_delete)
    return {"message": f"Topic '{topic.name}' ({topic.route}) deleted successfully."}
