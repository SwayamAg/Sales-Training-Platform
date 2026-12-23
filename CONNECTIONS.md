# How everything is connected

This guide follows a request from the moment you run `start.py` until the answer comes back to your screen. At each step it points to the line of code that makes the connection, written as `file:line`.

Related docs: [breakdown.md](breakdown.md) explains what each feature does, [db.md](db.md) covers every database, and [backend.md](backend.md) describes each backend file.

---

## 1. The big picture

The browser never talks to the services directly. Every request goes through two stops first: the UI server, then the gateway.

```
                         Browser (http://127.0.0.1:8011)
                                    │
                                    │  fetch('/api/...')  + "Authorization: Bearer <login token>"
                                    ▼
                   ┌──────────────────────────────────┐
                   │  UI server  frontend-v2/serve.py │  :8011
                   │  files → served directly         │
                   │  /api/* → passed on unchanged    │
                   └──────────────────────────────────┘
                                    │
                                    ▼
                   ┌──────────────────────────────────┐
                   │  Gateway  microservices/gateway  │  :8000
                   │  1. checks the login (asks 8001) │
                   │  2. picks the right service      │
                   │  3. swaps the token for          │
                   │     X-Internal-Token + X-User-*  │
                   └──────────────────────────────────┘
        ┌─────────┬─────────┬─────────┬────┴────┬─────────┬─────────┬─────────┐
        ▼         ▼         ▼         ▼         ▼         ▼         ▼         ▼
    core-auth    pdf       mcq      video   assessment roleplay analytics  monolith
      8001      8002      8003      8004      8005      8006      8007      8010
    users,    reading,  questions  videos    tests,    leads,   reports   products,
    login     search                         grading   calls    (no DB)   videos list,
                                                                          roleplay
                                                                          scenarios
```

**In short:**
- **Frontend → UI server:** the browser calls `/api/...` on the same address it loaded the page from.
- **UI server → gateway:** anything under `/api/` is passed on to port 8000 unchanged.
- **Gateway → services:** the gateway checks who you are, then calls the right service.
- **Services → services:** some services call each other directly, for example to refresh skills after a test. Those calls carry a secret service token.
- **Services → database:** each service has its own SQLite file (see [db.md](db.md)).
- **Services → AI:** calls go to Ollama on `localhost:11434`.

---

## 2. `start.py`: the starting point

Like `app.py` for a Streamlit app, `python start.py` starts the whole project.

| What happens | Where |
|---|---|
| The list of services, ports and the Python app each one runs | `start.py:18-26` |
| The gateway entry | `start.py:28` |
| The UI server's port and file | `start.py:29-30` |
| Ports left over from an earlier run are freed | `start.py:58`, called at `start.py:97` |
| Each service is started as `python -m uvicorn <module>:app --port <port>` | `start.py:165-166` |
| The gateway is started last, after the services | `start.py:182-183` |
| The UI server (`frontend-v2/serve.py`) is started | `start.py:196-204` |
| The browser is opened on 8011 | `start.py:91` |

How to read the app strings in `start.py:19-28`:
- `"microservices.pdf_service.main:app"` means "in the file `microservices/pdf_service/main.py`, use the variable `app`".
- That variable is a FastAPI app, and every `@app.get(...)` or `@app.post(...)` in that file is one endpoint.

| Port | Started from | The `app = FastAPI(...)` line |
|---|---|---|
| 8000 | `microservices.gateway.main:app` | [microservices/gateway/main.py:59](microservices/gateway/main.py#L59) |
| 8001 | `microservices.core_auth_service.main:app` | [microservices/core_auth_service/main.py:32](microservices/core_auth_service/main.py#L32) |
| 8002 | `microservices.pdf_service.main:app` | [microservices/pdf_service/main.py:40](microservices/pdf_service/main.py#L40) |
| 8003 | `microservices.mcq_gen_service.main:app` | [microservices/mcq_gen_service/main.py:36](microservices/mcq_gen_service/main.py#L36) |
| 8004 | `microservices.video_gen_service.main:app` | [microservices/video_gen_service/main.py:70](microservices/video_gen_service/main.py#L70) |
| 8005 | `microservices.assessment_engine.main:app` | [microservices/assessment_engine/main.py:37](microservices/assessment_engine/main.py#L37) |
| 8006 | `microservices.roleplay_service.main:app` | [microservices/roleplay_service/main.py:41](microservices/roleplay_service/main.py#L41) |
| 8007 | `microservices.analytics_service.main:app` | [microservices/analytics_service/main.py:15](microservices/analytics_service/main.py#L15) |
| 8010 | `backend.main:app` | [backend/main.py:47](backend/main.py#L47) |
| 8011 | `frontend-v2/serve.py` (plain Python, not FastAPI) | [frontend-v2/serve.py](frontend-v2/serve.py) |

---

## 3. The frontend: from a click to `fetch()`

### 3.1 How the page loads
1. The browser opens `http://127.0.0.1:8011/`, and `serve.py` sends back `frontend-v2/index.html` (`serve.py:72-87`).
2. `index.html` loads one script: `<script type="module" src="js/app.js">` (`index.html:16`).
3. `app.js` holds the list of pages and the JS file each one uses:
   - admin pages: `app.js:5-16`
   - learner pages: `app.js:22-29`

   For example: `{ id: 'videos', ..., mod: './admin/videos.js' }`.
4. The address after `#` decides the page. `#/admin/videos`, for example, loads `admin/videos.js`. This happens in `route()` (`app.js:43`), which is called on every address change (`app.js:41`).
5. The page file is loaded on demand with `await import(page.mod)` (`app.js:129`). Its `render()` function then draws the page (`app.js:131`).

### 3.2 The single function every page uses to call the backend
Every call to the backend goes through `api()` in [frontend-v2/js/core.js:17](frontend-v2/js/core.js#L17):

```js
export async function api(path, { method = 'GET', body, form, quiet401 } = {}) {
  if (S.token) headers.Authorization = `Bearer ${S.token}`;      // core.js:19  ← login token attached
  const res = await fetch(`/api${path}`, { method, headers, body: payload });  // core.js:23
  if (res.status === 401 && S.user && !quiet401) { ... sign out ... }          // core.js:26
```

So `api('/reports/executive')` becomes `GET http://127.0.0.1:8011/api/reports/executive`, sent with your login token.

### 3.3 Signing in and keeping the token
| Step | Where |
|---|---|
| The sign-in form calls `api('/auth/login', { method: 'POST', body: { email, password } })` | `app.js:175` |
| The answer (token and user) is saved in the browser's localStorage | `saveSession`, `core.js:46-48` |
| On a page refresh it is read back | `restoreSession`, `core.js:50` |
| Signing out deletes it | `signOut`, `core.js:57` |

### 3.4 One call loads most of the data
After sign-in, `loadData()` calls `api('/bootstrap')` (`core.js:38`). One answer contains your users, products, videos, tests, results and leads. Most pages read from `S.data` instead of calling the backend again (for example `videoPackages()` at `core.js:166`).

### 3.5 Plain links (PDFs, videos)
A plain link such as `<a href>` cannot send a header, so `authUrl()` adds `?token=...` to the address instead (`core.js:35`). The gateway accepts that form too (`gateway/identity.py:22`).

### 3.6 Which page calls which API
Each entry is `line: path`, the first place that page calls the path. The actual address is `/api` + path.

**Admin pages (`frontend-v2/js/admin/`)**

| File | Calls |
|---|---|
| `content.js` | `225: /documents/upload` (upload a brochure) · `263: /questions/generate-batch` · `195: /admin/auto-generation/{id}` (progress) · `257: /policies/...` · `258: /admin/policies/...` |
| `videos.js` | `17: /admin/auto-generation` · `152: /assets/{id}/render-video`, `/stop-render`, `/approve` · `80: /admin/policies/...` · `93: /policies/...` · `170: /admin/assets/assign` |
| `questions.js` | `101: /question-bank/bulk-update` · `107: /question-bank/review` · `121: /question-bank/delete-bulk` · `192: /questions/{id}` |
| `tests.js` | `271: /tests/compose` · `65: /assessments/{id}/...` · `257: /questions/generate-batch` · `260: /question-bank/bulk-update` |
| `roleplay.js` | `15: /roleplay/scenarios` · `16: /roleplay/progress`, `/roleplay/assignments` · `58: /roleplay/assignments/{id}` |
| `leads.js` | `127: /admin/leads/bulk-upload` · `114: /admin/leads/template` · `80: /admin/leads/bulk-assign` · `176-198: /admin/leads/rules...` · `266: /admin/leads/performance` · `270: .../performance/apply` |
| `reports.js` | `85: /reports/executive` · `122: /reports/team-skills` · `131: /reports/executive/ai-summary` · `145: /reports/learner/{id}` |
| `users.js` | `42: /users/{id}` |
| `teams.js` | `8: /admin/teams` · `31: /admin/teams/{id}` |
| `dashboard.js` | `198: /channels` · `206: /channels/{name}` |

**Learner pages (`frontend-v2/js/learner/`)**

| File | Calls |
|---|---|
| `home.js` | `90: /roleplay/my-path` |
| `videos.js` | `88: /progress` (video watched) · `119: /learning/study-notes` |
| `assessments.js` | `88: /assessments/{id}/questions` (get the paper) · `151: /users/{id}/violation` (proctoring) · `173: /assessments/submit` |
| `roleplay.js` | `15: /roleplay/scenarios`, `/roleplay/attempts`, `/roleplay/my-path` · `24: /roleplay/health` · `94: /roleplay/sessions` (start a call) |
| `call.js` | `93: /roleplay/sessions/{id}/message`, `/end`, `/abandon` · `96: /leads/{id}/chat`, `/evaluate` · `117: /tts` (customer voice) · `284: /roleplay/attempts` |
| `leads.js` | `33: /leads/my-profile` · `34: /leads/practice` · `86: /leads/{id}/guidance` |
| `insights.js` | `15: /roleplay/attempts` · `104: /reports/learner/{id}/coaching` · `114: /roleplay/sessions/{id}/report` |

---

## 4. The UI server (8011): a simple pass-through

[frontend-v2/serve.py](frontend-v2/serve.py) does two jobs:

| Job | Where |
|---|---|
| Decides which paths to pass on: `/api/`, `/generated/`, `/uploads/`, `/static/` | `serve.py:22` |
| Looks at each request and passes it on or serves a file | `_route()`, `serve.py:89-96` |
| Passes the request to the gateway unchanged: method, headers (including your token) and body | `_proxy()`, `serve.py:41-69`; the call itself is `conn.request(...)` at `serve.py:49` |
| Serves a file from `frontend-v2/` | `_static()`, `serve.py:72` |
| Where the gateway is (default `http://127.0.0.1:8000`) | `serve.py:21` |

Because the browser only ever sees one address (8011), there are no cross-origin (CORS) problems.

---

## 5. The gateway (8000): the traffic controller

### 5.1 What happens to every `/api` request
```
request ──► does a gateway route match? ──yes──► that module's function (sections 5.3-5.4)
                    │
                    no
                    ▼
            to_monolith()  gateway/main.py:101  ──► checks the login, then forwards to 8010
```

| Step | Where |
|---|---|
| The gateway's route files are registered, in this order: auth, bootstrap, questions, assessments, roleplay, analytics, videos, uploads | `gateway/main.py:89-96` |
| **Catch-all:** any `/api/...` path without a gateway route goes to the monolith | `gateway/main.py:100-111` |
| `/api/internal/...` is always refused from outside | `gateway/main.py:106-107` |
| At startup: one HTTP client per service is created, and the render-checking loop starts | `gateway/main.py:42-55` |

### 5.2 Checking the login and passing on who you are
| Step | Where |
|---|---|
| The token is read from `Authorization: Bearer ...` or `?token=` | `bearer_token()`, `gateway/identity.py:18-22` |
| The gateway asks core-auth whether the token is valid: `POST 8001 /auth/verify` | `gateway/identity.py:37` |
| The answer is cached briefly, so each click does not ask again | `gateway/identity.py:46-47` |
| `require_admin()` refuses non-admins with 403 | `gateway/identity.py:58-63` |
| **The handover:** your token is replaced by the service token plus `X-User-ID`, `X-User-Role` and `X-User-Channel` | `user_headers()`, `gateway/identity.py:66-69` |
| How the service token is made (an HMAC of the shared secret in `.auth_secret`) | `gateway/upstreams.py:50-60` |
| The addresses of all services | `gateway/config.py:22-29` |
| One client per service; pdf, mcq and video add the service token automatically | `gateway/upstreams.py:35-42` |
| The generic "copy this request to that service" function | `forward()`, `gateway/proxy.py:13` (swaps the headers at `proxy.py:21-23`) |

### 5.3 Simple pass-through routes
Most gateway routes check who is calling, change the path a little, and pass the request on.

| Browser calls `/api/...` | Gateway file:line | Goes to service | Service file:line |
|---|---|---|---|
| `POST /auth/login` | `gateway/auth.py:34` (call at `:38`) | 8001 `POST /auth/login` | `core_auth_service/main.py:129` |
| `GET/POST/PUT/DELETE /users...` | `gateway/auth.py:48-79` | 8001 `/users...` | `core_auth_service/main.py:257-311` |
| `/admin/teams...` | `gateway/auth.py:83-104` | 8001 `/teams...` | `core_auth_service/main.py:327-356` |
| `/policies/channels`, `/channels...` | `gateway/auth.py:107-122` | 8001 `/channels...` | `core_auth_service/main.py:368-384` |
| `POST /tests/compose` | `gateway/assessments.py:40` (looks up the questions in 8003 at `:51`) | 8005 `POST /tests` | `assessment_engine/main.py:96` |
| `PUT /assessments/{id}/window`, `/assign` | `gateway/assessments.py:58`, `:64` | 8005 the same paths | `assessment_engine/main.py:135`, `:159` |
| `POST /assessments/{id}/approve`, `/approve-bulk`, `DELETE` | `gateway/assessments.py:70-85` | 8005 | `assessment_engine/main.py:170-192` |
| `GET /assessments/{id}/questions` | `gateway/assessments.py:108` | 8005 `GET /assessments/{id}/paper` | `assessment_engine/main.py:250` |
| `POST /assessments/submit` | `gateway/assessments.py:115` | 8005 `POST /attempts` | `assessment_engine/main.py:287` |
| `POST /users/{id}/violation` | `gateway/assessments.py:121` | 8005 `POST /proctor/events` | `assessment_engine/main.py:488` |
| `GET /admin/proctor-events` | `gateway/assessments.py:100` | 8005 `GET /proctor/events` | `assessment_engine/main.py:497` |
| `/leads/assign`, `/admin/leads/bulk-assign` | `gateway/roleplay.py:38`, `:44` | 8006 `/leads/assign`, `/leads/bulk-assign` | `roleplay_service/main.py:117`, `:140` |
| `/admin/leads/template`, `/bulk-upload` | `gateway/roleplay.py:50`, `:56` | 8006 `/leads/template`, `/leads/bulk-upload` | `roleplay_service/main.py:160`, `:166` |
| `/admin/leads/rules...` | `gateway/roleplay.py:67-100` | 8006 `/leads/rules...` | `roleplay_service/main.py:249-298` |
| `/admin/leads/performance(/apply)` | `gateway/roleplay.py:103`, `:109` | 8006 the same paths | `roleplay_service/main.py:317`, `:326` |
| `GET /leads/my-profile`, `/leads/practice` | `gateway/roleplay.py:116`, `:122` | 8006 | `roleplay_service/main.py:335` |
| `GET /leads/{id}/guidance` | `gateway/roleplay.py:129` | 8006 | `roleplay_service/main.py:364` |
| `POST /leads/{id}/chat` | `gateway/roleplay.py:135` | 8006 | `roleplay_service/main.py:376` |
| `POST /leads/{id}/evaluate` | `gateway/roleplay.py:141` | 8006 | `roleplay_service/main.py:385` |
| `POST /tts` | `gateway/roleplay.py:147` | 8006 `/tts` | `roleplay_service/main.py:515` |
| `GET /reports/executive` | `gateway/analytics.py:36` | 8007 | `analytics_service/main.py:38` |
| `GET /reports/team-skills` | `gateway/analytics.py:43` | 8007 | `analytics_service/main.py:50` |
| `POST /reports/executive/ai-summary` | `gateway/analytics.py:50` | 8007 | `analytics_service/main.py:57` |
| `GET /reports/learner/{id}` | `gateway/analytics.py:56` | 8007 | `analytics_service/main.py:76` |
| `POST /reports/learner/{id}/coaching` | `gateway/analytics.py:62` | 8007 | `analytics_service/main.py:88` |
| `GET /reports/leaderboard` | `gateway/analytics.py:69` | 8007 | `analytics_service/main.py:115` |
| `GET /users/{id}/phases`, `/progress` | `gateway/analytics.py:75`, `:81` | 8007 | `analytics_service/main.py:122`, `:131` |

The pass-through helper in each gateway file is `_relay()`:
- `gateway/auth.py:21` → `ctx.ups.auth.request(...)`
- `gateway/assessments.py:24` → `ctx.ups.assessment.request(...)`
- `gateway/roleplay.py:24` → `ctx.ups.roleplay.request(...)`
- `gateway/analytics.py:20` → `ctx.ups.analytics.request(...)`

### 5.4 Routes where the gateway does more work
These routes call more than one service.

| Browser calls `/api/...` | Gateway function | What it calls, in order |
|---|---|---|
| `GET /bootstrap` | `bootstrap()`, `gateway/bootstrap.py:42` | 8010 `/api/bootstrap` (`:52`), 8001 `/export/bootstrap` (`:55`), 8005 `/export/tests` and `/export/attempt-rows` (`:56-57`), 8006 `/export/attempt-rows` and `/export/leads` (`:58-59`). It then merges everything into one answer |
| `POST /documents/upload` | `upload()`, `gateway/uploads.py:119` | 8010 `/api/documents/upload` saves the file (`:134`), then starts `auto_generate()` in the background (`:143`); see example 7.2 |
| `GET /question-bank` | `gateway/questions.py:134` | 8003 `GET /questions` (`:143`) |
| `POST /questions/generate-batch` | `generate_batch()`, `gateway/questions.py:147` | 8003 `POST /questions/generate` (`:159`), then `POST /questions/copy` for each extra channel (`:169`) |
| `POST /questions/add`, `PUT /questions/{id}` | `gateway/questions.py:177`, `:196` | 8003 `POST /questions` (`:184`), `PATCH /questions/{id}` (`:207`) |
| `POST /question-bank/review`, `/bulk-update`, `/delete-bulk` | `gateway/questions.py:212-246` | 8003 `POST /questions/bulk-update` (`:223`, `:235`), `/questions/delete-bulk` (`:246`) |
| `POST /assets/{id}/render-video` | `render_video()`, `gateway/videos.py:86` | 8010 reads the video (`:90`), 8004 `POST /videos/render-script` (`:44`), 8010 saves the job id (`:47`) |
| `POST /assets/{id}/stop-render` | `stop_render()`, `gateway/videos.py:105` | 8010 reads the video (`:110`), 8004 `GET /jobs` (`:114`), 8004 `POST /jobs/{id}/cancel` (`:118`), 8010 resets the status (`:125`) |
| `POST /content/module` | `gateway/videos.py:78` | 8004 script, then 8010 saves the module, then rendering starts |
| `GET /generated/{file}` | `gateway/videos.py:133` | The file comes from 8004 `/videos/{name}` if it is there (`:137`), otherwise from 8010 (`:138`) |
| `POST /admin/policies/{id}/regenerate-modules` | `gateway/uploads.py:89` | 8010 product info (`:100`), then the same course flow as an upload |
| `GET /admin/auto-generation(/{id})` | `gateway/uploads.py:151`, `:161` | Reads progress from the gateway's own small DB (`gateway/links.py`) |
| `PUT/DELETE /policies/{id}`, `POST .../approve` | `_policy_change()`, `gateway/roleplay.py:181-196` | 8010 makes the change (`:162`), then 8006 `/guidance/invalidate` (`:168`), and on delete 8005 `/policies/{id}/retire` (`:170`) |

### 5.5 Everything else goes to the monolith (8010)
Any path not listed above reaches `to_monolith()` (`gateway/main.py:101`). The main ones:

| `/api/...` | Monolith file:line |
|---|---|
| `/roleplay/scenarios`, `/sessions`, `/sessions/{id}/message`, `/end`, `/abandon`, `/report`, `/attempts`, `/my-path`, `/progress`, `/assignments`, `/health` | `backend/roleplay_routes.py:225-741` (all paths start with `/api/roleplay`, set at `:40`) |
| `/learning/study-notes` | `backend/main.py:459` |
| `/progress` | `backend/main.py:423` |
| `/assets/{id}/approve`, `/assets/approve-bulk`, `DELETE /assets/{id}` | `backend/main.py:266`, `:288`, `:277` |
| `/admin/policies/{id}/archive` | `backend/main.py:324` |
| `/policies/{id}/pdf` (View Original PDF) | `backend/main.py:199` |
| `/admin/assets/assign`, `/admin/policies/{id}/assign` | `backend/ext_routes.py:12`, `:27` |
| `/ai/chat`, `/ai/status` | `backend/main.py:401`, `:122` |

How the monolith knows who is calling: its middleware `auth_middleware()` (`backend/auth.py:94`) checks `X-Internal-Token` (`auth.py:116`) and then reads `X-User-ID` and `X-User-Role` into `request.state` (`auth.py:124-130`).

---

## 6. How a service knows who is calling

The gateway sends two things with every request:
1. **`X-Internal-Token`**, which proves the request came from the gateway or another service.
2. **`X-User-ID`, `X-User-Role` and `X-User-Channel`**, which say who the user is.

| Piece | Where |
|---|---|
| Making the service token (the same HMAC everywhere) | `common/service_auth.py:30` (`internal_token`) and `:44` (`internal_headers`) |
| pdf, mcq and video **refuse** any request without the token | `require_service_token(app)` at `pdf_service/main.py:48`, `mcq_gen_service/main.py:44`, `video_gen_service/main.py:79` |
| Other services read the user from the headers | `caller()`, `common/identity.py:22`; `admin()` at `:30` requires an admin |
| core-auth's internal routes accept only the service token | `Depends(internal)` at `core_auth_service/main.py:163-225` |
| The monolith's version of the check | `backend/auth.py:94-130` |

So no service ever needs your password or token. It trusts the gateway's headers, and only the gateway checks logins.

---

## 7. Five journeys, step by step

### 7.1 Signing in
```
app.js:175        api('/auth/login', POST {email, password})
core.js:23        fetch('/api/auth/login')
serve.py:49       → passed on to :8000
gateway/auth.py:34  login()  →  :38  POST 8001 /auth/login
core_auth_service/main.py:129  login()  → checks the password (passwords.py), makes a JWT (tokens.py)
                  ← {token, user}
core.js:46-48     saveSession() stores it in localStorage
core.js:38        loadData() → api('/bootstrap') → gateway/bootstrap.py:42 (collects from 5 services)
```

### 7.2 Uploading a brochure (with automatic generation)
```
admin/content.js:225   api('/documents/upload', form)
gateway/uploads.py:119 upload()                  admin check: require_admin
  uploads.py:134       → POST 8010 /api/documents/upload   (backend/main.py:173 saves the file and creates the product)
  uploads.py:143       → starts auto_generate() in the background; the browser gets its answer straight away
     uploads.py:30     auto_generate()
       documents.py:20 ensure_document()  → 8010 /api/internal/policies/{id}/file (:30)
                                          → 8002 POST /documents/upload (:37)   ← pdf-service reads and indexes it
                                              pdf_service/main.py:72
       uploads.py:40   → 8003 POST /questions/generate            (mcq_gen_service/main.py:95)
                            mcq asks 8002 for passages (grounding/retrieval.py:80 → /documents/{id}/search)
                            and asks Ollama to write questions (grounding/llm.py)
       uploads.py:49   run_course()  gateway/courses.py:82
          courses.py:87   → 8004 POST /courses           (video_gen_service/course_routes.py:44)
                              video-gen asks 8002 for the outline and chunks, and Ollama for the plan and scripts
          courses.py:105  → checks 8004 GET /courses/{id} until it is done
          courses.py:71   → 8004 GET /scripts/{video_id}
          courses.py:75   → 8010 POST /api/internal/assets/modules  (backend/internal_routes.py:79 saves the video rows)
          → rendering is queued (example 7.3)
admin/content.js:195   the page checks api('/admin/auto-generation/{id}') for progress → gateway/uploads.py:161
```

### 7.3 Rendering and stopping a video
```
admin/videos.js:152    api('/assets/{id}/render-video', POST)
gateway/videos.py:86   render_video()
  videos.py:90         → 8010 GET /api/internal/assets/{id}        (backend/internal_routes.py:69)
  videos.py:44         → 8004 POST /videos/render-script            (video_gen_service/main.py:128) → job queued
  videos.py:47         → 8010 PATCH /api/internal/assets/{id}/package  (internal_routes.py:98) saves the job id

In the background, every 5 seconds:
gateway/videos.py:180  render_sync_loop()  → sync_renders() :154
  videos.py:163        → 8004 GET /jobs/{job_id}                    (video_gen_service/main.py:162)
  videos.py:165/173    → 8010 PATCH .../package  copies the status, video URL and length onto the video

Stop:
admin/videos.js        api('/assets/{id}/stop-render', POST)
gateway/videos.py:105  stop_render()
  :114 → 8004 GET /jobs?asset_id=..   :118 → 8004 POST /jobs/{id}/cancel (video_gen_service/main.py:171)
  :125 → 8010 PATCH .../package   (status back to "Not Rendered")

Watching:
<video src="/generated/x.mp4">  → serve.py → gateway/videos.py:133 → 8004 /videos/x.mp4 (main.py:183)
```

### 7.4 Submitting a test
```
learner/assessments.js:88   api('/assessments/{id}/questions')  → gateway/assessments.py:108
                            → 8005 GET /assessments/{id}/paper (assessment_engine/main.py:250)  — no answers included
learner/assessments.js:151  on a violation: api('/users/{id}/violation') → gateway/assessments.py:121
                            → 8005 POST /proctor/events (main.py:488) → 8001 adds to cheat_count
                              (assessment_engine/main.py:493 → common/auth_client.py:29)
learner/assessments.js:173  api('/assessments/submit', POST)
gateway/assessments.py:115  → 8005 POST /attempts   (assessment_engine/main.py:287)
   main.py:287..          grades it (grading.py) and writes feedback (feedback.py → Ollama)
   main.py:337            skills.refresh()   → 8007 POST /users/{id}/skills/refresh  (common/skills.py:26)
                                               analytics_service/main.py:144 → stores the scores in 8001
   main.py:338            lead_matching.results_changed() → 8006 POST /internal/leads/auto-assign
                                               (common/lead_matching.py:24 → roleplay_service/main.py:347)
                                               roleplay then reads 8005 /export/attempts (matching.py:36) and assigns leads
   main.py:350            remedial videos: 8010 /api/internal/policies/{id}/videos (internal_routes.py:116)
← result shown on screen
```

### 7.5 A practice call
**A roleplay scenario (handled by the monolith, scored by roleplay-service):**
```
learner/roleplay.js:94   api('/roleplay/sessions', POST)   → no gateway route → to_monolith (gateway/main.py:101)
                         → backend/roleplay_routes.py:379 creates the session
learner/call.js:93       api('/roleplay/sessions/{id}/message', POST)
                         → backend/roleplay_routes.py:443
                             :473  get_roleplay_engine()
                             :476  engine.get_customer_response(...)  (backend/roleplay_engine.py → llm_provider.py → Ollama)
learner/call.js:117      api('/tts')  → gateway/roleplay.py:147 → 8006 /tts → the customer's voice
learner/call.js:93       api('/roleplay/sessions/{id}/end', POST)
                         → backend/roleplay_routes.py:499
                             :530  _scorer('/internal/scenario/score')  → 8006 (roleplay_routes.py:63 makes the call)
                                   roleplay_service/main.py:430 → scorecard.py, checks claims against the brochure via 8002
```

**A lead rehearsal (fully in roleplay-service):**
```
learner/leads.js:86      api('/leads/{id}/guidance')  → gateway/roleplay.py:129 → 8006 main.py:364
learner/call.js:96       api('/leads/{id}/chat', POST) → gateway/roleplay.py:135 → 8006 main.py:376
                             main.py:380  policy_docs.grounding_for() → brochure from 8010 (policy_docs.py:107)
                                          and its passages from 8002 (policy_docs.py:130, :193)
learner/call.js:96       api('/leads/{id}/evaluate') → gateway/roleplay.py:141 → 8006 main.py:385
                             main.py:398  score_call()   main.py:406  skills.refresh() → 8007
```

---

## 8. Services calling each other (without the gateway)

```
              ┌──────────── /export/* ─────────────┐
              ▼                                    │
 analytics(8007) ◄── skills refresh ── assessment(8005) ── auto-assign leads ──► roleplay(8006)
     │                                     ▲  │                                  │  │  │
     │ /export/*                           │  │ users, violations                │  │  │ brochure text
     ▼                                     │  ▼                                  │  │  ▼
 roleplay(8006)                 /export/attempts   core-auth(8001) ◄── users ─────┘  │  pdf(8002) ◄── mcq(8003)
 monolith(8010)                (from roleplay)                                       │      ▲  ◄── video(8004)
                                                                    monolith(8010) ◄─┘      │
                                                                         │ scenario scoring │
                                                                         └──► roleplay ─────┘
```

| From → To | Why | Line |
|---|---|---|
| analytics → assessment | test results for reports | `analytics_service/sources.py:44`, `:49`, `:55` (`/export/assessments`, `/export/attempts`, `/export/scores`) |
| analytics → roleplay | call results | `analytics_service/sources.py:60`, `:66` |
| analytics → monolith | videos watched | `analytics_service/sources.py:89` (`/api/internal/users/{id}/learning`) |
| assessment → analytics | refresh skills after grading | `assessment_engine/main.py:337` → `common/skills.py:26` |
| assessment → roleplay | reassign leads after grading | `assessment_engine/main.py:338` → `common/lead_matching.py:24` |
| assessment → monolith | learners for an audience, remedial videos | `assessment_engine/main.py:73`, `:350` |
| assessment → core-auth | count a violation | `assessment_engine/main.py:493` → `common/auth_client.py:29-31` |
| roleplay → assessment | test results for lead matching | `roleplay_service/matching.py:36` (`/export/attempts`) |
| roleplay → monolith | product list, brochure files, past calls | `roleplay_service/policy_docs.py:60`, `:107`; `matching.py:47` |
| roleplay → core-auth | users, learners for an audience | `roleplay_service/main.py:124`, `:147`, `:473`; `matching.py:76` (via `common/auth_client.py:10-23`) |
| roleplay → pdf | brochure passages for the AI customer and the scorecard | `roleplay_service/policy_docs.py:98-193` |
| roleplay → analytics | refresh skills after a call | `roleplay_service/main.py:406` |
| mcq → pdf | passages for questions | `mcq_gen_service/retrieval.py:22` → `grounding/retrieval.py:45-80` |
| video → pdf | outline and chunks for scripts | `video_gen_service/main.py:51` → `grounding/retrieval.py` |
| monolith → roleplay | scenario notes and scoring | `backend/roleplay_routes.py:63`, `:70`, `:530` |
| monolith → core-auth | user lookups | `backend/auth_client.py:18` |

Shared helper files used by several services:
- `common/monolith.py:34`: `call()` to the monolith, with the service token added.
- `common/auth_client.py`: calls to core-auth.
- `common/service_auth.py`: the service token.
- `common/identity.py`: reads the `X-User-*` headers.

All the service addresses are set in each service's `config.py`. For example:
- `assessment_engine/config.py:23-28`
- `roleplay_service/config.py:25-40`
- `analytics_service/config.py:19-22`

---

## 9. Services → databases and AI

**Databases.** Each service opens only its own SQLite file through SQLAlchemy. The full list is in [db.md](db.md).

| Service | Where it connects |
|---|---|
| core-auth | `core_auth_service/config.py:21` (`auth.db`) → `models.py:84` |
| assessment | `assessment_engine/config.py:21` (`assessment.db`) → `models.py:88` |
| roleplay | `roleplay_service/config.py:21` (`roleplay.db`) → `models.py:127` |
| monolith | `backend/config.py:18` (`training.db`) → `backend/database.py:12`; each route gets a session from `get_db()` (`database.py:30`) |

**AI (Ollama on `localhost:11434`).**

| Who | Where |
|---|---|
| monolith | `backend/llm_provider.py:91-114` (address and model from `backend/config.py:24-27`) |
| mcq, roleplay, assessment | `grounding/llm.py:30-34` |
| video-gen (each agent role) | `video_gen_service/agent_llm.py:111` |

---

## 10. Quick lookup: "I clicked X; where is the code?"

1. **Find the page file.** Go to the `#/...` address in `app.js:5-29` and see which `mod:` file it uses.
2. **Find the API call.** In that file, search for `api(` to see the path it calls.
3. **Find the gateway route.** Search `microservices/gateway/*.py` for `"/api<that path>"`.
   - Found: the function shows which service it calls (`ctx.ups.<service>`).
   - Not found: the request goes to the monolith, so search `backend/*.py` for the path.
4. **Find the service route.** In that service's `main.py`, search for `@app.<method>("<path>")`.

Tip: while the servers are running, http://127.0.0.1:8000/docs lists every gateway route. Each service also has its own `/docs` page on its own port.
