from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.repositories.catalog import CatalogRepository
from app.services.catalog import CatalogService


def get_catalog_service(
    session: Annotated[Session, Depends(get_session)],
) -> CatalogService:
    return CatalogService(CatalogRepository(session))
