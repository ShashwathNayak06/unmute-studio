from uuid import uuid4

from app.models.platform import StyleProfile, User
from app.schemas.personality import Profile
from app.services.personality import ConsentConflict, Snapshot


class Profiles:
    def __init__(self, db):
        self.db = db

    def read(self, owner):
        row = self.db.get(StyleProfile, owner, populate_existing=True)
        return Snapshot(Profile.model_validate(row.preferences), row.version) if row else None

    def write(self, owner, profile, expected):
        self.db.get(User, owner, with_for_update=True)
        row = self.db.get(StyleProfile, owner, populate_existing=True)
        if (row.version if row else None) != expected:
            raise ConsentConflict
        if profile is None:
            self.db.delete(row)
        else:
            row = row or StyleProfile(owner_id=owner)
            row.version = uuid4()
            row.preferences = profile.model_dump(mode="json")
            self.db.add(row)
        self.db.commit()

    def delete(self, owner, expected):
        self.write(owner, None, expected)
