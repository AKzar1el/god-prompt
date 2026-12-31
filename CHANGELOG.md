# Changelog

All notable changes to GodPrompt will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.0] - 2026-12-31

### Added
- Offline two-condition benchmark previews can require a previously reviewed plan SHA256 and reject changed inputs before printing or saving a plan, without model execution.
- Offline dry-run plans can be saved directly as UTF-8 JSON or Markdown to a new file for review without shell redirection or model execution.
- Offline public benchmark ZIP packing can require all three previously reviewed artifact SHA256 digests, rejecting changed evidence before publishing an archive.
- Offline benchmark plans expose the reference runner's counterbalanced condition batches, task IDs and planned sample counts before model execution.
- Benchmark doctor checks the local Docker Compose plugin and explains missing prerequisites before sandbox setup, without contacting the Docker daemon.
- Offline cross-run comparison reports resource deltas on matched successful samples per condition, with shared observed/missing measurement counts.
- Offline experimental triplet reports compare resource counts on mutually passing pairs for all three arm comparisons, with explicit metric coverage and missing usage.
- Offline profile discovery displays configured message and output-token limits and the summed output-token budget across planned samples, without estimating actual usage or cost.
- Offline review can require exact planned sample identities and explains excluded task pairs and experimental triples.
- A reproducible synthetic review example illustrates expected reports without claiming model performance.

### Fixed
- Bind parsed evidence and archive operations to reviewed fingerprints; bound source, JSON and artifact reads before allocation and stream file digests.
- Preserve compiler output integrity through atomic replacement and reject invalid arguments or conflicting fixture paths.
- Improve benchmark prerequisite diagnostics and reject malformed numeric evidence.

### Changed
- Clarify installation paths, scope and benchmark limitations; remove obsolete project notes.

### Research boundary
- The original reference corpus is intact and the two-condition evaluation remains the default. No live third-arm experiment or performance improvement is claimed.

## [1.1.0] - 2026-11-24

### Added
- Portable Agent Skill layout with synchronized standalone prompt and reference files.
- GodPrompt Bench: reproducible software-engineering fixtures, offline validation, evidence review, redacted public exports, held-out three-arm planning and descriptive matched-triplet reports.
- Opt-in Inspect sample/epoch solver binding with isolated evidence sessions and explicit public criteria. The default two-arm evaluation remains unchanged.

### Fixed
- Strengthened public export staging, rollback, and recursive redaction of nested or repeatedly encoded JSON diagnostics.
- Expanded instruction-authority, verification, and evidence-integrity guards.

### Research boundary
- Experimental comparisons remain opt-in and spend-gated. The offline analysis and preflight tooling do not establish a coding-agent productivity advantage.

### Changed
- Guard against merged task notifications swallowing genuine user turns without promoting untrusted notice text to user authority.
- Restrict delegated control-plane actions against ancestor or peer sessions to exact, explicitly delegated targets and operations.
- Honor user-defined review checkpoints before consequential external effects, preserving drafts until explicit action-specific approval.
- Require live permission/policy and receiving-session authority reconciliation before consequential agent actions after handoffs, turn changes, or delegation.

## [1.0.0] - 2026-03-21

### Added
- **00-THE-SKILL.md** — 248-line core with Three Iron Laws, 6-phase universal protocol, auto-classification for 9 task types
- **01-PROTOCOLS.md** — deep execution guides: BUILD (TDD), DEBUG (root cause + 4-layer defense), REFACTOR, CONTENT (SEO + affiliate), DESIGN (anti-AI-slop), SHIP, ANALYZE, AUTOMATE, PLAN
- **02-GATES.md** — verification checklists per task type, universal gate (5 checks every task), delivery report template
- **03-ANTI-PATTERNS.md** — red flags, rationalization prevention tables, partner signal recognition, test anti-patterns, recovery playbook
- **GodPrompt.md** — 1,145-line single-file payload for quick deployment
- MIT license, contributing guide, changelog

### Design Decisions
- Progressive disclosure: 248-line core always in context, reference files loaded on-demand
- Auto-classification replaces manual skill selection
- Unified protocol phases (classify → understand → plan → execute → verify → deliver) replace per-skill workflows
- Distilled from 30+ individual skills (safe-implementation, systematic-debugging, verification-before-completion, test-driven-development, defense-in-depth, brainstorming, frontend-design, root-cause-tracing, and more)
