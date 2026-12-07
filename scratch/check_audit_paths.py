import os
import sys

def check_paths():
    paths = [
        "apps/api/app/main.py",
        "apps/api/app/modules/recommendation",
        "apps/api/app/modules/property_recommendation",
        "apps/api/app/modules/revenue_intelligence",
        "apps/api/app/modules/revenue_autopilot",
        "apps/api/app/modules/autonomous_loop",
        "apps/api/app/modules/communication",
        "apps/api/app/modules/calendar",
        "apps/api/app/modules/inventory",
        "apps/api/app/modules/onboarding",
        "apps/api/app/modules/integrations",
        "apps/api/app/modules/billing",
        "apps/api/app/modules/intelligence",
        "apps/web/src/app/dashboard",
        "apps/web/src/app/portal"
    ]
    for p in paths:
        exists = os.path.exists(p)
        is_dir = os.path.isdir(p) if exists else False
        print(f"{p:<55} -> Exists: {str(exists):<5} (IsDir: {is_dir})")

if __name__ == "__main__":
    check_paths()

