import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.topics.models import Topic
from app.topics.schemas import TopicCreate, TopicUpdate


def slugify(text: str) -> str:
    """Generate a clean URL slug from text."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-") or "topic"


def clean_route(route: str) -> str:
    """Normalize route string by trimming whitespace and slashes."""
    route = route.strip().strip("/")
    route = re.sub(r"/+", "/", route)
    return route


def compute_route(db: Session, parent_id: Optional[int], slug: str, custom_route: Optional[str] = None) -> str:
    """
    Compute route according to hierarchy.
    Parent: 'hrms'
    Sub-topic: 'hrms/attendance'
    """
    if custom_route and custom_route.strip():
        return clean_route(custom_route)

    if parent_id is not None:
        parent = db.get(Topic, parent_id)
        if parent and not parent.is_deleted:
            parent_route = clean_route(parent.route)
            return f"{parent_route}/{slug}"

    return slug


def update_descendants_routes(db: Session, topic: Topic) -> None:
    """Recursively update route paths of all sub-topics when parent's route changes."""
    for child in topic.sub_topics:
        if not child.is_deleted:
            child.route = f"{clean_route(topic.route)}/{child.slug}"
            update_descendants_routes(db, child)


def create_topic(db: Session, data: TopicCreate, current_user_id: int) -> Topic:
    """Create a new topic or sub-topic."""
    if data.parent_id is not None:
        parent = db.get(Topic, data.parent_id)
        if not parent or parent.is_deleted:
            raise ValueError(f"Parent topic with ID {data.parent_id} does not exist.")

    slug = slugify(data.slug) if data.slug else slugify(data.name)
    route = compute_route(db, data.parent_id, slug, data.route)

    existing = (
        db.query(Topic)
        .filter(Topic.route == route, Topic.is_deleted.is_(False))
        .first()
    )
    if existing:
        raise ValueError(f"A topic with route '{route}' already exists.")

    topic = Topic(
        name=data.name.strip(),
        slug=slug,
        route=route,
        order_index=data.order_index,
        is_active=data.is_active,
        parent_id=data.parent_id,
    )
    topic.created_by = current_user_id
    topic.updated_by = current_user_id

    db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic


def get_topic_by_id(db: Session, topic_id: int) -> Optional[Topic]:
    return (
        db.query(Topic)
        .filter(Topic.id == topic_id, Topic.is_deleted.is_(False))
        .first()
    )


def get_topic_by_path_or_id(db: Session, identifier: str) -> Optional[Topic]:
    """Find topic by route path, ID, or slug."""
    cleaned = clean_route(identifier)
    
    # 1. Match route path (e.g. 'hrms' or 'hrms/attendance')
    topic = (
        db.query(Topic)
        .filter(Topic.route == cleaned, Topic.is_deleted.is_(False))
        .first()
    )
    if topic:
        return topic

    # 2. Match numeric ID
    if cleaned.isdigit():
        topic = (
            db.query(Topic)
            .filter(Topic.id == int(cleaned), Topic.is_deleted.is_(False))
            .first()
        )
        if topic:
            return topic

    # 3. Match slug
    return (
        db.query(Topic)
        .filter(Topic.slug == cleaned, Topic.is_deleted.is_(False))
        .first()
    )


def get_topic_context(topic: Topic) -> Dict[str, Any]:
    """Build topic context with parent, active sub-topics, and breadcrumbs trail."""
    breadcrumbs = []
    curr = topic
    while curr:
        breadcrumbs.append(curr.name)
        curr = curr.parent if curr.parent and not curr.parent.is_deleted else None
    breadcrumbs.reverse()

    subs = [s for s in topic.sub_topics if not s.is_deleted and s.is_active]

    return {
        "id": topic.id,
        "name": topic.name,
        "slug": topic.slug,
        "route": topic.route,
        "order_index": topic.order_index,
        "is_active": topic.is_active,
        "parent_id": topic.parent_id,
        "created_at": topic.created_at,
        "updated_at": topic.updated_at,
        "parent": topic.parent if topic.parent and not topic.parent.is_deleted else None,
        "sub_topics": subs,
        "breadcrumbs": breadcrumbs,
    }


def format_topic_node(topic: Topic, include_inactive: bool = True) -> Dict[str, Any]:
    """Serialize a topic and all its sub-topics into a nested tree dictionary."""
    children = []
    for sub in topic.sub_topics:
        if sub.is_deleted:
            continue
        if not include_inactive and not sub.is_active:
            continue
        children.append(format_topic_node(sub, include_inactive))

    return {
        "id": topic.id,
        "name": topic.name,
        "slug": topic.slug,
        "route": topic.route,
        "order_index": topic.order_index,
        "is_active": topic.is_active,
        "parent_id": topic.parent_id,
        "created_at": topic.created_at,
        "updated_at": topic.updated_at,
        "sub_topics": children,
    }


def get_all_topics_tree(db: Session, include_inactive: bool = True) -> List[Dict[str, Any]]:
    """Return all main topics with their nested sub-topics."""
    query = db.query(Topic).filter(
        Topic.parent_id.is_(None),
        Topic.is_deleted.is_(False),
    )
    if not include_inactive:
        query = query.filter(Topic.is_active.is_(True))

    root_topics = query.order_by(Topic.order_index.asc(), Topic.id.asc()).all()
    return [format_topic_node(root, include_inactive) for root in root_topics]


def update_topic(db: Session, topic: Topic, data: TopicUpdate, current_user_id: int) -> Topic:
    """Update topic details and cascade route changes to sub-topics if route changed."""
    route_changed = False
    update_data = data.model_dump(exclude_unset=True)

    if "parent_id" in update_data:
        new_parent_id = update_data["parent_id"]
        if new_parent_id != topic.parent_id:
            if new_parent_id == topic.id:
                raise ValueError("A topic cannot be its own parent.")
            if new_parent_id is not None:
                parent = db.get(Topic, new_parent_id)
                if not parent or parent.is_deleted:
                    raise ValueError(f"Parent topic with ID {new_parent_id} does not exist.")
            topic.parent_id = new_parent_id
            route_changed = True

    if "name" in update_data and update_data["name"]:
        topic.name = update_data["name"].strip()

    if "slug" in update_data and update_data["slug"]:
        new_slug = slugify(update_data["slug"])
        if new_slug != topic.slug:
            topic.slug = new_slug
            route_changed = True

    if "route" in update_data and update_data["route"]:
        new_route = clean_route(update_data["route"])
        if new_route != topic.route:
            topic.route = new_route
            route_changed = True
    elif route_changed:
        topic.route = compute_route(db, topic.parent_id, topic.slug)

    if route_changed:
        existing = (
            db.query(Topic)
            .filter(
                Topic.route == topic.route,
                Topic.id != topic.id,
                Topic.is_deleted.is_(False),
            )
            .first()
        )
        if existing:
            raise ValueError(f"A topic with route '{topic.route}' already exists.")

    if "order_index" in update_data and update_data["order_index"] is not None:
        topic.order_index = update_data["order_index"]
    if "is_active" in update_data and update_data["is_active"] is not None:
        topic.is_active = update_data["is_active"]

    topic.updated_by = current_user_id

    if route_changed:
        update_descendants_routes(db, topic)

    db.commit()
    db.refresh(topic)
    return topic


def delete_topic(db: Session, topic: Topic, current_user_id: int, hard_delete: bool = False) -> None:
    """Delete a topic and its sub-topics (soft delete by default)."""
    if hard_delete:
        db.delete(topic)
    else:
        def soft_delete_recursive(t: Topic):
            t.is_deleted = True
            t.is_active = False
            t.updated_by = current_user_id
            for sub in t.sub_topics:
                soft_delete_recursive(sub)

        soft_delete_recursive(topic)

    db.commit()


def get_topic_dropdown_options(
    db: Session,
    only_active: bool = False,
    only_parents: bool = False,
) -> List[Dict[str, Any]]:
    """Return flat list of topics formatted for UI dropdowns/select inputs."""
    query = db.query(Topic).filter(Topic.is_deleted.is_(False))
    if only_active:
        query = query.filter(Topic.is_active.is_(True))
    if only_parents:
        query = query.filter(Topic.parent_id.is_(None))

    topics = query.order_by(Topic.parent_id.asc(), Topic.order_index.asc(), Topic.name.asc()).all()
    topic_map = {t.id: t for t in topics}

    result = []
    for t in topics:
        parent = topic_map.get(t.parent_id) if t.parent_id else None
        parent_name = parent.name if parent else None
        label = f"{parent_name} > {t.name}" if parent_name else t.name

        result.append({
            "id": t.id,
            "name": t.name,
            "route": t.route,
            "is_active": t.is_active,
            "parent_id": t.parent_id,
            "parent_name": parent_name,
            "label": label,
        })
    return result


def toggle_topic_status(db: Session, topic: Topic, current_user_id: int) -> Topic:
    """Toggle is_active status of a topic and its children."""
    new_status = not topic.is_active
    topic.is_active = new_status
    topic.updated_by = current_user_id

    # If deactivating, also deactivate all descendants
    if not new_status:
        def deactivate_recursive(t: Topic):
            for sub in t.sub_topics:
                if not sub.is_deleted:
                    sub.is_active = False
                    sub.updated_by = current_user_id
                    deactivate_recursive(sub)
        deactivate_recursive(topic)
    else:
        # If activating a sub-topic, ensure parent is active too
        curr_parent = topic.parent
        while curr_parent and not curr_parent.is_deleted:
            curr_parent.is_active = True
            curr_parent.updated_by = current_user_id
            curr_parent = curr_parent.parent

    db.commit()
    db.refresh(topic)
    return topic
