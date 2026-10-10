# Vector Animation & Scene Engine 🎬

A modern, deterministic vector animation and scene engine designed for **Life Insurance educational and sales training videos**. Built with **TypeScript**, **React**, **SVG**, **Remotion**, and **Zod**.

> **In the Sales Training Platform**, video-gen-service calls this engine to draw each script's `video.json` (`microservices/video_gen_service/anim_adapter.py`, which runs `npx ts-node scripts/render.ts`). The engine's MP4 is silent. The service then adds the ElevenLabs narration and the lip-synced presenter (see `Video_Gen.md`, "Narration and presenter"). Run `npm install` in this folder once.

---

## 1. Product Context & Philosophy

The engine transforms structured educational lesson JSON into short, engaging, motion-graphic training videos for **life insurance advisors and salespeople**.

Instead of PowerPoint-style bullet points or arbitrary raw SVG editors, the engine implements a **strictly constrained educational animation vocabulary**:
- **Visual Storytelling:** Characters, families, homes, risks, and shields remain visually continuous.
- **Financial Calculations:** Animated mathematical breakdowns (Income × Dependency - Assets = Protection Gap).
- **Educational Charts & Comparisons:** Animated bars, donuts, timelines, and side-by-side policy matrices.
- **Cinematic Camera Movement:** Eased zooms, pans, and focus transitions.
- **Non-Linear Transitions:** Smooth continuity between scenes rather than slide cuts.

### The Core Design Principle: Constrained DSL
The LLM that generates these lessons **never produces raw SVG or arbitrary code**. It specifies **abstract educational intent**:
```json
{
  "type": "metric",
  "value": 1200000,
  "prefix": "₹",
  "label": "Annual Income",
  "position": "center"
}
```
The engine determines exact pixel coordinates, typography, responsive anchors, animations, and render properties.

---

## 2. Pipeline Architecture

```text
Animation JSON
      ↓
Schema Validation (Zod)
      ↓
Semantic & Business Validator
      ↓
Scene Compiler (Position resolution & Layer sorting)
      ↓
Continuous Timeline & Camera Controller
      ↓
SVG / Vector Scene Graph
      ↓
Remotion Compositor
      ↓
Final MP4
```

---

## 3. Quick Start

### Installation
```bash
cd scratch/vector-anim-engine
npm install
```

### Local Preview (Interactive Studio)
Launch the Remotion Studio preview:
```bash
npm run dev
# or
npx ts-node scripts/render.ts examples/why-life-insurance.json --preview
```

### Render Video to MP4
Render any example JSON to `output/<name>.mp4`:
```bash
npm run render examples/why-life-insurance.json
# or with debug overlays:
npm run render examples/protection-gap.json --debug
```

### Run Validation Checks
Validate all example projects against the schema and business rules:
```bash
npm run validate
```

### Run Automated Tests
```bash
npm test
```

---

## 4. Visual Layer Architecture

Every scene renders on a strict multi-layer stack:

```text
Layer 0 — Background (Solid color, gradient, or thematic backdrop)
Layer 1 — Environment (Ground, horizon, subtle geometry)
Layer 2 — Main Objects (Family, Advisor, Home, Shield, Car)
Layer 3 — Diagrams & Visual Primitives (Charts, Calculations, Comparisons)
Layer 4 — Text & Typography (Titles, Metrics, Callouts)
Layer 5 — Highlights & Focus (Box, Glow, Underline emphasis)
Layer 6 — Effects (Progressive draws, particles)
Layer 7 — Avatar Placeholder (Reserved compositing layer for talking 2D AI avatar)
```

---

## 5. Component Library

### Basic Primitives
- `text`: Hierarchical typography (`title`, `subtitle`, `body`, `caption`, `label`, `highlight`)
- `shape`: Vector rectangles, circles, lines, and custom styled arrows
- `arrow`: Semantic anchored connecting arrows with progressive draw animation
- `icon`: Built-in vector icons (`shield_01`, `money_01`, `risk_01`, `house_01`, `document_01`, `coin_01`, etc.)
- `illustration`: Stylized silhouette assets (`family_01`, `advisor_01`, `family_father`)

### Educational & Financial Primitives
- `metric`: Prominent financial figures formatted in Indian currency (`₹10L`, `₹1.5Cr`)
- `calculation`: Step-by-step arithmetic equations for dependency, assets, and liabilities
- `comparison`: Side-by-side policy attribute comparison cards with check/cross badges
- `callout`: Insight and quote containers (`info`, `warning`, `success`, `danger`)
- `question`: Interactive sales dialogue with revealable answer
- `chart`: Animated `bar`, `donut`, `line`, `progress`, and `comparison` charts
- `timeline`: Life events and policy milestone nodes
- `process`: Step-by-step claims or sales conversation flow
- `highlight`: Target-tracking bounding box, underline, or glow highlight

### Insurance-Specific Visual Primitives
- `customer`: Client profile cards with demographic silhouettes
- `policy`: Policy card badges for Term, Whole Life, Endowment, and ULIP
- `shield`: Protection status with covered / uncovered states
- `money`: Formatted capital values
- `financialGap`: Multi-segment stacked representation of income vs liabilities vs gap

---

## 6. Animation Primitives

Animations are composable and deterministic:
- `fadeIn` / `fadeOut`: Smooth opacity transitions
- `move`: Spatial translation between semantic anchors
- `scale`: Proportional sizing with spring easing
- `pulse`: Heartbeat emphasis animation
- `shake`: Attention-getting shake for risk or objection emphasis
- `counter`: Smooth numeric progression (e.g. ₹0 → ₹1,00,00,000)
- `draw`: Stroke dashoffset vector reveal for paths and arrows
- `cameraZoom`: Cinematic camera focal zoom
- `cameraPan`: Smooth spatial camera panning across semantic regions

Supported easings: `linear`, `easeIn`, `easeOut`, `easeInOut`, `spring`, `smooth`.

---

## 7. Ready-to-Use Educational Examples

The `examples/` directory contains complete training modules:

1. **`examples/why-life-insurance.json`**
   - Multi-scene narrative: Family breadwinner dependency → Unexpected risk event → Financial gap → Term Insurance solution.
2. **`examples/protection-gap.json`**
   - Step-by-step financial need analysis calculation (Income × 10 Years - Savings + Loans = ₹1.3Cr Gap).
3. **`examples/policy-comparison.json`**
   - Animated matrix comparing Term Insurance, Whole Life, and Endowment policies.
4. **`examples/customer-scenario.json`**
   - Consultation simulation for Raj Sharma (age 35, 2 kids, ₹12L income, ₹30L home loan).
5. **`examples/objection-handling.json`**
   - Overcoming *"Insurance is too expensive"* by reframing cost as ₹35/day against ₹1Cr catastrophe risk.

---

## 8. Machine-Readable Catalog for Future LLMs

To facilitate future LLM integration (e.g., converting PDF courseware or sales scripts into animation specs), the engine exports complete machine-readable catalogs:

```typescript
import { getCatalogForLLM } from './src/catalog'

console.log(getCatalogForLLM())
```

This output provides the LLM with exact component types, animation actions, asset identifiers, and validation boundaries.
