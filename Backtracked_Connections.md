# Backtracked connections: video-gen-service

This file follows every call that reaches video-gen-service. Each one starts at a click in the UI and goes down to the last function it runs. Then the [backtrack index](#11-backtrack-index-from-every-sam-marker-back-to-the-ui) runs the other way: it starts at each `#SAM` marker in the code and climbs back up to the button that leads there.

## How to read it

| Sign | Meaning |
|---|---|
| `──►` | calls (the next step runs, and the caller waits for it) |
| `══►` | starts in the background (the caller does not wait) |
| `◄──` | is called by (used in the backtrack index) |
| `⟳ 5 s` | repeats on a timer |
| `★` | a `#SAM` marker is on this line, or on the line just above the function |
| `[Button]` | something you click in the UI |

| Short name | Folder |
|---|---|
| `FE` | `frontend-v2/js` (the v2 UI, port 8011) |
| `GW` | `microservices/gateway` (port 8000) |
| `VG` | `microservices/video_gen_service` (port 8004) |
| `BE` | `backend` (the monolith, port 8010) |

All line numbers were read from the code on 23 Dec 2026, including the `#SAM` lines added since. Adding or removing a line above a function moves every number below it.

---

## 0. The road every call takes

```
[any button in the v2 UI]
   │
   ──► api(path)                          FE/core.js:17
          adds "Authorization: Bearer"    FE/core.js:19
          fetch('/api' + path)            FE/core.js:23
             │
             ──► UI server :8011  _route()            frontend-v2/serve.py:89
                   path starts with /api/ or /generated/ ?   serve.py:91 (list at :22)
                   ──► _proxy()                       serve.py:41
                         conn.request(...)            serve.py:49
                            │
                            ──► Gateway :8000  (route function, see each branch)
                                  require_admin()     GW/identity.py:58
                                    ──► identify()    GW/identity.py:25
                                          ──► POST /auth/verify  (core-auth :8001)   GW/identity.py:37
                                  │
                                  ──► video-gen :8004 via the shared client   GW/upstreams.py:39
                                        address http://127.0.0.1:8004          GW/config.py:26
                                        adds X-Internal-Token                   GW/upstreams.py:22
                                           │
                                           ──► VG checks the token on every route except /health
                                                 require_service_token(app)   VG/main.py:81
                                                 ──► microservices/common/service_auth.py:49
```

The browser never calls video-gen. Only the gateway does.

---

## 1. Branch 1: "Generate content" (Create Content page)

### 1a. v2 UI

```
[Generate content]
   │  click wired                         FE/admin/content.js:133
   ──► generate()                         FE/admin/content.js:234   ★ :235
          checks the form                 content.js:236-252
          body = {modules: 6, channel, topic, instructions, voice, render_video}   content.js:256-259
          (channels changed?) ──► PUT /api/policies/{id}                           content.js:260
          ──► POST /api/admin/policies/{id}/regenerate-modules                     content.js:261
          ──► poll(policyId)  (see Branch 8)                                        content.js:262
             │
             ──► GW regenerate_modules()                  GW/uploads.py:91   ★ :92, ★ :99
                   ──► require_admin()                    uploads.py:100
                   ──► GET /api/internal/policies/{id}    uploads.py:103
                         ──► BE policy_info()             BE/internal_routes.py:49
                   cap = min(modules, 20)                 uploads.py:105
                   already queued or running? ──► 409     uploads.py:109-110
                   focus, voice, render read from body    uploads.py:111-113
                   ──► links.set_auto_run("queued")       uploads.py:114 ──► GW/links.py:85
                   ══► regenerate()                       uploads.py:115
                   ◄── answer {"status": "queued"} to the browser right away   uploads.py:118
                          │
                          regenerate()                    GW/uploads.py:73   ★ :72
                            ──► ensure_document()         uploads.py:79   (see 1b)
                            ──► run_course()              uploads.py:80   (see Branch 3)
                            ──► set_auto_run("done" or "failed")   uploads.py:83 / :87
```

### 1b. `ensure_document()`: make sure pdf-service has the brochure

```
ensure_document(policy_id)                GW/documents.py:20
   ──► policy_info()  (GET /api/internal/policies/{id})         documents.py:24
   linked and still in pdf-service?  ──► GET /documents/{id} (pdf :8002)   documents.py:26
        yes ──► return it                                       documents.py:27
   ──► GET /api/internal/policies/{id}/file   (monolith)        documents.py:30
         ──► BE policy_file()                                   BE/internal_routes.py:63
   ──► POST /documents/upload   (pdf-service)                   documents.py:37
   ──► links.link_document()                                    documents.py:41 ──► GW/links.py:63
```

---

## 2. Branch 2: "Upload document" with "generate now" ticked

```
[Upload document]
   │  form submit wired                   FE/admin/content.js:122
   ──► upload()                           FE/admin/content.js:209
          FormData: file, content_name, product_type, category, channel, auto_generate, additional_prompt
                                          content.js:215-224
          ──► POST /api/documents/upload  content.js:225
          ──► poll(policy_id)             content.js:231   ★ :231  (see Branch 8)
             │
             ──► GW upload()                              GW/uploads.py:123
                   ──► require_admin()                    uploads.py:129
                   auto_generate forced to "false" for the monolith   uploads.py:136
                   ──► POST /api/documents/upload (monolith saves the file, makes the product)
                                                          uploads.py:137   ★ :137
                         ──► BE upload route              BE/main.py:173
                   wants auto? ──► set_auto_run("queued") uploads.py:144
                   ══► auto_generate()                    uploads.py:146
                          │
                          auto_generate()                 GW/uploads.py:30   ★ :31
                            ──► ensure_document()         uploads.py:39   (see 1b)
                            ──► POST /questions/generate (mcq-gen :8003, not video)   uploads.py:41   ★ :41
                            ──► run_course()              uploads.py:50   (see Branch 3)
                            ──► set_auto_run("done" or "failed")   uploads.py:52 / :56
```

---

## 3. Branch 3: `run_course()`, where video-gen is first called

Branches 1 and 2 both end here.

```
run_course()                              GW/courses.py:82
 │
 ├─① ──► POST /courses                    courses.py:87
 │        └──► VG create_course()         VG/course_routes.py:46   ★ :45  (route :44)
 │               ──► CourseStore.create_course()   course_routes.py:49 ──► VG/course_store.py:110   ★ :109
 │               ══► CourseEngine.run()            course_routes.py:50  (spawn() VG/course_engine.py:45)
 │               ◄── answer {course_id} right away
 │                      └──► see 3a
 │
 ├─② ⟳ 5 s ──► GET /courses/{course_id}   courses.py:105  (loop from :101, sleep at :191)
 │        └──► VG get_course()            VG/course_routes.py:63  (route :62)
 │        cannot reach video-gen? keep retrying for about 90 s    courses.py:109-114
 │
 ├─③ for each finished script                         courses.py:129-132
 │     ──► _store_video()                             courses.py:68
 │           ──► GET /scripts/{video_id}              courses.py:71
 │                 └──► VG get_script()               VG/course_routes.py:101  (route :100)
 │           ──► _package()  render_status "Script Ready"   courses.py:23 (:51)
 │           ──► _trainer_script()                    courses.py:57
 │           ──► POST /api/internal/assets/modules (monolith saves the video row)   courses.py:75
 │                 └──► BE create_module_assets()     BE/internal_routes.py:80
 │
 ├─④ render on? (settings.render_scripts and render)  courses.py:140
 │     ──► GET /scripts/{video_id}                    courses.py:142
 │     ──► queue_script_render()                      courses.py:143 ──► GW/videos.py:42
 │           └──► see Branch 4, from "queue_script_render()"
 │
 ├─⑤ ⟳ for each render job ──► GET /jobs/{job_id}     courses.py:154
 │        └──► VG get_job()                           VG/main.py:200   ★ :200
 │
 ├─⑥ progress % and message for the UI                courses.py:164-181
 └─⑦ stop when the course is done, failed or planned, or after 1 hour   courses.py:185-190
```

### 3a. Inside video-gen: planning and writing the scripts

```
CourseEngine.run()                                    VG/course_engine.py:76   ★ :76
 ──► _document()                                      course_engine.py:81 ──► :65
       ──► fetch_document()  (pdf: GET /documents/{id}, /chunks)    :67
       ──► fetch_structure() (pdf: GET /documents/{id}/structure)   :69
 ──► store.update_course(status="planning")           course_engine.py:84 ──► VG/course_store.py:134
 ──► planner.plan_course()                            course_engine.py:85 ──► VG/planner.py:645   ★ :644
 │      ──► llm_plan()                                planner.py:492   ★ :491
 │      │     ──► llm_outline()                       planner.py:499 ──► :252
 │      │           ──► agent_llm.complete_json("planner")   planner.py:272   (AI, see 3b)
 │      │     ──► assign_chunks()                     planner.py:500 ──► :275
 │      │     ──► video_budget()                      planner.py:506 ──► :313
 │      │     ──► split_for_videos()                  planner.py:513 ──► :372
 │      │     ──► plan_video()                        planner.py:514 ──► :451
 │      │           ──► llm_video()                   planner.py:460 ──► :406
 │      │                 ──► agent_llm.complete_json("planner")   planner.py:433   (AI)
 │      │     remedial "Getting it right" videos      planner.py:522-531
 │      ──► validate_plan()                           planner.py:657 ──► :121
 │      ──► _cap()                                    planner.py:659 ──► :634
 │      ──► coverage_gaps()                           planner.py:660 ──► :220
 │      (AI down or plan unusable) ──► template_plan()   planner.py:666 ──► :579
 ──► store.update_course(plan) + replace_videos()     course_engine.py:88-89 ──► course_store.py:150
 ──► script_all()                                     course_engine.py:93 ──► :115   ★ :115
        ──► update_course(status="scripting")         course_engine.py:117
        ──► _script_videos()                          course_engine.py:118 ──► :147
        │     ──► _guarded()  (one video at a time)   course_engine.py:150 ──► :152
        │           ──► script_video()                course_engine.py:156 ──► :179
        │                 ──► load_catalogue()        course_engine.py:185
        │                 ──► update_video(status="running")   course_engine.py:194
        │                 ──► _passages()             course_engine.py:195 ──► :164
        │                 │     ──► pdf.search()  (pdf: GET /documents/{id}/search)   :169
        │                 ⟳ up to 3 rounds            course_engine.py:200
        │                 │  ──► scriptwriter.write_script()   course_engine.py:202 ──► VG/scriptwriter.py:652
        │                 │  │     ──► llm_scenes()            scriptwriter.py:661 ──► :361
        │                 │  │           ──► agent_llm.complete_json("script")   scriptwriter.py:455   (AI)
        │                 │  │     (no AI) ──► template_scenes()   scriptwriter.py:667 ──► :512
        │                 │  │     ──► build_outputs()          scriptwriter.py:668 ──► :111
        │                 │  │           ──► speak()  (numbers as words)   scriptwriter.py:121
        │                 │  ──► reviewer.review_script()       course_engine.py:215 ──► VG/reviewer.py:185
        │                 │  │     ──► auto_checks()            reviewer.py:189 ──► :75
        │                 │  │           ──► validator.validate()   reviewer.py:78 ──► VG/validator.py:40
        │                 │  │     ──► judge()                  reviewer.py:192 ──► :163
        │                 │  │           ──► agent_llm.complete_json("reviewer")   reviewer.py:169   (AI)
        │                 │  └─ not passed ──► reviewer.feedback_for()   course_engine.py:225 ──► reviewer.py:221   ★ :221
        │                 ──► update_video(final status, files)   course_engine.py:238 ──► course_store.py:190
        │                 ──► _write_files()  → OUTPUT/scripts/<policy>/<course>/   course_engine.py:240 ──► :243   ★ :243
        ──► update_course(status="reviewing")         course_engine.py:121
        ──► reviewer.review_course()                  course_engine.py:122 ──► reviewer.py:229
        │     ──► agent_llm.complete_json("reviewer") reviewer.py:250   (AI)
        weak module? ──► planner.replan_module()      course_engine.py:129 ──► planner.py:672
                      ──► _script_videos() again      course_engine.py:138
        ──► update_course(status="done" or "failed")  course_engine.py:144
```

### 3b. Every AI call goes through one function

```
agent_llm.complete_json(role)                         VG/agent_llm.py:94   ★ :93
 ──► complete()                                       agent_llm.py:68
       ──► _cfg(role)  each role can have its own provider   agent_llm.py:34
       provider = anthropic ──► _anthropic()          agent_llm.py:80 ──► :124
       provider = openai    ──► _openai()             agent_llm.py:82 ──► :105
       provider = ollama (default) ──► grounding.llm.complete()   agent_llm.py:90 ──► microservices/grounding/llm.py:17
             cloud  ──► client.post(ollama_endpoint)               grounding/llm.py:33
             local  ──► client.post(local_ollama_endpoint)         grounding/llm.py:44   ★ :44
```

---

## 4. Branch 4: "Render video" / "Re-render" (Training Videos page)

```
[Render video]  (shown for "unrendered" or "missing")   FE/admin/videos.js:135
   │  handlers wired with actions()       FE/admin/videos.js:157 ──► FE/core.js:307
   ──► render action                      FE/admin/videos.js:160
          ──► POST /api/assets/{id}/render-video
             │
             ──► GW render_video()                        GW/videos.py:87   ★ :87  (route :86)
                   ──► require_admin()                    videos.py:89
                   ──► GET /api/internal/assets/{id}      videos.py:90
                         ──► BE asset_info()              BE/internal_routes.py:70
                   old slide video? ──► 400               videos.py:96-100
                   ──► queue_script_render()              videos.py:95
                          │
                          queue_script_render()           GW/videos.py:42   (Branch 3 ④ also lands here)
                            ──► POST /videos/render-script                   videos.py:44
                            │     └──► VG render_script_video()              VG/main.py:131   ★ :131
                            │            ──► validate()  bad file? ──► 422   main.py:133-137
                            │            ──► _enqueue()                      main.py:142 ──► :92
                            │                  same file already rendering? ──► reuse it   main.py:96-98
                            │                  ──► JobStore.create()  status "queued"   main.py:99 ──► VG/jobs.py:80   (class ★ jobs.py:21)
                            │                  ──► RenderWorker.wake()       main.py:100 ──► VG/worker.py:46
                            │            ◄── 202 {job_id, output_name}       main.py:85
                            ──► links.track_render(job_id)                   videos.py:46 ──► GW/links.py:69
                            ──► PATCH /api/internal/assets/{id}/package  "Processing"   videos.py:47
                                  └──► BE update_package()                   BE/internal_routes.py:99
```

### 4a. The worker picks the job up

```
VG startup: lifespan()                                VG/main.py:57
 ──► RenderWorker(store).start()                      main.py:61-62 ──► VG/worker.py:38   (class ★ worker.py:17)
       ──► store.requeue_interrupted()                worker.py:40 ──► VG/jobs.py:154
       ──► ProcessPoolExecutor(workers)               worker.py:43
       ══► _loop()                                    worker.py:62
             ⟳ ──► store.claim_next()  status "running"   worker.py:72 ──► jobs.py:117   ★ :117
             nothing queued? wait for wake() or 2 s   worker.py:73-79
             ══► run_render_job()  in a separate process   worker.py:80 ──► VG/renderer.py:246
             ──► _done()  (the process crashed? mark the job failed)   worker.py:85
```

### 4b. Inside the render process

```
run_render_job()                                      VG/renderer.py:246   ★ :247
 ──► stopping.install(throttled(status == "cancelled"))   renderer.py:255 ──► VG/stopping.py:23 / :40
 ──► stopping.checkpoint()  (stopped while queued?)       renderer.py:263 ──► stopping.py:34
 ──► render_script()                                      renderer.py:264 ──► :143
 │     ──► find_rhubarb()  (checked before the slow parts)   renderer.py:167 ──► presenter/lipsync.py:29
 │     ① ──► narration.narrate()                           renderer.py:175 ──► VG/narration.py:140   ★ :140
 │     │      ──► elevenlabs.current_key()                 narration.py:152 ──► VG/elevenlabs.py:24   (API ★ :14)
 │     │      key ──► elevenlabs.pick_voice()              narration.py:157 ──► elevenlabs.py:78
 │     │          ──► _eleven_clip()                       narration.py:159 ──► :61
 │     │                ──► elevenlabs.synthesize()        narration.py:72 ──► elevenlabs.py:93
 │     │      no key ──► _free_clip()                      narration.py:163 ──► :80
 │     │                ──► tts.synthesize()               narration.py:93 ──► VG/tts.py:86
 │     │                      ──► _edge() ──► _sapi() ──► silent_audio()   tts.py:93 / :95 / :97
 │     │      ──► speak_all()                              narration.py:181 ──► :168
 │     │      ElevenLabs failed partway? redo all with the free voice   narration.py:182-188
 │     │      ──► to_wav()                                 narration.py:196 ──► VG/media.py:62
 │     │      ──► fit_timeline()                           narration.py:200 ──► :102
 │     │      ──► build_track() → narration.wav            narration.py:203 ──► :121
 │     ② ──► anim_adapter.render()                         renderer.py:183 ──► VG/anim_adapter.py:249   ★ :249
 │     │      ──► to_engine_project()                      anim_adapter.py:256 ──► :156
 │     │      ──► stopping.run(npx ts-node scripts/render.ts) → render.mp4   anim_adapter.py:272 ──► stopping.py:82
 │     ③ ──► _write_captions()                             renderer.py:189 ──► :115
 │     │      ──► captions.line_chars_for()                renderer.py:136 ──► VG/captions.py:114
 │     │      ──► captions.cues()                          renderer.py:136 ──► captions.py:60   ★ :60
 │     │             ──► chunks() ──► _lines() / _balanced()   captions.py:43 ──► :19 / :30
 │     │      ──► captions.write_ass() → captions.ass      renderer.py:139 ──► captions.py:90
 │     ④ ──► _lip_sync()                                   renderer.py:201 ──► :103
 │     │      ──► mouth_cues()  (runs Rhubarb)             renderer.py:110 ──► presenter/lipsync.py:112
 │     │            ──► stopping.run(rhubarb)              lipsync.py:125
 │     │      ──► rig.Presenter()                          renderer.py:203 ──► presenter/rig.py:83
 │     │      ──► rig.plan_gestures()                      renderer.py:209 ──► rig.py:49
 │     │      ──► rig.frames()                             renderer.py:210 ──► rig.py:168
 │     ⑤ ──► media.compose()  (one ffmpeg pass) → final.mp4   renderer.py:215 ──► VG/media.py:68   ★ :68
 │     │      ──► subprocess.Popen(ffmpeg)                 media.py:93
 │     │      ⟳ feed presenter frames ──► stopping.checkpoint()   media.py:101
 │     │      ──► stopping.wait(ffmpeg)                    media.py:107 ──► stopping.py:67
 │     │   (no narration) ──► media.burn_captions()        renderer.py:225 ──► media.py:118
 │     ⑥ ──► os.replace → OUTPUT/<name>.mp4                renderer.py:228
 │     ◄── result {preview_video_url: /generated/<name>.mp4, ...}   renderer.py:229-243
 │   (old slide package) ──► render_package()             renderer.py:265 ──► :28
 │                            ──► draw_frame()             renderer.py:54 ──► VG/frames.py:40   ★ :41
 ──► store.finish("succeeded")                            renderer.py:267 ──► VG/jobs.py:133
 RenderStopped ──► return "cancelled"                     renderer.py:269
 error ──► store.finish("failed")                         renderer.py:275
 always ──► stopping.install(None), delete OUTPUT/.work/<job_id>   renderer.py:278-279
```

---

## 5. Branch 5: "Stop render" / "Stop all N renders"

```
[Stop render]  (shown while "rendering")  FE/admin/videos.js:134
[Stop all N renders]                      FE/admin/videos.js:118
   ──► stop action      ──► confirmBox    FE/admin/videos.js:161-163
   ──► stop-all action  ──► confirmBox    FE/admin/videos.js:165-170  (one call per video)
          ──► POST /api/assets/{id}/stop-render
             │
             ──► GW stop_render()                         GW/videos.py:106   ★ :106  (route :105)
                   ──► require_admin()                    videos.py:109
                   ──► GET /api/internal/assets/{id}      videos.py:110
                   ⟳ running, queued ──► GET /jobs?asset_id=..&status=..   videos.py:113-114
                   │     └──► VG list_jobs()              VG/main.py:193
                   ⟳ each job ──► POST /jobs/{job_id}/cancel               videos.py:118
                   │     └──► VG cancel_job()             VG/main.py:209
                   │            ──► JobStore.cancel()  status "cancelled"   main.py:215 ──► VG/jobs.py:139
                   │            already finished? ──► 409                   main.py:216
                   │                 ┊
                   │                 ┊  inside the running render process (4b):
                   │                 ┊  next checkpoint() sees "cancelled" ──► raises RenderStopped   VG/stopping.py:34 / :16
                   │                 ┊  stopping.run() / wait() ──► kill_tree()  kills ffmpeg, Remotion, Rhubarb
                   │                 ┊                                          VG/stopping.py:53   ★ :53
                   │                 ┊  run_render_job() returns "cancelled", deletes its folder   renderer.py:269, :279
                   ──► links.mark_synced(job_id)          videos.py:121
                   nothing stopped? ──► 409               videos.py:122-123
                   ──► PATCH /api/internal/assets/{id}/package  "Not Rendered"   videos.py:125
```

---

## 6. Branch 6: the background sync (no button)

```
gateway startup: lifespan()               GW/main.py:50
 ══► render_sync_loop()                   GW/videos.py:180   ★ :180
       ⟳ 5 s ──► sync_renders()           videos.py:184 ──► :154
             ⟳ each tracked job ──► links.pending_renders()   videos.py:162 ──► GW/links.py:74
                ──► GET /jobs/{job_id}                         videos.py:163
                │     └──► VG get_job()                        VG/main.py:200   ★ :200
                404 (job lost) ──► PATCH .../package "Preview Failed"   videos.py:164-169
                queued or running ──► skip                     videos.py:171-172
                finished ──► _result_fields()                  videos.py:174 ──► :142
                      ──► PATCH /api/internal/assets/{id}/package   videos.py:173
                            └──► BE update_package()           BE/internal_routes.py:99
                               succeeded → preview_video_url, length, "Preview Ready"
                               failed    → "Preview Failed" + error
                               cancelled → "Not Rendered" + stop note
                ──► links.mark_synced(job_id)                  videos.py:175
```

---

## 7. Branch 7: playing a video

```
[Preview video] admin                     FE/admin/videos.js:124
<video> learner                           FE/learner/videos.js:102
<video> learner remedial                  FE/learner/assessments.js:53
   ──► GET /generated/<name>.mp4  (the browser, not api())
          ──► serve.py _route() ──► _proxy()          frontend-v2/serve.py:91 ──► :41
                ──► GW generated_media()              GW/videos.py:134   ★ :134  (route :133)
                      .mp4 ──► forward(GET /videos/<name>)   videos.py:137 ──► GW/proxy.py:13
                      │       └──► VG get_video()      VG/main.py:221   ★ :221
                      │              name check, finds it in OUTPUT/ ──► FileResponse   main.py:223-226
                      other files ──► forward to the monolith   videos.py:138
```

---

## 8. Branch 8: how the UI notices progress (these calls stop at the gateway)

```
Create Content page
   upload() :231 / generate() :262  ──► poll(policyId)        FE/admin/content.js:190
        ⟳ 2.5 s ──► GET /api/admin/auto-generation/{id}        content.js:195   ★ :195
                      └──► GW auto_generation_status()         GW/uploads.py:165
                             ──► links.auto_run()              (written by run_course via set_auto_run)
        done ──► loadData() ──► GET /api/bootstrap             FE/core.js:38

Training Videos page
   render()                                                    FE/admin/videos.js:15
        ──► GET /api/admin/auto-generation                     videos.js:19
              └──► GW auto_generation_all()                    GW/uploads.py:155
        anything generating or rendering? ⟳ 6 s ──► loadData() ──► GET /api/bootstrap   videos.js:69-70
              └──► GW bootstrap()                              GW/bootstrap.py:43
   open product drawer
        ⟳ 6 s watch() ──► redraw() ──► loadData()              videos.js:151-156
        videoState() picks the button                          FE/core.js:326
              URL present        → ready       → [Preview video]
              "Processing"       → rendering   → [Stop render]
              "Script Ready", "Not Rendered", "Queued" → unrendered → [Render video]
              anything else      → missing     → [Re-render]
```

---

## 9. Branch 9: "My Remedial Lesson" (learner, after a test)

```
[Get My Remedial Lesson]  (result page, shown when an answer was wrong)   FE/learner/assessments.js:247
[My Remedial Lesson]      (test card)                                     FE/learner/assessments.js:27
   │  wired with actions()                FE/learner/assessments.js:275 / :37
   ──► openLesson(attemptId)              FE/learner/assessments.js:65
          ──► POST /api/assessments/attempts/{id}/remedial                assessments.js:70
             │
             ──► GW remedial_create()                     GW/assessments.py:171  (route :170)
                   ──► identify()                         assessments.py:174
                   already made? ──► _remedial_view()     assessments.py:177 ──► :140
                   ──► GET /attempts/{id}/mistakes  (assessment-engine :8005)   assessments.py:180
                   nothing wrong? ──► 422                 assessments.py:184-185
                   ──► POST /remedial/lessons             assessments.py:187
                   │     └──► VG remedial_lesson()        VG/main.py:154  (route :153)
                   │            ──► write_lesson()        main.py:158 ──► VG/remedial.py:170
                   │                  ──► agent_llm.complete_json("script")   remedial.py:126   (AI, see 3b)
                   │            ──► video_spec_for()      main.py:163 ──► remedial.py:282
                   │            ──► validate()  bad file? ──► 500   main.py:164-168
                   │            ──► _enqueue()  → remedial-attempt-<id>.mp4   main.py:176 ──► :92
                   │                  └──► same queue and worker as Branch 4 (4a, 4b)
                   │            ◄── {lesson, render: {job_id, output_name}}   main.py:177
                   ──► links.save_remedial()              assessments.py:190 ──► GW/links.py:130
                   ──► _remedial_view()                   assessments.py:191 ──► :140
                         ──► GET /jobs/{job_id}           assessments.py:145
                         │     └──► VG get_job()          VG/main.py:200   ★ :200
                         succeeded ──► video_url = /generated/<output_name>   assessments.py:151
          ⟳ 8 s until the video is ready ──► GET /api/assessments/attempts/{id}/remedial   assessments.js:76
                └──► GW remedial_status()                 GW/assessments.py:162 ──► _remedial_view() :140
          ready ──► <video src="/generated/remedial-attempt-<id>.mp4">   FE/learner/assessments.js:45-53
                └──► Branch 7 (generated_media → get_video)
```

---

## 10. Video-gen endpoints and who calls them

| video-gen endpoint | Handler | Called from (gateway) | Started by (UI) |
|---|---|---|---|
| `POST /courses` | `create_course()` `VG/course_routes.py:46` ★ | `GW/courses.py:87` | Generate content, Upload |
| `GET /courses/{id}` | `get_course()` `VG/course_routes.py:63` | `GW/courses.py:105` | Generate content, Upload |
| `GET /scripts/{video_id}` | `get_script()` `VG/course_routes.py:101` | `GW/courses.py:71`, `:142` | Generate content, Upload |
| `POST /videos/render-script` | `render_script_video()` `VG/main.py:131` ★ | `GW/videos.py:44` | Render video, Generate content, Upload |
| `POST /videos/render` | `render_video()` `VG/main.py:125` | `GW/videos.py:35` | (old slide packages only) |
| `GET /jobs/{id}` | `get_job()` `VG/main.py:200` ★ | `GW/videos.py:163`, `GW/courses.py:154`, `GW/assessments.py:145` | the sync loop; Generate content; My Remedial Lesson |
| `GET /jobs` | `list_jobs()` `VG/main.py:193` | `GW/videos.py:114` | Stop render |
| `POST /jobs/{id}/cancel` | `cancel_job()` `VG/main.py:209` | `GW/videos.py:118` | Stop render, Stop all |
| `GET /videos/{name}` | `get_video()` `VG/main.py:221` ★ | `GW/videos.py:137` | the `<video>` player |
| `POST /remedial/lessons` | `remedial_lesson()` `VG/main.py:154` | `GW/assessments.py:187` | My Remedial Lesson (learner) |
| `POST /scripts/generate` | `generate_script()` `VG/main.py:230` | none | none |
| `GET /health` | `health_check()` `VG/main.py:105` | gateway health check | none |

---

## 11. Backtrack index: from every `#SAM` marker back to the UI

Each row starts at a marker and climbs back to the button that leads there.

### Frontend

| ★ Marker | What it marks | Backtrack |
|---|---|---|
| `FE/admin/content.js:195` | `poll()` asks for progress | `content.js:195` ◄── `poll()` :190 ◄── `generate()` :262 or `upload()` :231 ◄── [Generate content] / [Upload document] |
| `FE/admin/content.js:231` | after upload, start polling | `upload()` :209 ◄── submit :122 ◄── [Upload document] |
| `FE/admin/content.js:235` | top of `generate()` | `generate()` :234 ◄── click :133 ◄── [Generate content] |

### Gateway

| ★ Marker | What it marks | Backtrack |
|---|---|---|
| `GW/uploads.py:31` | top of `auto_generate()` | `auto_generate()` :30 ◄── `upload()` :146 ◄── POST /api/documents/upload ◄── `FE upload()` :225 ◄── [Upload document] |
| `GW/uploads.py:41` | asks mcq-gen for questions | `auto_generate()` :30 ◄── same as above |
| `GW/uploads.py:72` | above `regenerate()` | `regenerate()` :73 ◄── `regenerate_modules()` :115 ◄── POST …/regenerate-modules ◄── `FE generate()` :261 ◄── [Generate content] |
| `GW/uploads.py:92`, `:99` | inside `regenerate_modules()` | `regenerate_modules()` :91 ◄── POST …/regenerate-modules ◄── `FE generate()` :261 ◄── [Generate content] |
| `GW/uploads.py:137` | monolith saves the upload | `upload()` :123 ◄── POST /api/documents/upload ◄── `FE upload()` :225 ◄── [Upload document] |
| `GW/videos.py:87` | `render_video()` | ◄── POST /api/assets/{id}/render-video ◄── render action `FE/admin/videos.js:160` ◄── [Render video] |
| `GW/videos.py:106` | `stop_render()` | ◄── POST /api/assets/{id}/stop-render ◄── stop action `FE/admin/videos.js:161-170` ◄── [Stop render] / [Stop all] |
| `GW/videos.py:134` | `generated_media()` | ◄── GET /generated/<name>.mp4 ◄── `<video>` `FE/admin/videos.js:124` ◄── [Preview video] |
| `GW/videos.py:180` | `render_sync_loop()` | ◄── `lifespan()` `GW/main.py:50` ◄── gateway startup (`start.py`), no button |

### Video-gen: writing the scripts

| ★ Marker | What it marks | Backtrack |
|---|---|---|
| `VG/course_routes.py:45` | above `create_course()` | `create_course()` :46 ◄── POST /courses ◄── `run_course()` `GW/courses.py:87` ◄── `regenerate()` / `auto_generate()` ◄── [Generate content] / [Upload document] |
| `VG/course_store.py:109` | above `CourseStore.create_course()` | :110 ◄── `create_course()` `course_routes.py:49` ◄── POST /courses ◄── … ◄── [Generate content] / [Upload] |
| `VG/course_engine.py:76` | `CourseEngine.run()` | ◄── `spawn()` `course_routes.py:50` ◄── POST /courses ◄── … ◄── [Generate content] / [Upload] |
| `VG/planner.py:644` | above `plan_course()` | `plan_course()` :645 ◄── `run()` `course_engine.py:85` ◄── POST /courses ◄── … |
| `VG/planner.py:491` | above `llm_plan()` | `llm_plan()` :492 ◄── `plan_course()` :651-653 ◄── `run()` :85 ◄── … |
| `VG/course_engine.py:115` | `script_all()` | ◄── `run()` :93 ◄── POST /courses ◄── … |
| `VG/reviewer.py:221` | `feedback_for()` | ◄── `script_video()` `course_engine.py:225` ◄── `_guarded()` :156 ◄── `_script_videos()` :150 ◄── `script_all()` :118 ◄── `run()` :93 ◄── … |
| `VG/course_engine.py:243` | `_write_files()` | ◄── `script_video()` :240 ◄── … ◄── `run()` ◄── POST /courses ◄── … |
| `VG/agent_llm.py:93` | above `complete_json()` | `complete_json()` :94 ◄── `planner.py:272`, `:433` / `scriptwriter.py:455` / `reviewer.py:169`, `:250` ◄── `run()` ◄── POST /courses ◄── … |
| `microservices/grounding/llm.py:44` | local Ollama request | `grounding.llm.complete()` :17 ◄── `agent_llm.complete()` :90 ◄── `complete_json()` :94 ◄── (every AI call above) |

### Video-gen: rendering

| ★ Marker | What it marks | Backtrack |
|---|---|---|
| `VG/main.py:131` | `render_script_video()` | ◄── POST /videos/render-script ◄── `queue_script_render()` `GW/videos.py:44` ◄── `render_video()` `GW/videos.py:95` [Render video], or `run_course()` `GW/courses.py:143` [Generate content] / [Upload] |
| `VG/jobs.py:21` | `class JobStore` | used by `_enqueue()` `main.py:99`, `RenderWorker` `worker.py:72`, `run_render_job()` `renderer.py:249`, `cancel_job()` `main.py:215` |
| `VG/jobs.py:117` | `claim_next()` | ◄── `_loop()` `worker.py:72` ◄── `RenderWorker.start()` `worker.py:44` ◄── `lifespan()` `VG/main.py:62`; woken by `wake()` `main.py:100` ◄── POST /videos/render-script ◄── … |
| `VG/worker.py:17` | `class RenderWorker` | ◄── `lifespan()` `VG/main.py:61` ◄── video-gen startup |
| `VG/renderer.py:247` | inside `run_render_job()` | `run_render_job()` :246 ◄── `_loop()` `worker.py:80` ◄── `claim_next()` ◄── a job queued by POST /videos/render-script ◄── [Render video] / [Generate content] / [Upload] |
| `VG/narration.py:140` | `narrate()` | ◄── `render_script()` `renderer.py:175` ◄── `run_render_job()` :264 ◄── … |
| `VG/elevenlabs.py:14` | the ElevenLabs API address | ◄── `synthesize()` :93 / `pick_voice()` :78 ◄── `narrate()` `narration.py:72`, `:157` ◄── `render_script()` :175 ◄── … |
| `VG/anim_adapter.py:249` | `render()` | ◄── `render_script()` `renderer.py:183` ◄── `run_render_job()` :264 ◄── … |
| `VG/captions.py:60` | `cues()` | ◄── `_write_captions()` `renderer.py:136` ◄── `render_script()` :189 ◄── … |
| `VG/media.py:68` | `compose()` | ◄── `render_script()` `renderer.py:215` ◄── `run_render_job()` :264 ◄── … |
| `VG/frames.py:41` | inside `draw_frame()` (old slide videos) | `draw_frame()` :40 ◄── `render_package()` `renderer.py:54` ◄── `run_render_job()` :265 ◄── POST /videos/render ◄── `_queue_render()` `GW/videos.py:35` (no v2 button) |

### Video-gen: Stop, status and playing

| ★ Marker | What it marks | Backtrack |
|---|---|---|
| `VG/stopping.py:53` | `kill_tree()` | ◄── `stopping.run()` :82 / `wait()` :67 ◄── a `checkpoint()` that sees "cancelled" ◄── `JobStore.cancel()` ◄── `cancel_job()` `VG/main.py:209` ◄── `stop_render()` `GW/videos.py:118` ◄── [Stop render] |
| `VG/main.py:200` | `get_job()` | ◄── `sync_renders()` `GW/videos.py:163` (every 5 s), `run_course()` `GW/courses.py:154` and `_remedial_view()` `GW/assessments.py:145` ◄── [My Remedial Lesson] |
| `VG/main.py:221` | `get_video()` | ◄── `generated_media()` `GW/videos.py:137` ◄── GET /generated/<name>.mp4 ◄── `<video>` ◄── [Preview video] |

### `#SAM` markers outside video-gen

These are on other features, so this file doesn't trace them:

| ★ Marker | What it marks |
|---|---|
| `backend/main.py:401` | `POST /api/ai/chat` |
| `backend/main.py:459` | `POST /api/learning/study-notes` |
| `backend/main.py:615` | `POST /api/questions/generate` |
| `backend/ai.py:10`, `:85` | `AIService`, `_local_chat()` |
| `backend/llm_provider.py:108`, `:111`, `:154`, `:206` | the monolith's Ollama calls |
| `backend/roleplay_engine.py:312` | `get_customer_response()` |
| `backend/roleplay_routes.py:445` | `send_message()` (roleplay) |
