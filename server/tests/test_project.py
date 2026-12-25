"""Things that must stay in step with each other."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.export_schema import TARGET, schema_text
from app.models import Base
from app.settings import Settings
from artwork.build import jobs
from artwork.patterns import PATTERNS
from artwork.products import PRODUCTS
from seed import catalogue, load


def test_migrations_match_the_models(connection):
    context = MigrationContext.configure(connection)
    assert compare_metadata(context, Base.metadata) == []


def test_openapi_file_is_current():
    assert TARGET.read_text(encoding="utf-8") == schema_text(), (
        "Run python -m app.export_schema, then npm run types"
    )


def test_every_pattern_and_kind_has_a_drawing():
    assert [p.slug for p in catalogue.PATTERNS] == list(PATTERNS)
    assert {k.slug for k in catalogue.KINDS} == set(PRODUCTS)


def test_every_picture_in_the_shop_is_drawn(session):
    from app.models import Picture

    wanted = {name for (name,) in session.query(Picture.name)}
    assert wanted == {job[0] for job in jobs()}


def test_loading_refuses_outside_demo_mode(monkeypatch):
    monkeypatch.setattr(
        load, "get_settings", lambda: Settings(demo_mode=False)
    )
    with pytest.raises(SystemExit, match="Stopped"):
        load.main()
