# StudyMate AI

**Your entire study world, organized in one place.**

StudyMate AI is a full-stack educational platform combining a subject-wise PDF digital library, RAG-powered AI Tutor, Vision Screenshot AI, Interactive Scientific Diagram Studio, AI PDF Transformation Studio (Smart Notes, Summaries, Flashcards, Quizzes, Study Videos, Audio Notes, Mind Maps), Spaced Repetition Revision Centre, Exam Preparation, Research Paper Explorer, Study Together collaborative spaces, Gamification, and the StudyVerse customization & Study Room studio.

## Running StudyMate AI Locally

1. Ensure Python 3.11+ is installed (dependencies in `requirements.txt`).
2. Copy `.env.example` to `.env` and optionally add your server-side API keys:
   - `GEMINI_API_KEY` (Google Gemini for text, Vision, and structured JSON)
   - `OPENAI_API_KEY` (OpenAI / compatible alternative + Neural TTS `tts-1`)
   - `VIDEO_PROVIDER`, `VIDEO_API_URL`, `VIDEO_API_KEY` (optional external video renderer)
   *(You can also configure encrypted keys inside the app under **Settings -> AI Integrations**.)*
3. Start the server:
   ```bash
   python run.py
   ```
4. Open `http://127.0.0.1:8000` in your browser.

## Running Tests

```bash
python -m pytest tests/ -v
```

