# Security checklist (task M7.1)

Every point of the security checklist (section 9 of the plan) with how it is checked and
where the evidence is. Every check can be run again: a test name, or a command.

- **Tests** run in each service folder: `python -m pytest -q` (CI runs them on every pull
  request).
- **Live checks** run against the running stack, from the repository root, after
  `python scripts/seed_demo.py`:
  - `python scripts/check_security.py`: points 3 (locally), 4, 5, 6, 7 and 8;
  - `python scripts/check_proxy.py`: point 8 and the other proxy rules of M5.5.

  Both answer `PASS` or `FAIL` per line and change no data (every write they try is refused).
  On the servers, see the last section.

**Owner:** Djasser (task M7.1). Last full run: 2026-12-14, local stack, every line `PASS`.

## The checklist

| # | Point | How it is checked | Evidence |
|---|---|---|---|
| 1 | Passwords are hashed; login gives the same error for an unknown user and a wrong password; an inactive user cannot log in | auth tests in `services/auth/apps/accounts/tests/test_accounts.py`: `test_register_client_returns_tokens_and_hashed_password`, `test_wrong_password_and_unknown_user_give_same_401`, `test_inactive_user_cannot_login`, `test_register_rejects_bad_phone_and_weak_password` | tests (CI) |
| 2 | Tokens are RS256; the private key is only on auth | test `test_the_token_header_says_rs256` (auth `test_tokens.py`); `check_security.py`: `/run/secrets` of workers, jobs and notifications holds only `jwt_public_key` | tests; script line 3. **On the servers (M6.4):** see "To check on the servers" below |
| 3 | Tampered, expired, other-key and HS256 tokens are refused | `test_tokens.py` in every service: `services/auth/apps/accounts/tests/`, `services/workers/tests/`, `services/jobs/tests/`, `services/notifications/apps/notifications/tests/` (`test_a_tampered_token_is_refused`, `test_an_expired_token_is_refused`, `test_a_token_signed_with_another_key_is_refused`, `test_an_hs256_token_made_with_the_public_key_is_refused`) | tests (the HS256 test of workers and jobs, and the whole file of notifications, were added in M7.1) |
| 4 | Roles and owners, through Traefik: a client cannot confirm another client's request; a worker cannot call client endpoints; only staff moderate posts and requests | `check_security.py` (point 4 lines); unit tests: `test_only_the_owner_can_confirm` and `test_api_errors` (`services/jobs/apps/jobs/tests/test_confirm_worker.py`), `test_worker_cannot_create_request`, `test_worker_cannot_list_client_requests` (`test_apis.py`), `test_only_staff_can_use_the_staff_endpoints` (`test_request_moderation.py`), `test_only_staff_moderate_posts` (`services/workers/tests/test_story.py`) | 403 for each, 200 for staff |
| 5 | `/internal`: 404 from outside; from inside 403 without the service token and 403 with a user token | `check_security.py` (point 5 lines; it also checks that the right service token gives 200, so the 403 is the permission and not a broken path); library tests `libs/sanaa_common/tests/test_internal.py` | 404, 403, 403 (200 with the token) |
| 6 | RabbitMQ: its own user and virtual host; `guest` refused on the management page and on the broker; the `sanaa` user works | `check_security.py` (point 6 lines: `guest` on `/api/whoami` and on AMQP, on the default and on the `sanaa` virtual hosts) | 401 and refused for `guest`; 200 and connected for `sanaa` |
| 7 | Secrets are not committed | `check_security.py` (point 7 lines): every secret value of `.env` is looked for with `git grep` and in the whole history (`git log --all -S`); `git check-ignore` on `.env`, `infra/env/*.env`, `infra/keys/*` and `*.pem`; `.env.example` holds `change-me` placeholders only | 0 found; all ignored; placeholders only |
| 8 | Login rate limit | `check_proxy.py` (also run by `check_security.py`, after a one-minute wait) | `401 401 401 401 401 429` |
| 9 | Only the needed ports are open | **On the servers (M6.4):** `nmap -p- <server address>` from a PC outside the team network, for each server | only port 80 of S1 (screenshot in `docs/proof/`) |
| 10 | Token lifetime | Known limit, below | `ACCESS_TOKEN_LIFETIME` 30 minutes in `services/auth/config/settings/base.py` |
| 11 | Privacy and photos (FC2, GP task A3.2) | tests listed below | tests (CI) |
| 12 | Dependencies | `pip-audit -r services/<name>/requirements.txt` for each service; `npm audit` in `frontend/` | results below |

The proxy rules of M5.5 are checked by the same script: CORS only for `ALLOWED_ORIGINS`,
`X-Content-Type-Options` and `Referrer-Policy` on every response.

## 10. Known limit: the lifetime of a token

The services verify a token alone, with the public key, and never ask auth. So when staff
disable a user, the user can no longer log in or refresh (`test_inactive_user_cannot_login`),
but an access token already given keeps working until it expires: **at most 30 minutes**.
This is the price of local validation (no call to auth on every request). A blocklist of
token ids, checked by every service, would close it; it is outside the scope of the project.

## 11. Privacy and photo tests

The tests stay in the service that owns the data (moved with the code in Phase 3).

| What | Tests |
|---|---|
| Phone numbers hidden from other users | `services/workers/tests/test_privacy.py`: `test_no_phone_number_anywhere`; `services/jobs/tests/test_privacy.py`: `test_a_worker_never_sees_a_client_phone_or_an_exact_request_position`, `test_a_client_never_sees_a_worker_phone_outside_their_own_requests`, `test_the_staff_screens_show_no_phone_and_no_position`, `test_only_the_owner_sees_the_exact_position_and_the_applicant_phones`; `services/auth/apps/accounts/tests/test_privacy.py`: `test_me_shows_only_the_connected_user`, `test_the_user_list_with_phones_is_for_other_services_only` |
| Exact positions hidden | `services/workers/tests/test_privacy.py`: `test_the_exact_base_position_is_shown_only_to_its_worker`; the jobs tests above |
| Forged or expired photo links give 404 | `services/workers/tests/test_photo_links.py` and `services/jobs/tests/test_photo_links.py`: `test_a_forged_a_cut_and_a_wrong_kind_link_give_404` / `test_a_link_of_the_wrong_kind_a_forged_link_and_a_cut_link_give_404`, `test_a_link_expires`, `test_the_media_folder_is_not_served` |
| Uploaded photos carry no GPS data | `test_uploaded_portfolio_photos_lose_their_gps_data` (workers), `test_uploaded_photos_lose_their_gps_data` (jobs) |
| A damaged photo is rejected with 400 | `services/jobs/tests/test_privacy.py`: `test_the_api_answers_400_for_a_damaged_photo_and_stores_nothing`, `test_a_photo_that_cannot_be_re_encoded_is_rejected_never_stored_as_it_is` |

## 12. Dependency audit (2026-12-14)

| Where | Command | Result |
|---|---|---|
| auth, workers, jobs, notifications | `pip-audit -r services/<name>/requirements.txt` (pip-audit 2.10.1) | With Django 6.1.3: **7 known vulnerabilities** in Django (CVE-2026-115868, CVE-2026-119642, CVE-2026-124827, CVE-2026-125673, CVE-2026-127929, CVE-2026-132092, CVE-2026-132809), all fixed in 6.1.4. **Fixed in M7.1:** Django 6.1.4 in the four services; every test suite passes; the audit then finds **no known vulnerabilities** in any service. |
| frontend | `npm audit` | **0 vulnerabilities** |

Run the audit again before the demo: a new advisory can appear at any time.

## To check on the servers (Phase 6)

These two points need the real servers; they are run in M6.4, and the screenshots go to
`docs/proof/`.

- **The private key only on S2 (point 2):** on S3, S4 and S5, from the repository folder,
  `ls infra/keys/` shows no `jwt_private.pem`, and
  `docker compose -f infra/compose/sN.yml exec <service> ls /run/secrets` shows only
  `jwt_public_key`.
- **Ports (point 9):** from a PC outside the team network, `nmap -p- <address>` of each
  server shows only port 80 on S1, and nothing on S2 to S5.
- `check_security.py` is written for the local stack, where every container runs on one
  machine (it uses `docker compose exec`). On the servers, run `python scripts/check_proxy.py
  --base http://<S1 address>` from outside, and the commands above on each server.
