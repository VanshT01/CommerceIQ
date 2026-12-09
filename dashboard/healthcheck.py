"""`python -m dashboard.healthcheck` - exits non-zero if the dashboard's data backend is unusable."""
import json
import sys

from dashboard.services.data_service import DataService

if __name__ == "__main__":
    h = DataService().health()
    print(json.dumps(h))
    sys.exit(0 if h.get("ok") else 1)
