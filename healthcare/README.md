# Healthcare Agentic RAG – AI-Powered Healthcare Assistant

An AI-powered healthcare assistant that uses Agentic Retrieval-Augmented Generation (RAG) to provide context-aware responses using healthcare knowledge sources and conditional web search.

## Features

- Healthcare document retrieval using semantic search.
- Vector-based retrieval using Qdrant.
- Context-aware response generation using Gemini API.
- Conditional web search fallback using SerpAPI.
- User authentication and chat history management.
- Interactive chat interface.

## Tech Stack

- **Language:** Python
- **Frontend:** React.js
- **Backend:** FastAPI
- **LLM:** Gemini API
- **Vector Database:** Qdrant
- **Database:** MongoDB
- **Web Search:** SerpAPI
- **Containerization:** Docker (if used in this project)

## Project Structure

- `backend/` – Backend APIs and RAG pipeline.
- `frontend/` – React application.
- `documents/` – Healthcare knowledge-base documents (if included locally).

## Environment Setup

1. Clone the repository.
2. Install backend dependencies.
3. Install frontend dependencies.
4. Configure environment variables using `.env.example`.
5. Start MongoDB and Qdrant.
6. Run the backend and frontend applications.

## Disclaimer

This project is intended for educational and informational purposes only. It is not a substitute for professional medical advice, diagnosis, or treatment.