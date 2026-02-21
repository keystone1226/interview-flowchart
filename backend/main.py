"""
Interview Flowchart Backend
===========================
FastAPI WebSocket server that:
1. Accepts transcript chunks from the web app
2. Processes them with Claude to extract/update a flowchart
3. Broadcasts the updated flowchart to all clients in the same session
   (web app preview + FigJam plugin)
"""

import os
import uuid
from typing import Dict, Set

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

# In-memory session store:  session_id -> { transcript, flowchart }
sessions: Dict[str, Dict] = {}
# Active WebSocket connections per session
connections: Dict[str, Set[WebSocket]] = {}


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

                # Acknowledge that we're processing
                await websocket.send_json({"type": "processing"})

                # Ask Claude to extract/update the flowchart
                updated = await extract_flowchart(
                    sessions[session_id]["transcript"],
                    sessions[session_id]["flowchart"],
                )
                sessions[session_id]["flowchart"] = updated

                # Broadcast to all clients in this session
                await _broadcast(session_id, {"type": "flowchart_update", "data": updated})

            elif msg_type == "clear":
                sessions[session_id]["transcript"] = []
                sessions[session_id]["flowchart"] = {"nodes": [], "edges": []}
                await _broadcast(
                    session_id,
                    {"type": "flowchart_update", "data": sessions[session_id]["flowchart"]},
                )

    except WebSocketDisconnect:
        connections[session_id].discard(websocket)


async def _broadcast(session_id: str, message: dict):
    """Send a message to all WebSocket clients in a session."""
    dead: Set[WebSocket] = set()
    for conn in list(connections.get(session_id, [])):
        try:
            await conn.send_json(message)
        except Exception:
            dead.add(conn)
    connections[session_id] -= dead
