# openspec: t21-async-sqlalchemy 4.1
from httpx2 import AsyncClient, Response
from pydantic import TypeAdapter

from app.modules.notes.schemas import NoteCreate, NotePatch, NoteResponse


async def test_get_notes(auth_client: AsyncClient, created_note: NoteResponse) -> None:
    response: Response = await auth_client.get(url="/notes")
    assert response.status_code == 200
    data = response.json()
    assert data != []
    TypeAdapter(list[NoteResponse]).validate_python(data)


async def test_get_note(auth_client: AsyncClient, created_note: NoteResponse) -> None:
    response: Response = await auth_client.get(url=f"/notes/{created_note.id}")
    assert response.status_code == 200
    NoteResponse.model_validate(response.json())


async def test_create_note(
    auth_client: AsyncClient, created_note_sample: NoteCreate
) -> None:
    response: Response = await auth_client.post(
        url="/notes", json=created_note_sample.model_dump()
    )
    assert response.status_code == 201
    data = NoteResponse.model_validate(response.json())
    assert data.title == "Test"
    assert data.content == "Content"


async def test_update_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    new_title = "New Title"
    new_content = "New Content"
    response: Response = await auth_client.put(
        url=f"/notes/{created_note.id}",
        json={"title": new_title, "content": new_content},
    )
    assert response.status_code == 200
    data = NoteResponse.model_validate(response.json())
    assert data.title == new_title
    assert data.content == new_content


async def test_update_note_partially(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    new_title = "Hello World"
    patch = NotePatch(title=new_title)
    response: Response = await auth_client.patch(
        url=f"/notes/{created_note.id}", json=patch.model_dump(exclude_unset=True)
    )
    assert response.status_code == 200
    validated_note = NoteResponse.model_validate(response.json())
    assert validated_note.title == new_title


async def test_delete_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    delete_response: Response = await auth_client.delete(
        url=f"/notes/{created_note.id}"
    )
    assert delete_response.status_code == 204
    get_response: Response = await auth_client.get(url=f"/notes/{created_note.id}")
    assert get_response.status_code == 404


async def test_update_partially_wrong_value(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.patch(
        url=f"/notes/{created_note.id}", json={}
    )
    assert response.status_code == 422


async def test_get_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.get(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_create_note_with_wrong_values(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.post(
        url="/notes",
        json={"title": "", "content": "", "tags": []},
    )
    assert response.status_code == 422


async def test_delete_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.delete(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_other_user_cannot_get_note(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    created_note: NoteResponse,
) -> None:
    response: Response = await other_auth_client.get(url=f"/notes/{created_note.id}")
    assert response.status_code == 404


async def test_other_user_list_excludes_foreign_notes(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    created_note: NoteResponse,
) -> None:
    _ = auth_client, created_note
    response: Response = await other_auth_client.get(url="/notes")
    assert response.status_code == 200
    assert response.json() == []
