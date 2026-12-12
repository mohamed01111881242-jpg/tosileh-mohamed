# Taallam — Arabic Learning Platform MVP

Arabic-first learning marketplace prototype built with FastAPI and SQLite.

## Features
- Student and teacher registration/login with role-based API access.
- Public published-course catalog and course detail pages.
- Teacher course creation, lesson links, and publishing.
- Student enrollment and learning-progress tracking.
- Responsive Arabic RTL interface.

## Run locally
`pip install -r requirements.txt`
`uvicorn app:app --reload`

## Security and deployment notes
- Set a strong random `APP_SECRET` environment variable before deployment.
- Set `DATABASE_PATH` to a persistent disk path before storing real user data.
- The free Render filesystem is ephemeral; SQLite data may be lost after restarts/redeploys unless persistent storage is configured. Free hosting availability and limits can change.
- This is an MVP: payments, password reset, email verification, course moderation, video hosting, quizzes, certificates, and production-grade privacy controls are not implemented yet.
- Only publish lesson media you own or are licensed to distribute. Prefer links from a video host with embedding permission; do not upload copyrighted material without permission.

## Monetization roadmap
1. Start with free courses and manually validate teacher/student demand.
2. Add payment provider integration and platform commission after confirming legal/business requirements.
3. Add teacher subscriptions and premium learner plans only after usage grows.

## Deploy
Create a separate Render service from this repository using the `education-mvp` branch and this branch's `render.yaml`.
