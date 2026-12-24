import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.database import Base
from app.core.security import hash_password
from app.staff.hr.router import (
    create_department,
    create_designation,
    delete_department,
    delete_designation,
    get_one,
    hire_employee_json,
    list_all_employees,
    list_departments,
    list_designations,
    map_staff_department_designation,
    update_department,
    update_designation,
)
from app.staff.hr.schemas import (
    DepartmentCreate,
    DepartmentUpdate,
    DesignationCreate,
    DesignationUpdate,
    StaffHireCreate,
    StaffMappingUpdate,
)


def run_tests():
    print("\n========================================================")
    print("  TESTING HR DEPARTMENT & DESIGNATION MAPPING")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    try:
        role_hr = Role(name="hr", display_name="HR")
        role_wb = Role(name="weighbridge", display_name="Weighbridge")
        db.add_all([role_hr, role_wb])
        db.commit()

        hr_user = User(
            username="hr_dept_tester",
            full_name="Pooja HR",
            email="hr_dept@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_hr.id,
            is_active=True,
        )
        db.add(hr_user)
        db.commit()
        db.refresh(hr_user)

        # 1. Auto-seeded default departments & designations
        depts = list_departments(active_only=True, db=db, current_user=hr_user)
        assert len(depts) == 8
        desgs = list_designations(department_id=None, active_only=True, db=db, current_user=hr_user)
        assert len(desgs) == 9
        print(f"[PASS] Auto-seeded {len(depts)} Departments and {len(desgs)} Designations")

        # 2. Create & Edit custom Department + Designation
        new_dept = create_department(
            data=DepartmentCreate(name="Lab & Moisture", code="DEPT_LAB", description="Moisture testing lab"),
            db=db,
            current_user=hr_user,
        )
        upd_dept = update_department(
            dept_id=new_dept.id,
            data=DepartmentUpdate(name="Lab & Moisture Testing"),
            db=db,
            current_user=hr_user,
        )
        assert upd_dept.name == "Lab & Moisture Testing"

        new_desg = create_designation(
            data=DesignationCreate(name="Senior Lab Analyst", department_id=new_dept.id),
            db=db,
            current_user=hr_user,
        )
        upd_desg = update_designation(
            desg_id=new_desg.id,
            data=DesignationUpdate(name="Lead Lab Analyst"),
            db=db,
            current_user=hr_user,
        )
        assert upd_desg.name == "Lead Lab Analyst"
        assert upd_desg.department_name == "Lab & Moisture Testing"
        print("[PASS] Department & Designation create/edit CRUD verified")

        # 3. Hire employee with department_id & designation_id
        hired = hire_employee_json(
            data=StaffHireCreate(
                role="weighbridge",
                name="Suresh Operator",
                mobile="9876511122",
                address="Mill Campus",
                email="suresh.wb@kongos.com",
                department_id=new_dept.id,
                designation_id=new_desg.id,
            ),
            db=db,
            current_user=hr_user,
        )
        assert hired.department_id == new_dept.id
        assert hired.department_name == "Lab & Moisture Testing"
        assert hired.designation_id == new_desg.id
        assert hired.designation_name == "Lead Lab Analyst"
        print("[PASS] hire-json mapped employee to Department & Designation")

        # 4. Filter master list by department_id & designation_id
        filtered = list_all_employees(
            role=None,
            is_active=None,
            search=None,
            department_id=new_dept.id,
            designation_id=new_desg.id,
            skip=0,
            limit=50,
            db=db,
            current_user=hr_user,
        )
        assert filtered["total"] == 1
        assert filtered["items"][0].department_name == "Lab & Moisture Testing"
        assert filtered["items"][0].designation_name == "Lead Lab Analyst"

        # 5. Quick remapping endpoint PATCH /staff/hr/{user_id}/mapping
        wb_dept = next(d for d in depts if d.code == "DEPT_WEIGH")
        wb_desg = next(g for g in desgs if g.code == "DESG_WB_OP")
        remapped = map_staff_department_designation(
            user_id=hired.id,
            data=StaffMappingUpdate(department_id=wb_dept.id, designation_id=wb_desg.id),
            db=db,
            current_user=hr_user,
        )
        assert remapped.department_name == wb_dept.name
        assert remapped.designation_name == wb_desg.name

        detail = get_one(user_id=hired.id, db=db, current_user=hr_user)
        assert detail.department_id == wb_dept.id
        assert detail.designation_id == wb_desg.id
        print("[PASS] Employee directory filter & PATCH /staff/hr/{user_id}/mapping verified")

        # 6. Soft-delete custom designation & department
        delete_designation(desg_id=new_desg.id, db=db, current_user=hr_user)
        delete_department(dept_id=new_dept.id, db=db, current_user=hr_user)
        try:
            map_staff_department_designation(
                user_id=hired.id,
                data=StaffMappingUpdate(department_id=new_dept.id),
                db=db,
                current_user=hr_user,
            )
            assert False, "Deleted department should be rejected"
        except HTTPException as exc:
            assert exc.status_code == 400
            print(f"[PASS] Deleted department rejected on mapping: {exc.detail}")

        print("\nALL HR DEPARTMENT & DESIGNATION MAPPING TESTS PASSED (100%)\n")
    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
