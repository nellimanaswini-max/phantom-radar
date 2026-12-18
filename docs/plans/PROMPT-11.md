# PROMPT 11 Plan — Security Core

1. Inspect `settings.py`, `main.py`, `orm.py`, `base.py`, `sqlite.py`, `daily_list.py`, `stub_auth.py`, `test_skeleton.py`, and `web/app/skeleton/page.tsx`.
2. Add `docs/adr/0004-argon2.md` recording OWASP Argon2id parameters (`m=64MiB, t=3, p=1`).
3. Create `server/app/security/` modules: `passwords.py` (Argon2id + common password guard + constant-time), `sessions.py` (256-bit opaque cookie + SHA-256 hash + idle/absolute expiry + rotation), `lockout.py`, `rate_limit.py`, `csrf.py`, `policy.py` (deny-by-default), `middleware.py` (CSP/headers + size caps), and `audit.py` (hash chain + verification).
4. Add `PasswordResetTokenORM` + Alembic migration `0003_password_reset_tokens.py`, plus `AuthRepository` methods in `base.py` / `sqlite.py` (no forbidden names; revoke all user sessions, consume invite/reset atomically).
5. Create `server/app/services/access_service.py`, `server/cli/create_admin.py` (interactive `getpass`), and `server/cli/verify_audit.py`.
6. Build `server/app/routers/auth.py`, wire real session auth into `daily_list.py` & `main.py`, delete `stub_auth.py`, and update `web/app/skeleton/page.tsx` + `test_skeleton.py`.
7. Add `server/tests/security/test_security_core.py` covering every T11 requirement and run `pytest server/tests/security -v` + full local `ci`.
