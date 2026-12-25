# Smart-Task

A task manager web app. Users log in, plan their tasks and get a reminder when a task is due. Admins manage users, tasks and feedback on their own dashboard.

University project for CSE-318, made in a team of 4.

## Built with

Python, Flask, MySQL, APScheduler, HTML, CSS and JavaScript

## How to run

1. Install the packages: `pip install flask flask-mysqldb apscheduler`
2. Start MySQL (for example with XAMPP) and import `MySQL.db`. It is a SQL script that creates the `smarttask_db` database.
3. Check the MySQL user name and password at the top of `app.py`.
4. Run `python app.py` and open http://127.0.0.1:5000

The project report, use case diagram and ER diagram are also in this repository.