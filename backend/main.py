"""
Interview Flowchart Backend
===========================
FastAPI WebSocket server that:
1. Accepts transcript chunks from the web app
2. Debounces rapid utterances (waits DEBOUNCE_SECS before calling Claude)
3. Processes them with Claude to extract/update a flowchart
4. Broadcasts the updated flowchart to all clients in the same session
   (web app preview + FigJam plugin)
"""

import asyncio
import os
import uuid
from typing import Dict, Optional, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from claude_service import extract_flowchart

app = FastAPI(title="Interview Flowchart API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# How long to wait after the last utterance before calling Claude.
# Batches rapid speech into a single API call.
DEBOUNCE_SECS = 3.0

# In-memory session store:  session_id -> { transcript, flowchart }
sessions: Dict[str, Dict] = {}
# Active WebSocket connections per session
connections: Dict[str, Set[WebSocket]] = {}
# Pending debounce tasks per session
debounce_tasks: Dict[str, Optional[asyncio.Task]] = {}


_WEB_APP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web-app', 'index.html')


@app.get("/app")
async def serve_recording_app():
    """Serve the standalone recording web app (used by FigJam plugin via openExternal)."""
    return FileResponse(_WEB_APP_PATH, media_type='text/html')


@app.get("/session")
async def create_session():
    """Create a new interview session and return its short ID."""
    session_id = str(uuid.uuid4())[:8]
    sessions[session_id] = {
        "transcript": [],
        "flowchart": {"nodes": [], "edges": []},
    }
    connections[session_id] = set()
    debounce_tasks[session_id] = None
    return {"session_id": session_id}


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await websocket.accept()

    # Lazily create session if it doesn't exist (e.g. FigJam plugin joins first)
    if session_id not in sessions:
        sessions[session_id] = {
            "transcript": [],
            "flowchart": {"nodes": [], "edges": []},
        }
    if session_id not in connections:
        connections[session_id] = set()
    if session_id not in debounce_tasks:
        debounce_tasks[session_id] = None

    connections[session_id].add(websocket)

    # Send current flowchart state immediately on connect
    await websocket.send_json(
        {"type": "flowchart_update", "data": sessions[session_id]["flowchart"]}
    )

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "transcript":
                text = data.get("text", "").strip()
                if not text:
                    continue

                role = data.get("role", "interviewee")
                sessions[session_id]["transcript"].append(
                    {"role": role, "text": text}
                )

                # Notify clients we received input
                await _broadcast(session_id, {"type": "processing"})

                # Cancel any existing debounce timer and restart it.
                # Claude is called only after DEBOUNCE_SECS of silence.
                existing = debounce_tasks.get(session_id)
                if existing and not existing.done():
                    existing.cancel()

                debounce_tasks[session_id] = asyncio.create_task(
                    _debounced_update(session_id)
                )

            elif msg_type == "clear":
                # Cancel any pending update
                existing = debounce_tasks.get(session_id)
                if existing and not existing.done():
                    existing.cancel()
                debounce_tasks[session_id] = None

                sessions[session_id]["transcript"] = []
                sessions[session_id]["flowchart"] = {"nodes": [], "edges": []}
                await _broadcast(
                    session_id,
                    {"type": "flowchart_update", "data": sessions[session_id]["flowchart"]},
                )

    except WebSocketDisconnect:
        connections[session_id].discard(websocket)


async def _debounced_update(session_id: str) -> None:
    """Wait DEBOUNCE_SECS then call Claude and broadcast the result."""
    await asyncio.sleep(DEBOUNCE_SECS)

    if session_id not in sessions:
        return

    updated = await extract_flowchart(
        sessions[session_id]["transcript"],
        sessions[session_id]["flowchart"],
    )
    sessions[session_id]["flowchart"] = updated
    await _broadcast(session_id, {"type": "flowchart_update", "data": updated})


async def _broadcast(session_id: str, message: dict):
    """Send a message to all WebSocket clients in a session."""
    dead: Set[WebSocket] = set()
    for conn in list(connections.get(session_id, [])):
        try:
            await conn.send_json(message)
        except Exception:
            dead.add(conn)
    connections[session_id] -= dead
