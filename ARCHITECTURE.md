# StudyMate AI — System Architecture & Database Schema

## 1. High-Level Architecture

StudyMate AI is built as a full-stack, modular web application with strict separation between frontend presentation, server-side business logic, document/RAG processing, persistent relational storage, and external AI/academic APIs.

### Stack
- **Backend API & Server**: Python 3.14, Starlette (ASGI), Uvicorn, Pydantic v2
- **Database**: SQLite (`storage/studymate.db`) with foreign-key enforcement, WAL mode, and user-level isolation (designed with UUID/integer keys and repository boundaries compatible with PostgreSQL/Supabase migration)
- **File Storage**: User-isolated filesystem storage (`storage/uploads/<user_id>/`, `storage/wallpapers/<user_id>/`, `storage/audio/<user_id>/`) with magic-byte verification and path traversal guards
- **PDF & RAG Engine**: `pypdf` for page-accurate extraction + sentence-aware overlapping chunking + subject-scoped hybrid retrieval (TF-IDF/cosine similarity + optional FAISS / embedding model) returning exact document IDs, filenames, and page numbers
- **AI Gateway (`backend/ai_service.py`)**: Server-side-only integration supporting:
  - Google Gemini (`google-genai` SDK) for text generation, structured JSON, Vision (`Ask with Image`), and embeddings
  - OpenAI / OpenAI-compatible HTTP APIs (`httpx`) for text, Vision, and TTS (`tts-1`)
  - Configurable Video Generation service webhook/API (Runway/Replicate/HeyGen/Veo-compatible REST adapter)
  - Strict honesty policy: if no API key is configured, endpoints return structured `503` / `ai_configured: false` status rather than fabricating AI responses
- **Academic Discovery (`backend/research_service.py`)**: Live server-side search proxy to OpenAlex and arXiv APIs
- **Frontend**: Modern modular ES-module Single Page Application (`frontend/`) with custom CSS design system, 10 StudyVerse themes, Web Audio API ambient sound synthesizer, SVG Interactive Diagram Studio, 3D Flashcards, and customizable dashboard

---

## 2. Database Schema (SQLite)

### Authentication & Preferences
- `users`: `id`, `email` (unique), `full_name`, `password_hash`, `salt`, `university`, `major`, `year_of_study`, `avatar_color`, `xp`, `level`, `streak_days`, `last_study_date`, `daily_goal_minutes`, `created_at`
- `sessions`: `id`, `user_id` -> `users(id)`, `token_hash`, `expires_at`, `created_at`
- `password_resets`: `id`, `user_id` -> `users(id)`, `reset_code_hash`, `expires_at`, `used`, `created_at`
- `user_preferences`: `user_id` (PK -> `users(id)`), `theme_id`, `color_mode`, `accent_color`, `font_family`, `button_style`, `card_style`, `sidebar_style`, `wallpaper_url`, `bg_brightness`, `bg_blur`, `dashboard_layout_json`, `study_room_theme`, `updated_at`
- `user_integrations`: `user_id` (PK -> `users(id)`), `ai_provider`, `text_model`, `vision_model`, `tts_provider`, `video_provider`, `encrypted_keys_json`, `updated_at`

### My Library & RAG
- `folders`: `id`, `user_id`, `parent_id` -> `folders(id)`, `name`, `description`, `color`, `icon`, `is_subject_root`, `created_at`, `updated_at`
- `documents`: `id`, `user_id`, `folder_id` -> `folders(id)`, `title`, `original_filename`, `storage_path`, `file_size`, `page_count`, `tags_json`, `description`, `extracted_text_status`, `created_at`, `updated_at`
- `document_chunks`: `id`, `user_id`, `document_id` -> `documents(id)`, `folder_id`, `page_number`, `chunk_index`, `content`, `embedding_json`, `created_at`

### AI Studio & Generated Learning Materials (Subject-Scoped)
- `notes`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `note_type` (`smart_notes`, `summary_short`, `summary_detailed`, `summary_chapter`, `concepts`, `exam_answers`, `custom`), `content_markdown`, `definitions_json`, `examples_json`, `mindmap_json`, `created_at`, `updated_at`
- `flashcard_decks`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `description`, `created_at`
- `flashcards`: `id`, `deck_id` -> `flashcard_decks(id)`, `user_id`, `question`, `answer`, `difficulty` (`easy`, `medium`, `difficult`), `hint`, `ease_factor`, `interval_days`, `repetitions`, `next_review_at`, `last_rating`, `mistake_count`, `created_at`
- `quizzes`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `difficulty`, `is_mock_exam`, `questions_json`, `created_at`
- `quiz_attempts`: `id`, `quiz_id` -> `quizzes(id)`, `user_id`, `answers_json`, `score`, `total_questions`, `percentage`, `weak_topics_json`, `completed_at`
- `study_videos`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `duration_minutes` (2/5/10), `script_json`, `subtitles_vtt`, `external_job_id`, `external_video_url`, `status`, `created_at`
- `audio_notes`: `id`, `user_id`, `folder_id`, `note_id`, `title`, `source_text`, `audio_path`, `tts_engine`, `created_at`

### AI Tutor & Vision
- `tutor_sessions`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `mode` (`chat`, `teach_chapter`), `chapter_state_json`, `created_at`, `updated_at`
- `tutor_messages`: `id`, `session_id` -> `tutor_sessions(id)`, `user_id`, `role` (`user`, `assistant`), `content`, `action_type`, `citations_json`, `knowledge_source` (`document_supported`, `general_knowledge`, `hybrid`), `created_at`
- `vision_queries`: `id`, `user_id`, `folder_id`, `image_path`, `prompt`, `extracted_text`, `analysis_markdown`, `related_citations_json`, `created_at`

### Learning Path, Revision & Exam Prep
- `learning_paths`: `id`, `user_id`, `folder_id`, `document_id`, `title`, `topics_json`, `created_at`, `updated_at`
- `exams`: `id`, `user_id`, `folder_id`, `title`, `exam_date`, `syllabus_chapters_json`, `timetable_json`, `predicted_questions_json`, `created_at`

### Research, Study Together & Gamification
- `research_papers`: `id`, `user_id`, `folder_id`, `external_id`, `source`, `title`, `authors_json`, `year`, `abstract`, `url`, `pdf_url`, `analysis_json`, `created_at`
- `shared_spaces`: `id`, `owner_id` -> `users(id)`, `folder_id`, `note_id`, `share_token` (unique), `title`, `permission` (`view`, `collaborate`), `messages_json`, `created_at`
- `quiz_challenges`: `id`, `creator_id` -> `users(id)`, `quiz_id` -> `quizzes(id)`, `challenge_code` (unique), `title`, `leaderboard_json`, `created_at`
- `study_logs`: `id`, `user_id`, `activity_type`, `minutes`, `xp_earned`, `metadata_json`, `created_at`
- `user_badges`: `id`, `user_id`, `badge_code`, `title`, `description`, `unlocked_at`

