from fastapi import APIRouter, Response

router = APIRouter()


# Liveness health check
@router.head("/")
def head_root() -> Response:
    return Response(status_code=200)
