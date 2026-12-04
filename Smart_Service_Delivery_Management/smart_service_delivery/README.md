# Smart Service Delivery Management

A simple web application (Python Flask + SQLite) to manage service requests from submission to completion.

## Features
- **Customer**: register, log in, raise service requests (category, priority), track status, rate completed work
- **Admin**: dashboard with statistics and average rating, view/filter all requests, assign or reassign staff, add staff accounts
- **Staff**: see assigned jobs with customer contact, update status (Assigned / In Progress / Completed)
- Role-based access control, hashed passwords, SQLite database created automatically

## Setup
```bash
cd smart_service_delivery
python -m venv venv
# Windows: venv\Scripts\activate      Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Default login
| Role  | Username | Password |
|-------|----------|----------|
| Admin | admin    | admin123 |

Customers self-register. Staff accounts are created by the admin under **Staff**.

## Typical workflow
1. Customer registers and submits a request
2. Admin logs in, opens **All Requests**, assigns a staff member
3. Staff logs in, updates status as work progresses
4. Customer sees updates and submits a rating once Completed

## Project structure
```
smart_service_delivery/
├── app.py            # routes, database, auth
├── requirements.txt
├── static/style.css
└── templates/        # HTML pages (Jinja2)
```

## Ideas for extension
Email/SMS notifications, file attachments, SLA/due dates, reports export, REST API.
