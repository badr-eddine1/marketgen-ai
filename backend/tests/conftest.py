import os
import tempfile

import pytest

# Base de test isolée et fournisseur LLM simulé, avant tout import de l'application
_db_file = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file}"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["JWT_SECRET"] = "test-secret-suffisamment-long-pour-hs256"
os.environ["MEDIA_DIR"] = os.path.join(tempfile.mkdtemp(), "media")
os.environ["IMAGE_PROVIDER"] = "template"
os.environ["EMBEDDING_PROVIDER"] = "local"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _auth(client, email="badr@example.com"):
    r = client.post("/auth/register", json={"email": email, "password": "motdepasse123", "full_name": "Badr"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    return _auth(client)


@pytest.fixture()
def other_auth(client):
    return _auth(client, "autre@example.com")


@pytest.fixture()
def profile(client, auth):
    r = client.post("/profiles", headers=auth, json={
        "name": "Baoui Store", "sector": "E-commerce", "description": "Accessoires de maison",
        "location": "Marrakech", "tone": "amical", "languages": ["fr", "darija"],
    })
    assert r.status_code == 201, r.text
    return r.json()
