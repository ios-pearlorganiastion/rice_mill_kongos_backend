"""Master Runner: Executes all 6 Kognos Rice Mill CRM test suites in order."""
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SUITES = [
    "01_test_auth_roles_and_dashboards.py",
    "02_test_procurement_inward_qc_settlement.py",
    "03_test_godown_milling_packaging_dispatch.py",
    "04_test_accounts_and_notifications.py",
    "05_test_hr_attendance_and_payroll.py",
    "06_test_appointments_and_topics.py",
]


def main():
    for name in SUITES:
        path = SCRIPTS_DIR / name
        print(f"\n{'=' * 65}\nRUNNING: {name}\n{'=' * 65}")
        res = subprocess.run([sys.executable, str(path)], check=False)
        if res.returncode != 0:
            print(f"\n[FAILED] {name} exited with code {res.returncode}")
            sys.exit(res.returncode)
    print(f"\n{'=' * 65}\nALL {len(SUITES)} BACKEND TEST SUITES PASSED!\n{'=' * 65}")


if __name__ == "__main__":
    main()
