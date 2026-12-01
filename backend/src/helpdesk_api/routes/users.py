from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from helpdesk_api.auth import CurrentUser, DbSession, require_service
from helpdesk_api.models import User
from helpdesk_api.schemas import UserOut

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_service)])


@router.get("/{user_id}", response_model=UserOut, response_model_exclude_none=True)
def get_user(db: DbSession, me: CurrentUser, user_id: Annotated[int, Path(gt=0)]) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    out = UserOut.model_validate(user)
    # The MCP server applies the fine-grained redaction. As a second layer, staff
    # contact details never leave this API for plain employees.
    if not me.is_staff:
        out = out.model_copy(update={"email": None, "phone": None, "manager_id": None})
    return out
