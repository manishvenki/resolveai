# Contributing to ResolveAI

Thank you for contributing to ResolveAI. This repository follows a clean monorepo architecture separating frontend (`apps/web`), backend (`apps/api`), shared contracts (`packages/shared`), and documentation (`docs/`).

## Branching & Commit Guidelines

- `main` is the primary integration branch and must remain buildable and tested at all times.
- Create feature branches from `main` using descriptive names (e.g., `feat/voice-pipeline`, `fix/cors-headers`, `docs/api-contracts`).
- Write clear, concise commit messages using Conventional Commits where practical:
  - `feat(api): add health endpoint and lifespan management`
  - `feat(web): build enterprise design system primitives`
  - `docs: document MongoDB PyMongo Async architecture`
  - `chore(ci): configure GitHub Actions workflow`

## Code Quality Standards

- **Frontend (`apps/web`)**: TypeScript strict mode, zero unused variables, accessible semantic HTML, responsive layouts, and clean React 19 component boundaries.
- **Backend (`apps/api`)**: Python 3.13+, Pydantic v2 models, type annotations checked with `mypy`, formatting/linting with `ruff`, and automated tests with `pytest`.
- **Security**: Never commit `.env` files, API keys, tokens, or personal data. Run `scripts/check-secrets.ps1` before pushing.

## Pre-Submission Checklist

1. Frontend typecheck and production build succeed (`npm run build --workspace=apps/web`).
2. Backend lint, typecheck, and pytest suite pass (`ruff`, `mypy`, `pytest`).
3. No `.env` or secret material is staged in Git (`git status`).
4. Documentation is updated if configuration, endpoints, or architecture changed.
