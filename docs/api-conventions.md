# ResolveAI API v1 Conventions

## Base Path & Versioning

All REST and WebSocket endpoints live under `/api/v1`. Infrastructure probes additionally expose `GET /health` at the service root for container and PaaS health checks (Docker, Render).

## Standard Response Envelope

Every HTTP response uses the `ApiResponse<T>` JSON envelope:

### Success Response

```json
{
  "success": true,
  "data": { "...": "..." },
  "error": null,
  "meta": {
    "request_id": "req-12345",
    "timestamp": "2026-12-09T08:00:00+00:00",
    "version": "0.1.0"
  }
}
```

### Error Response

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request payload or query parameters failed validation.",
    "details": [
      {
        "field": "body.email",
        "message": "value is not a valid email address",
        "type": "value_error"
      }
    ]
  },
  "meta": {
    "request_id": "req-12345",
    "timestamp": "2026-12-09T08:00:00+00:00",
    "version": "0.1.0"
  }
}
```

## Canonical Error Codes

- `VALIDATION_ERROR` (422): Pydantic schema or query validation failure.
- `NOT_FOUND` (404): Unknown route or missing domain entity.
- `METHOD_NOT_ALLOWED` (405): Unsupported HTTP verb.
- `UNAUTHORIZED` (401) / `FORBIDDEN` (403): Reserved for Stage 2 authentication & RBAC.
- `MODULE_NOT_IMPLEMENTED` (501): Reserved boundary endpoint scheduled for Stage 2 or Stage 3.
- `SERVICE_UNAVAILABLE` (503): Required downstream dependency unreachable.
- `INTERNAL_ERROR` (500): Unhandled server exception (internal details masked when `DEBUG=false`).

## Correlation Headers

Clients may supply `X-Request-ID`. If omitted, the API generates a UUIDv4 and returns it in both the `X-Request-ID` response header and `meta.request_id`.

## WebSocket Handshake (`/api/v1/ws/session`)

1. Server accepts connection and emits `{"event": "session.ready", "connection_id": "...", "stage": "foundation"}`.
2. Client may send `{"event": "ping"}`; server replies with `{"event": "pong", "connection_id": "..."}`.
3. Stage 2 will extend this channel for multiplexed audio frames and streaming transcript/agent events.
