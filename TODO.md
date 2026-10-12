I need you to refactor the Create Content flow in the Sales Training Platform.

Use the attached screenshots as the visual reference for the current UI. Do not redesign the entire application. Keep the existing overall visual language, sidebar, navigation, typography, spacing, colors, buttons, and component style unless specifically changed below.

IMPORTANT:
This is both a UX restructuring AND a functional fix. Do not merely move UI elements around. Trace the existing document upload state/data flow and make sure the uploaded document can actually be used as the source for subsequent AI generation.

==================================================
1. CORE FUNCTIONAL BUG TO FIX
==================================================

Currently, after uploading a document, there is no clear/useable way to select that uploaded document as the source when generating:

- Training Video / Script content
- Questions

Fix this properly.

After a document is successfully uploaded and processed, it must become available as a selectable source document in the generation flow.

The uploaded document should retain its:
- document ID / database ID
- filename
- processing status
- extracted text/content
- associated product/policy
- channel(s)
- any other metadata currently stored

The Video/Script generator and Question generator must receive the selected uploaded document as their source.

Do NOT create a second independent upload flow for video/questions.

The flow should be:

Upload document
→ document is processed
→ document appears as an available source
→ user selects what they want AI to generate
→ generation uses THAT document
→ generated content is saved into the existing Training Videos / Question Bank sections.

Make sure this works across page refreshes as well, meaning the uploaded document should come from persisted backend/database state rather than only React/frontend state.

==================================================
2. REDESIGN THE "CREATE CONTENT" PAGE
==================================================

The current Create Content page has four large tabs/cards:

- Upload Document
- Video / Script Module
- Create Questions
- Create Assessment

This makes the workflow feel fragmented and confusing.

Change Create Content into a SINGLE SCROLLABLE WORKFLOW.

Do NOT make the user jump between separate tabs/cards to complete one workflow.

The page should conceptually be:

CREATE CONTENT

1. Upload Document
↓
2. Select What to Generate
↓
3. Configure Generation
↓
4. Generate
↓
Generated content is available in:
- Training Videos
- Question Bank

The Assessment/Test workflow can remain separate and should NOT be unnecessarily redesigned.

==================================================
3. SECTION 1: UPLOAD DOCUMENT
==================================================

At the top of Create Content, show:

UPLOAD DOCUMENT

Fields should include the existing document metadata fields, such as:

- Training Name
- Product Type
- Category
- Channel(s)
- Additional Instructions for AI
- PDF / DOCX / TXT upload

Keep the existing functionality.

After upload:

Show a clear uploaded-document state.

For example:

Uploaded Document
SUN_7_JUNE.pdf
Status: Processed

Then show something like:

"Document ready for AI generation"

The user should immediately understand that this document is now the source for the next step.

If processing is still happening, show:

Processing document...

and disable generation until processing is complete.

If processing fails, show a clear error and allow retry.

==================================================
4. REMOVE THE CONFUSING UPLOAD ACTIONS
==================================================

The current:

"Upload (Defer AI Generation)"

and

"Upload & Generate Now"

buttons are confusing because the user has not yet clearly selected WHAT should be generated.

Remove this two-button concept.

Replace it with a simple:

"Upload Document"

button.

Uploading should ONLY upload/process/store the document.

Do not automatically start video/question generation immediately after upload.

Generation happens in the next step after the user explicitly chooses what they want.

==================================================
5. SECTION 2: SELECT WHAT TO GENERATE
==================================================

Immediately below the uploaded-document section, add:

GENERATE CONTENT

Add a dropdown / multi-select control:

"What would you like to generate?"

Options:

☐ Training Video / Script
☐ Questions

The user should be able to select either one or BOTH.

Do NOT use emojis for these options.

Use normal icons only if the application already has an icon system.

Example:

Generate:
[ Select content type ▼ ]

or a clean checkbox/multi-select:

[ ] Training Video / Script
[ ] Questions

==================================================
6. CONDITIONAL VIDEO CONFIGURATION
==================================================

If the user selects:

Training Video / Script

then dynamically reveal a Video Generation configuration block below the selector.

The block should contain the existing relevant fields:

- Source Document (preselected to the uploaded document)
- Product / Policy
- Channel
- Module Topic
- Instructions for AI
- Narration Voice
- Render narrated preview video (if this functionality already exists)

The uploaded document should be automatically selected as the source.

The user should NOT have to upload the document again.

Example:

VIDEO / SCRIPT GENERATION

Source Document
[ SUN_7_JUNE.pdf ▼ ]

Product / Policy
[ test 1 ▼ ]

Channel
[ HSBC ▼ ]

Module Topic
[ ... ]

Instructions for AI
[ ... ]

Narration Voice
[ Natural Indian Voice ▼ ]

[ Generate Video / Script ]

==================================================
7. CONDITIONAL QUESTION CONFIGURATION
==================================================

If the user selects:

Questions

then dynamically reveal a Question Generation configuration block.

Use the existing functionality currently present in Create Questions.

Fields should include:

- Source Document
- Product / Policy
- Channel
- Number of questions
- Difficulty
- Question types
- Focus / additional instructions

Example:

QUESTION GENERATION

Source Document
[ SUN_7_JUNE.pdf ▼ ]

Product / Policy
[ test 1 ▼ ]

Channel
[ HSBC ▼ ]

How many
[ 10 ]

Difficulty
[ Medium ▼ ]

Question Types
[✓] Multiple Choice
[ ] True / False
[ ] Scenario-based

Focus
[ ... ]

[ Generate Questions ]

The source document should automatically be the uploaded document.

==================================================
8. IF BOTH ARE SELECTED
==================================================

If the user selects both:

☑ Training Video / Script
☑ Questions

show BOTH configuration blocks.

The user should be able to configure them independently.

Then provide one clear primary action at the bottom:

"Generate Selected Content"

This should generate both using the SAME uploaded source document.

If only Video is selected:

"Generate Video / Script"

If only Questions is selected:

"Generate Questions"

Avoid having multiple competing primary buttons.

==================================================
9. GENERATION STATE
==================================================

When generation begins:

Clearly show progress.

For example:

Generating content...

Training Video
Processing...

Questions
Processing...

Do not freeze the page.

Do not allow duplicate generation requests from repeated button clicks.

Handle success/failure independently.

For example, if video succeeds but questions fail:

Video
✓ Generated successfully

Questions
✕ Generation failed
[Retry Questions]

Do not force the user to regenerate successful content.

==================================================
10. WHERE GENERATED CONTENT GOES
==================================================

The left navigation is fine and should remain:

- Create Content
- Training Videos
- Question Bank
- Test Management
- Leads
etc.

Create Content is the creation workflow.

Training Videos is where users VIEW / REVIEW / MANAGE generated videos.

Question Bank is where users VIEW / REVIEW / APPROVE / REJECT generated questions.

Do not duplicate the generation workflow unnecessarily inside Training Videos or Question Bank.

After successful generation, provide useful confirmation such as:

"2 videos generated successfully. View in Training Videos."

"10 questions generated successfully. Review them in Question Bank."

The generated records must actually be persisted and appear in those existing sections.

==================================================
11. QUESTION BANK UX
==================================================

The Question Bank currently feels inconvenient and overly dense.

Keep the existing Question Bank functionality, including:

- Pending Review
- Approved
- Rejected
- All
- Search
- Channel filter
- Product filter
- Type filter
- Approve
- Reject
- Edit
- Delete
- Bulk actions

But improve the layout so it feels like a proper review/manage page rather than a generation page.

The important architectural distinction should be:

CREATE CONTENT
= generate content

QUESTION BANK
= review/manage generated questions

TRAINING VIDEOS
= review/manage generated training videos

TEST MANAGEMENT
= compose/manage assessments

Do not mix these responsibilities.

==================================================
12. TRAINING VIDEOS
==================================================

The current Training Videos section is conceptually fine.

Keep it as the place where generated video/script modules are reviewed and managed.

The cards can retain:

- Product Training label
- Product/policy name
- Description
- Channel
- Number of videos
- Pending status
- Edit
- Archive
- Delete

But make sure newly generated videos from Create Content actually appear here.

==================================================
13. REMOVE ALL EMOJIS FROM THE UI
==================================================

Remove ALL decorative emojis from the UI.

The current interface uses things like:

🧩
✨
❓
📝
🎥
etc.

Remove them.

They make the product look AI-generated/demo-like rather than like a professional enterprise application.

Use the existing icon library or clean line icons instead.

Do NOT replace emojis with more emojis.

Use proper UI icons where appropriate.

Examples:

Question icon → proper SVG/icon component
Video icon → proper video icon
Document → proper document icon
Assessment → proper clipboard/document icon

Keep the UI professional and enterprise-oriented.

==================================================
14. VISUAL / UX REQUIREMENTS
==================================================

The Create Content page should be vertically scrollable.

Do NOT try to fit the entire workflow into one viewport.

Use clear section hierarchy:

Create Content

[Upload Document section]

↓

[Generate Content section]

↓

[Conditional Video Configuration]

↓

[Conditional Question Configuration]

↓

[Generate button]

↓

[Generation status/result]

The sections should feel like one coherent workflow.

Use consistent card/container styling.

Avoid excessive giant cards and excessive whitespace.

Keep the existing blue/white Canara HSBC visual identity.

Do not introduce a completely new design system.

==================================================
15. DOCUMENT SELECTION / BACKEND REQUIREMENT
==================================================

This is critical.

Inspect the existing backend/database implementation before changing the frontend.

Determine:

1. How uploaded documents are stored.
2. How extracted text is stored.
3. What ID identifies a document.
4. How products/policies are associated with documents.
5. How generated videos currently receive their source data.
6. How generated questions currently receive their source data.
7. How generated content is persisted.

Then connect these properly.

The selected source document should be passed to the generation API by ID rather than relying only on filename.

Example conceptual payload:

{
  "source_document_id": "...",
  "product_id": "...",
  "channel": "...",
  ...
}

The backend should retrieve the stored extracted text/content associated with that document.

Do NOT send huge extracted document text from the frontend unnecessarily if the backend already stores it.

Prevent generation from happening without a valid source document.

==================================================
16. PERSISTENCE
==================================================

After refreshing the browser:

- uploaded documents must still exist
- processed documents must still be selectable
- generated videos must still exist
- generated questions must still exist

Do not implement this as frontend-only state.

Use the existing persistence layer/database.

If there is already an API for listing uploaded documents, use it.

If there is not, implement the smallest clean API needed.

==================================================
17. IMPORTANT UX EDGE CASES
==================================================

Handle these cases:

A. User opens Create Content without uploading anything.

They should see:

"No document uploaded yet"

and generation should be disabled.

B. User uploads a document but processing is incomplete.

Show processing status and disable generation.

C. User uploads a document successfully.

Automatically make it available as the selected source.

D. User has multiple uploaded documents.

Allow selecting the relevant document from a dropdown.

E. User selects Video only.

Only show Video configuration.

F. User selects Questions only.

Only show Question configuration.

G. User selects both.

Show both configuration blocks.

H. User generates successfully.

Persist the results and make them visible in Training Videos / Question Bank.

I. Generation fails.

Show a useful error and allow retry without re-uploading the document.

==================================================
18. DO NOT BREAK EXISTING FUNCTIONALITY
==================================================

Before modifying anything, inspect the existing codebase and understand the current architecture.

Do not rewrite working backend logic unnecessarily.

Do not remove existing Question Bank approval/rejection functionality.

Do not remove Training Video review functionality.

Do not change Test Management unless required for compatibility.

Do not break the existing sidebar/navigation.

Do not introduce mock data.

Do not hardcode generated results.

Do not create fake success states.

==================================================
19. IMPLEMENTATION APPROACH
==================================================

First inspect:

- frontend structure
- Create Content components
- document upload API
- document database/schema
- video generation API
- question generation API
- Training Videos page
- Question Bank page
- relevant state management

Then implement the refactor.

Prefer reusable components such as:

<CreateContentPage />
<DocumentUploadSection />
<GenerationSelector />
<VideoGenerationForm />
<QuestionGenerationForm />
<GenerationStatus />

Use the project's existing framework, component library, API patterns, and styling conventions.

Do not introduce unnecessary dependencies.

==================================================
20. FINAL ACCEPTANCE CRITERIA
==================================================

I should be able to do this end-to-end:

1. Open Create Content.
2. Enter document metadata.
3. Upload SUN_7_JUNE.pdf.
4. Wait for processing.
5. See "SUN_7_JUNE.pdf - Processed".
6. Select "Training Video / Script" and/or "Questions".
7. See the relevant configuration forms appear.
8. See SUN_7_JUNE.pdf already selected as the source.
9. Configure generation.
10. Click Generate.
11. See generation progress.
12. See successful generated content.
13. Open Training Videos and see the generated video/script.
14. Open Question Bank and see the generated questions.
15. Refresh the browser.
16. Everything is still persisted.
17. No document needs to be uploaded again.
18. There are no emojis anywhere in the UI.

The final result should feel like a professional enterprise content-generation workflow, not a collection of disconnected AI demo screens.

After implementation, test the complete flow yourself and fix any frontend/backend/API errors you encounter. Do not stop after changing the UI.