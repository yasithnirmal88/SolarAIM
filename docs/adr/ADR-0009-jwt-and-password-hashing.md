# ADR-0009: JWT and password hashing
Date: 2026-10-21   Status: accepted
## Context
Phase 6 signs in one master user and protects the REST API with an access token. `plans/00-decisions.md` left the hashing library, the JWT algorithm, and the expiry provisional: argon2, HS256, and a 12-hour access token. The seed command already stores the master password with `argon2-cffi`'s `PasswordHasher()` and no constructor arguments. `JWT_SECRET` is already required and rejected when blank. `JWT_ALGORITHM` defaults to `HS256` and rejects `none`. `JWT_EXPIRES_MINUTES` defaults to 720.

The phase file leaves out refresh tokens, password reset, rate limiting, and roles. The task notes also leave out a token denylist. Logout is a client action.

No parameter study was run. The choice is to keep the hasher the seed already uses, and the algorithm and lifetime already set on `Settings`.
## Decision
- Passwords are hashed and verified with `argon2-cffi` 25.1.0 `PasswordHasher()` and no arguments. In that install the library defaults are Argon2id, time cost 3, memory cost 65536, parallelism 4, hash length 32, and salt length 16. `hash_password` and `verify_password` in `app/services/auth/service.py` use that hasher. A bad hash or a mismatch returns false.
- Access tokens are HS256 via PyJWT 2.15.1. Claims are `sub` (the user id as a UUID string), `iat`, and `exp`. The lifetime is `JWT_EXPIRES_MINUTES`, default 720 (12 hours). The signing key is `JWT_SECRET`.
- The client sends `Authorization: Bearer <access_token>`. Login is JSON `{"username", "password"}` and returns `{"access_token", "token_type": "bearer", "expires_at"}`. `expires_at` is timezone-aware UTC.
- There is no refresh token and no denylist. `POST /api/v1/auth/logout` requires a valid token and returns 204. The token stays valid until `exp`. The client discards it.
- An unknown username and a wrong password both return 401 `unauthenticated`. The unknown-username path still runs argon2 verify against a hash of the string `timing-dummy`, so the two failures take the same kind of work. An inactive user whose password matches returns 403 `forbidden`. A wrong password on an inactive user is 401, because the active check runs after the password matches.
- Failed login is audited as `auth.login_failed` with `resource_type=user` and `resource_id` set to the username. The password is not stored. Successful login is audited as `auth.login`.
- `require_permission(name)` returns the current user. It does not read a permission matrix. The token has no `role` claim. Phase 10 fills the check.
- `JWT_ALGORITHM` and `JWT_EXPIRES_MINUTES` stay settings. The closed values are the defaults above.
## Alternatives considered
- A different hasher, or argon2 costs other than the library defaults. Rejected: the seeded master hash was produced by `PasswordHasher()` with no arguments. Another hasher or another cost would fail verification of that hash until every password was rewritten. No cost study was run.
- RS256. Rejected: one process already requires a shared `JWT_SECRET`. Nothing in this phase verifies a token with a public key.
- Refresh tokens, or an access token much shorter than 12 hours. Rejected: the phase file leaves refresh tokens out. A 15-minute token with nowhere to renew it would make the operator sign in again through a shift. The 720-minute default already on `Settings` is the lifetime.
- A server denylist, so logout can revoke the token. Rejected: the phase file and the task notes leave the denylist out. Logout returns 204 and the token keeps working until `exp`.
## Consequences
- A token copied off the client works until `expires_at`, including after logout. The client is what ends the session.
- Every active authenticated user can call every write route. The permission name on the route is recorded for Phase 10 and is not enforced.
- Unknown username and wrong password look the same to the client. An inactive account is distinguishable only when the password is right.
- Changing `JWT_EXPIRES_MINUTES` or `JWT_ALGORITHM` is a settings change. Tokens already issued keep the expiry they were signed with.
## Phase 10 consequence

Phase 10 adds a `role` claim (`Administrator`, `Operator`, or `Viewer`) beside `sub`, `iat`, and `exp`. `require_permission` compares that claim with the fixed matrix in `app/services/auth/permissions.py`. There is still no refresh token and no denylist. Logout stays client-side. A role change therefore does not revoke a token already issued. That token keeps the role it was signed with until `exp`. `GET /api/v1/auth/me` reports the token role and its permissions. The account signs in again to receive the new role. A password must be non-blank and at most 128 characters. While `must_change_password` is set, permission-checked routes other than `/auth/me`, `/auth/logout`, and `/auth/change-password` return 403 `password_change_required`. A wrong current password on that change is 400, so the client does not clear the session.

## Evidence (links to tests, scripts, data tables)
- `backend/pyproject.toml` pins `argon2-cffi==25.1.0` and `pyjwt==2.15.1`.
- On 2026-10-21, `PasswordHasher()` in that install reported time cost 3, memory cost 65536, parallelism 4, hash length 32, salt length 16, and type Argon2id. That reading is the library default, not a tuned result.
- `backend/app/services/auth/service.py` issues and checks the token. `backend/app/core/config.py` holds the defaults.
- `backend/tests/unit/test_auth.py` and `backend/tests/integration/test_auth_routes.py` cover a valid login, a wrong password, an unknown user, an expired token, a truncated token, an inactive user, `/auth/me`, logout 204, and the failed-login audit row.
