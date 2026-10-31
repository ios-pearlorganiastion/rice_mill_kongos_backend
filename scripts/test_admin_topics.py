import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.topics import service
from app.topics.models import Topic
from app.topics.schemas import TopicCreate, TopicUpdate

# In-memory SQLite for testing
engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(bind=engine)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
db = SessionLocal()

print("--- 1. Testing Create Main Topic (HRMS) ---")
hrms = service.create_topic(
    db,
    TopicCreate(name="HRMS", parent_id=None),
    current_user_id=1,
)
print(f"Created Topic: id={hrms.id}, name='{hrms.name}', slug='{hrms.slug}', route='{hrms.route}'")
assert hrms.slug == "hrms"
assert hrms.route == "hrms"

print("\n--- 2. Testing Create Sub-topic (Attendance) under HRMS ---")
attendance = service.create_topic(
    db,
    TopicCreate(name="Attendance", parent_id=hrms.id),
    current_user_id=1,
)
print(f"Created Sub-topic: id={attendance.id}, name='{attendance.name}', slug='{attendance.slug}', route='{attendance.route}'")
assert attendance.slug == "attendance"
assert attendance.route == "hrms/attendance"
assert attendance.parent_id == hrms.id

print("\n--- 3. Testing Dynamic Endpoint Retrieval by Route Path ---")
res_parent = service.get_topic_by_path_or_id(db, "hrms")
print(f"Hit Endpoint '/admin/topics/hrms' -> Found: {res_parent.name}")
assert res_parent.id == hrms.id

res_child = service.get_topic_by_path_or_id(db, "hrms/attendance")
print(f"Hit Endpoint '/admin/topics/hrms/attendance' -> Found: {res_child.name}")
assert res_child.id == attendance.id

context = service.get_topic_context(res_child)
print(f"Context Breadcrumbs: {context['breadcrumbs']}")
assert context['breadcrumbs'] == ["HRMS", "Attendance"]
assert context['parent'].name == "HRMS"

print("\n--- 4. Testing Get All Topics Tree ---")
tree = service.get_all_topics_tree(db)
print(f"Top-level count: {len(tree)}")
assert len(tree) == 1
assert tree[0]["name"] == "HRMS"
assert tree[0]["route"] == "hrms"
assert len(tree[0]["sub_topics"]) == 1

print("\n ALL TESTS PASSED SUCCESSFULLY! ")
