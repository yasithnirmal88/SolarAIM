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

`GET /api/v1/auth/me` returns the account that token belongs to: id, username, email, whether it is active, the role stored in the token, that role's permissions, and whether the password must be changed.

Health checks do not use the token. They stay at `GET /health/live` and `GET /health/ready`.

## Sign out

Discard the token in the browser or the tool that stored it. `POST /api/v1/auth/logout`, with the same `Authorization` header, returns an empty 204 response. The server does not take the token back. A copy of the token keeps working until `expires_at`.

There is no second, longer-lived token. When `expires_at` has passed, sign in again.

## Roles

Three roles are seeded. Each account has exactly one.

| What they can do | Administrator | Operator | Viewer |
|---|---|---|---|
| View assets, readings, cycles, flags, alerts, maintenance, baselines, and source health | yes | yes | yes |
| Acknowledge and resolve alerts | yes | yes | no |
| Create and update maintenance tasks | yes | yes | no |
| Turn string monitoring on or off | yes | yes | no |
| Edit detection, baseline, and notification settings | yes | no | no |
| Run a cycle, rebuild baselines, sync assets, confirm asset mappings, send a test notification | yes | no | no |
| Create users and change roles | yes | no | no |

The seeded `master` account is an Administrator. A call the role cannot make returns 403. The message is `forbidden`, or `password_change_required` when the account still has a temporary password.

The access token carries the role. There is no list of cancelled tokens. After an administrator changes someone's role, that person's current token keeps the old role until it expires. They sign in again to pick up the new role. `GET /api/v1/auth/me` shows the role on the token they are using.

## Add an account

An administrator calls `POST /api/v1/users` with a username, a temporary password, a role (`Administrator`, `Operator`, or `Viewer`), an optional email, and `receive_alert_emails`. The new account must change that password on the next sign-in, with `POST /api/v1/auth/change-password` (`current_password` and `new_password`). A wrong current password is a validation error. It does not end the sign-in.

`PATCH /api/v1/users/{id}` changes the role, whether the account is active, and whether that person receives alert email. `POST /api/v1/users/{id}/reset-password` sets another temporary password and requires a change at the next sign-in.

Alert email goes to the addresses in notification settings and to active users who opted in and have an email. The same address is used once. Minimum severity stays one plant-wide setting.

The command `python -m app.cli create-user` still creates an Administrator. Use the users API for an Operator or a Viewer.
