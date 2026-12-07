"""Add staged synthetic dossiers to an existing demo database once."""

import json

from app.repositories.demo_cases import seed_demo_cases

if __name__ == "__main__":
    print(json.dumps(seed_demo_cases(), ensure_ascii=False))
