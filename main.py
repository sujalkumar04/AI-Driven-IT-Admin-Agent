from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

app = FastAPI(title="IT Admin Panel")
templates = Jinja2Templates(directory="templates")

# ---------------------------------------------------------------------------
# In-memory storage
# ---------------------------------------------------------------------------
users_db: list[dict] = [
    {"name": "Alice Johnson", "email": "alice@example.com"},
    {"name": "Bob Smith", "email": "bob@example.com"},
]

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def root():
    """Redirect root to login page."""
    return RedirectResponse(url="/login")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render the login form."""
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login", response_class=HTMLResponse)
async def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    """Handle login form submission (no real auth — always succeeds)."""
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Render the dashboard page."""
    return templates.TemplateResponse("dashboard.html", {"request": request})


@app.get("/users", response_class=HTMLResponse)
async def list_users(request: Request):
    """Show all users from in-memory storage."""
    return templates.TemplateResponse("users.html", {"request": request, "users": users_db})


@app.get("/create-user", response_class=HTMLResponse)
async def create_user_form(request: Request):
    """Render the create-user form."""
    return templates.TemplateResponse("create_user.html", {"request": request})


@app.post("/create-user", response_class=HTMLResponse)
async def create_user_submit(request: Request, name: str = Form(...), email: str = Form(...)):
    """Handle create-user form submission."""
    users_db.append({"name": name, "email": email})
    return templates.TemplateResponse(
        "create_user.html",
        {"request": request, "message": "User created successfully"},
    )


@app.get("/reset-password", response_class=HTMLResponse)
async def reset_password_form(request: Request):
    """Render the reset-password form."""
    return templates.TemplateResponse("reset_password.html", {"request": request})


@app.post("/reset-password", response_class=HTMLResponse)
async def reset_password_submit(request: Request, email: str = Form(...)):
    """Handle reset-password form submission."""
    return templates.TemplateResponse(
        "reset_password.html",
        {"request": request, "message": "Password reset successfully"},
    )
