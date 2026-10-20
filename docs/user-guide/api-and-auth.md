# Sign in

SolarAIM has one account at this stage, the master user created by the seed command. The username is `master`. The password is the one supplied as `SEED_MASTER_PASSWORD` when that command ran.

Start the backend with the steps in `backend/README.md`. Then open `http://127.0.0.1:8000/docs`.

## Get a token

In the auth section of that page, choose `POST /api/v1/auth/login`. Send:

```json
{"username": "master", "password": "<the seed password>"}
```

A successful sign-in returns three fields:

| Field | Meaning |
|---|---|
| `access_token` | The token to send on later calls |
| `token_type` | `bearer` |
| `expires_at` | When the token stops working, in UTC. The default lifetime is 12 hours |

An unknown username and a wrong password both come back as unauthenticated. The message does not say which one it was. An inactive account, after the right password, comes back as forbidden.

## Send the token

On every later call, set this header:

```text
Authorization: Bearer <access_token>
```

`GET /api/v1/auth/me` returns the account that token belongs to: id, username, email, and whether it is active.

Health checks do not use the token. They stay at `GET /health/live` and `GET /health/ready`.

## Sign out

Discard the token in the browser or the tool that stored it. `POST /api/v1/auth/logout`, with the same `Authorization` header, returns an empty 204 response. The server does not take the token back. A copy of the token keeps working until `expires_at`.

There is no second, longer-lived token. When `expires_at` has passed, sign in again.
