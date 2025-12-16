from fastapi import FastAPI, APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone
from collections import defaultdict
import traceback
import time
from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

app = FastAPI()
api_router = APIRouter(prefix="/api")

# In-memory storage
tasks_db: Dict[str, Dict[str, Dict]] = {
    "Work": {},
    "Personal": {},
    "Ideas": {}
}
activity_log: List[Dict] = []
undo_cache: List[Dict] = []
api_metrics = {
    "total_requests": 0,
    "error_count": 0,
    "response_times": []
}
structured_logs: List[Dict] = []

# Error codes
ERROR_CODES = {
    "TASK_NOT_FOUND": "E001",
    "BOARD_NOT_FOUND": "E002",
    "VALIDATION_ERROR": "E003",
    "AI_GENERATION_ERROR": "E004",
    "INTERNAL_ERROR": "E005"
}

# Models
class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str = ""
    status: str = "TODO"
    priority: str = "MEDIUM"
    category: str = ""
    color: str = "#FF6B6B"
    board: str = "Work"
    createdAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updatedAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    status: Optional[str] = "TODO"
    priority: Optional[str] = "MEDIUM"
    category: Optional[str] = ""
    color: Optional[str] = "#FF6B6B"
    board: Optional[str] = "Work"

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    color: Optional[str] = None

class TaskMove(BaseModel):
    target_board: str

class AIGenerateRequest(BaseModel):
    title: str

class Activity(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str
    action: str
    details: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def log_structured(level: str, message: str, trace_id: str, **kwargs):
    """Add structured log entry"""
    log_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "message": message,
        "traceId": trace_id,
        **kwargs
    }
    structured_logs.append(log_entry)
    # Keep only last 1000 logs
    if len(structured_logs) > 1000:
        structured_logs.pop(0)
    
    # Also log to console
    if level == "ERROR":
        logger.error(f"[{trace_id}] {message}")
    else:
        logger.info(f"[{trace_id}] {message}")

def add_activity(task_id: str, action: str, details: str):
    """Add activity to log"""
    activity = Activity(task_id=task_id, action=action, details=details)
    activity_log.append(activity.model_dump())
    # Keep only last 500 activities
    if len(activity_log) > 500:
        activity_log.pop(0)

# Middleware for logging and metrics
@app.middleware("http")
async def log_requests(request: Request, call_next):
    trace_id = str(uuid.uuid4())[:8]
    start_time = time.time()
    
    api_metrics["total_requests"] += 1
    log_structured("INFO", f"Request received: {request.method} {request.url.path}", trace_id)
    
    try:
        response = await call_next(request)
        duration = time.time() - start_time
        api_metrics["response_times"].append(duration)
        
        # Keep only last 100 response times
        if len(api_metrics["response_times"]) > 100:
            api_metrics["response_times"].pop(0)
        
        log_structured("INFO", f"Request completed: {request.method} {request.url.path} - Status: {response.status_code}", trace_id, duration=duration)
        return response
    except Exception as e:
        api_metrics["error_count"] += 1
        log_structured("ERROR", f"Request failed: {str(e)}", trace_id, error=str(e), stackTrace=traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "code": ERROR_CODES["INTERNAL_ERROR"], "traceId": trace_id}
        )

# Routes
@api_router.get("/")
async def root():
    return {"message": "Task Board API", "version": "1.0.0"}

@api_router.post("/tasks", response_model=Task)
async def create_task(task_input: TaskCreate):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Creating task: {task_input.title}", trace_id)
        
        if task_input.board not in tasks_db:
            log_structured("ERROR", f"Board not found: {task_input.board}", trace_id)
            raise HTTPException(status_code=404, detail={"error": "Board not found", "code": ERROR_CODES["BOARD_NOT_FOUND"]})
        
        task = Task(**task_input.model_dump())
        tasks_db[task.board][task.id] = task.model_dump()
        
        add_activity(task.id, "created", f"Task '{task.title}' created")
        log_structured("INFO", f"Task created successfully: {task.id}", trace_id, task_id=task.id)
        
        return task
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to create task: {str(e)}", trace_id, error=str(e), stackTrace=traceback.format_exc())
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/tasks")
async def get_tasks(board: Optional[str] = None, search: Optional[str] = None, status: Optional[str] = None, priority: Optional[str] = None, category: Optional[str] = None):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Fetching tasks - board: {board}, search: {search}", trace_id)
        
        all_tasks = []
        if board:
            if board not in tasks_db:
                raise HTTPException(status_code=404, detail={"error": "Board not found", "code": ERROR_CODES["BOARD_NOT_FOUND"]})
            all_tasks = list(tasks_db[board].values())
        else:
            for board_tasks in tasks_db.values():
                all_tasks.extend(board_tasks.values())
        
        # Apply filters
        if search:
            search_lower = search.lower()
            all_tasks = [t for t in all_tasks if search_lower in t["title"].lower() or search_lower in t["description"].lower() or search_lower in t["category"].lower()]
        
        if status:
            all_tasks = [t for t in all_tasks if t["status"] == status]
        
        if priority:
            all_tasks = [t for t in all_tasks if t["priority"] == priority]
        
        if category:
            all_tasks = [t for t in all_tasks if t["category"] == category]
        
        return all_tasks
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to fetch tasks: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/tasks/{task_id}")
async def get_task(task_id: str):
    trace_id = str(uuid.uuid4())[:8]
    try:
        for board_tasks in tasks_db.values():
            if task_id in board_tasks:
                return board_tasks[task_id]
        
        raise HTTPException(status_code=404, detail={"error": "Task not found", "code": ERROR_CODES["TASK_NOT_FOUND"]})
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to fetch task: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.put("/tasks/{task_id}")
async def update_task(task_id: str, task_update: TaskUpdate):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Updating task: {task_id}", trace_id)
        
        found_board = None
        for board, board_tasks in tasks_db.items():
            if task_id in board_tasks:
                found_board = board
                break
        
        if not found_board:
            raise HTTPException(status_code=404, detail={"error": "Task not found", "code": ERROR_CODES["TASK_NOT_FOUND"]})
        
        task = tasks_db[found_board][task_id]
        update_data = task_update.model_dump(exclude_unset=True)
        
        # Track status changes
        if "status" in update_data and update_data["status"] != task["status"]:
            add_activity(task_id, "status_changed", f"Status changed from {task['status']} to {update_data['status']}")
        
        task.update(update_data)
        task["updatedAt"] = datetime.now(timezone.utc).isoformat()
        
        add_activity(task_id, "updated", f"Task '{task['title']}' updated")
        log_structured("INFO", f"Task updated successfully: {task_id}", trace_id)
        
        return task
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to update task: {str(e)}", trace_id, error=str(e), stackTrace=traceback.format_exc())
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Deleting task: {task_id}", trace_id)
        
        found_board = None
        for board, board_tasks in tasks_db.items():
            if task_id in board_tasks:
                found_board = board
                break
        
        if not found_board:
            raise HTTPException(status_code=404, detail={"error": "Task not found", "code": ERROR_CODES["TASK_NOT_FOUND"]})
        
        task = tasks_db[found_board].pop(task_id)
        
        # Add to undo cache
        undo_cache.append({
            "type": "task_delete",
            "task": task,
            "board": found_board,
            "timestamp": time.time()
        })
        
        add_activity(task_id, "deleted", f"Task '{task['title']}' deleted")
        log_structured("INFO", f"Task deleted successfully: {task_id}", trace_id)
        
        return {"message": "Task deleted", "task_id": task_id}
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to delete task: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.post("/tasks/{task_id}/move")
async def move_task(task_id: str, move_data: TaskMove):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Moving task {task_id} to {move_data.target_board}", trace_id)
        
        if move_data.target_board not in tasks_db:
            raise HTTPException(status_code=404, detail={"error": "Target board not found", "code": ERROR_CODES["BOARD_NOT_FOUND"]})
        
        found_board = None
        for board, board_tasks in tasks_db.items():
            if task_id in board_tasks:
                found_board = board
                break
        
        if not found_board:
            raise HTTPException(status_code=404, detail={"error": "Task not found", "code": ERROR_CODES["TASK_NOT_FOUND"]})
        
        if found_board == move_data.target_board:
            return tasks_db[found_board][task_id]
        
        task = tasks_db[found_board].pop(task_id)
        task["board"] = move_data.target_board
        task["updatedAt"] = datetime.now(timezone.utc).isoformat()
        tasks_db[move_data.target_board][task_id] = task
        
        add_activity(task_id, "moved", f"Task moved from {found_board} to {move_data.target_board}")
        log_structured("INFO", f"Task moved successfully: {task_id}", trace_id)
        
        return task
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to move task: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.post("/tasks/undo-delete")
async def undo_delete():
    trace_id = str(uuid.uuid4())[:8]
    try:
        # Clean old undo cache items (older than 5 seconds)
        current_time = time.time()
        valid_cache = [item for item in undo_cache if current_time - item["timestamp"] <= 5]
        undo_cache.clear()
        undo_cache.extend(valid_cache)
        
        if not undo_cache:
            raise HTTPException(status_code=404, detail={"error": "No recent deletion to undo", "code": ERROR_CODES["TASK_NOT_FOUND"]})
        
        last_delete = undo_cache.pop()
        if last_delete["type"] == "task_delete":
            task = last_delete["task"]
            board = last_delete["board"]
            tasks_db[board][task["id"]] = task
            add_activity(task["id"], "restored", f"Task '{task['title']}' restored")
            log_structured("INFO", f"Task undo successful: {task['id']}", trace_id)
            return task
        
        raise HTTPException(status_code=404, detail={"error": "Invalid undo operation", "code": ERROR_CODES["INTERNAL_ERROR"]})
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to undo delete: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.post("/boards/{board}/clear")
async def clear_board(board: str):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Clearing board: {board}", trace_id)
        
        if board not in tasks_db:
            raise HTTPException(status_code=404, detail={"error": "Board not found", "code": ERROR_CODES["BOARD_NOT_FOUND"]})
        
        deleted_tasks = list(tasks_db[board].values())
        tasks_db[board].clear()
        
        # Add to undo cache
        undo_cache.append({
            "type": "board_clear",
            "tasks": deleted_tasks,
            "board": board,
            "timestamp": time.time()
        })
        
        log_structured("INFO", f"Board cleared: {board} ({len(deleted_tasks)} tasks)", trace_id)
        return {"message": f"Board '{board}' cleared", "count": len(deleted_tasks)}
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to clear board: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.post("/boards/{board}/undo-clear")
async def undo_clear_board(board: str):
    trace_id = str(uuid.uuid4())[:8]
    try:
        # Clean old undo cache
        current_time = time.time()
        valid_cache = [item for item in undo_cache if current_time - item["timestamp"] <= 5]
        undo_cache.clear()
        undo_cache.extend(valid_cache)
        
        # Find the most recent board clear for this board
        board_clear = None
        for i in range(len(undo_cache) - 1, -1, -1):
            if undo_cache[i]["type"] == "board_clear" and undo_cache[i]["board"] == board:
                board_clear = undo_cache.pop(i)
                break
        
        if not board_clear:
            raise HTTPException(status_code=404, detail={"error": "No recent board clear to undo", "code": ERROR_CODES["TASK_NOT_FOUND"]})
        
        for task in board_clear["tasks"]:
            tasks_db[board][task["id"]] = task
        
        log_structured("INFO", f"Board clear undo successful: {board}", trace_id)
        return {"message": f"Board '{board}' restored", "count": len(board_clear["tasks"])}
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to undo board clear: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.post("/tasks/generate-description")
async def generate_description(request: AIGenerateRequest):
    trace_id = str(uuid.uuid4())[:8]
    try:
        log_structured("INFO", f"Generating AI description for: {request.title}", trace_id)
        
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            raise HTTPException(status_code=500, detail={"error": "API key not configured", "code": ERROR_CODES["AI_GENERATION_ERROR"]})
        
        chat = LlmChat(
            api_key=api_key,
            session_id=trace_id,
            system_message="You are a helpful assistant that generates concise, professional task descriptions based on task titles. Keep descriptions between 1-3 sentences."
        ).with_model("openai", "gpt-4o")
        
        user_message = UserMessage(
            text=f"Generate a concise task description for a task titled: '{request.title}'. Only provide the description text, no additional commentary."
        )
        
        response = await chat.send_message(user_message)
        
        log_structured("INFO", f"AI description generated successfully", trace_id)
        return {"description": response.strip()}
    except HTTPException:
        raise
    except Exception as e:
        log_structured("ERROR", f"Failed to generate description: {str(e)}", trace_id, error=str(e), stackTrace=traceback.format_exc())
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["AI_GENERATION_ERROR"]})

@api_router.get("/tasks/{task_id}/activity")
async def get_task_activity(task_id: str):
    trace_id = str(uuid.uuid4())[:8]
    try:
        task_activities = [a for a in activity_log if a["task_id"] == task_id]
        return task_activities
    except Exception as e:
        log_structured("ERROR", f"Failed to fetch activity: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/analytics")
async def get_analytics():
    trace_id = str(uuid.uuid4())[:8]
    try:
        all_tasks = []
        for board_tasks in tasks_db.values():
            all_tasks.extend(board_tasks.values())
        
        total = len(all_tasks)
        by_status = {"TODO": 0, "IN_PROGRESS": 0, "DONE": 0}
        by_priority = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
        by_category = defaultdict(int)
        by_board = {board: len(tasks) for board, tasks in tasks_db.items()}
        
        for task in all_tasks:
            by_status[task["status"]] = by_status.get(task["status"], 0) + 1
            by_priority[task["priority"]] = by_priority.get(task["priority"], 0) + 1
            if task["category"]:
                by_category[task["category"]] += 1
        
        completion_rate = (by_status["DONE"] / total * 100) if total > 0 else 0
        
        return {
            "total_tasks": total,
            "by_status": by_status,
            "by_priority": by_priority,
            "by_category": dict(by_category),
            "by_board": by_board,
            "completion_rate": round(completion_rate, 1)
        }
    except Exception as e:
        log_structured("ERROR", f"Failed to fetch analytics: {str(e)}", trace_id, error=str(e))
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/logs")
async def get_logs(error_only: bool = False, trace_id: Optional[str] = None):
    try:
        logs = structured_logs.copy()
        
        if error_only:
            logs = [log for log in logs if log["level"] == "ERROR"]
        
        if trace_id:
            logs = [log for log in logs if log["traceId"] == trace_id]
        
        return logs
    except Exception as e:
        logger.error(f"Failed to fetch logs: {str(e)}")
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/metrics")
async def get_metrics():
    try:
        avg_response_time = sum(api_metrics["response_times"]) / len(api_metrics["response_times"]) if api_metrics["response_times"] else 0
        
        return {
            "total_requests": api_metrics["total_requests"],
            "error_count": api_metrics["error_count"],
            "avg_response_time": round(avg_response_time * 1000, 2),  # Convert to ms
            "success_rate": round((1 - api_metrics["error_count"] / max(api_metrics["total_requests"], 1)) * 100, 1)
        }
    except Exception as e:
        logger.error(f"Failed to fetch metrics: {str(e)}")
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

@api_router.get("/export")
async def export_tasks():
    try:
        all_tasks = []
        for board, board_tasks in tasks_db.items():
            all_tasks.extend(board_tasks.values())
        
        return {"tasks": all_tasks, "exported_at": datetime.now(timezone.utc).isoformat()}
    except Exception as e:
        logger.error(f"Failed to export tasks: {str(e)}")
        raise HTTPException(status_code=500, detail={"error": str(e), "code": ERROR_CODES["INTERNAL_ERROR"]})

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)