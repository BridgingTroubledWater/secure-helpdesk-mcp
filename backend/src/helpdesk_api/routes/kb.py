from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import Select, or_, select

from helpdesk_api.auth import CurrentUser, DbSession, Identity, require_service
from helpdesk_api.enums import Visibility
from helpdesk_api.models import KBArticle
from helpdesk_api.schemas import KBArticleOut

router = APIRouter(prefix="/kb", tags=["kb"], dependencies=[Depends(require_service)])


def _visible_articles(me: Identity) -> Select[KBArticle]:
    stmt = select(KBArticle)
    if not me.is_staff:
        stmt = stmt.where(KBArticle.visibility == Visibility.PUBLIC)
    return stmt


@router.get("")
def search_kb(
    db: DbSession,
    me: CurrentUser,
    q: Annotated[str | None, Query(max_length=200)] = None,
    tag: Annotated[str | None, Query(max_length=40, pattern=r"^[a-z0-9-]+$")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[KBArticleOut]:
    stmt = _visible_articles(me)
    if q:
        stmt = stmt.where(
            or_(
                KBArticle.title.contains(q, autoescape=True),
                KBArticle.body.contains(q, autoescape=True),
            )
        )
    if tag:
        stmt = stmt.where(("," + KBArticle.tags + ",").contains(f",{tag},", autoescape=True))
    stmt = stmt.order_by(KBArticle.id).limit(limit)
    return [KBArticleOut.model_validate(a) for a in db.scalars(stmt)]


@router.get("/{article_id}")
def get_kb_article(
    db: DbSession, me: CurrentUser, article_id: Annotated[int, Path(gt=0)]
) -> KBArticleOut:
    article = db.scalar(_visible_articles(me).where(KBArticle.id == article_id))
    if article is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "article not found")
    return KBArticleOut.model_validate(article)
