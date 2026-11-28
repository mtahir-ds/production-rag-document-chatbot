# Swagger UI screenshots

These are real captures of the running service at `http://127.0.0.1:8010/docs`
on 2026-11-28, not mockups. They were produced by executing the endpoints from
Swagger UI against the local app with Qdrant Cloud and the configured providers.

| File | Endpoint | Result |
|------|----------|--------|
| `swagger-01-endpoints.jpeg` | `/docs` | OpenAPI overview with authentication, documents, chat, observability and system groups |
| `swagger-02-upload-201.jpeg` | `POST /api/documents/upload` | `201 Created` for `swagger_demo.txt` (1 chunk, 161 bytes) |
| `swagger-03-duplicate-409.jpeg` | `POST /api/documents/upload` | `409 Conflict` for re-uploading the same bytes, with the duplicate document ID |
| `swagger-04-list-200.jpeg` | `GET /api/documents` | `200 OK` listing the uploaded demo file and the existing HR policy |
| `swagger-05-delete-204.jpeg` | `DELETE /api/documents/{document_id}` | `204 No Content` after deleting the demo document |
| `swagger-06-chat-200.jpeg` | `POST /api/chat/ask` | `200 OK` with a grounded answer, one citation, `retrieved_count`, and the retrieved chunk with its similarity score |

The demo document was deleted again after the capture, so it is not part of the
working corpus.
