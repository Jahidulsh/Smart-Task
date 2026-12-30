<a href="https://jahidulsh.github.io/#smart-task"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/desk-dark.webp"><img src="docs/desk-light.webp" alt="A notebook with a task list, a pencil and a desk bell" width="100%"></picture></a>

# Smart-Task

A task manager web app. Users sign up, plan their tasks and see each task as pending, missed or completed. Admins manage users, tasks and feedback from their own dashboard.

Team university project (CSE-318, System Analysis and Design Lab, BUBT), 2025.

**Team of 4:** Md. Jahidul Islam Shihab, Md. Al Nasir Uddin Siam, Munim Halder, Yeasir Ibna Hasibur Rahman

**My part (Md. Jahidul Islam Shihab):** I worked on the web pages, the Flask backend and the MySQL database.

## Built with

Python, Flask, MySQL, APScheduler, HTML, CSS and JavaScript

## How it works

- Passwords are stored as hashes, and admin pages are protected by a role check.
- A background job checks for due tasks every minute, logs a reminder on the server and marks the task as reminded.
- The database has three linked tables: `users`, `tasks` and `feedback`. Deleting a user also deletes their tasks and feedback.

## Folders

| Path | What is inside |
| :-- | :-- |
| `app.py` | Flask routes, login, admin checks and the reminder job |
| `templates/`, `static/` | Web pages, logo and login video |
| `database/schema.sql` | Creates the `smarttask_db` database |
| `docs/` | Report, proposal, ER diagram, use case diagram and lab tasks |

## Run it on Windows

1. Start MySQL (for example in XAMPP) and import `database/schema.sql`.
2. Install and start the app:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python app.py
```

3. Open http://127.0.0.1:5000. The admin user name is `admin`, with the password you wrote in `.env`.
