# School Management Mobile App (Python)

A mobile-first web app with four portals: **Admin, Teacher, Parent and Student**.
It needs only Python 3.10 or newer. No extra packages.

## Online hosting

See `DEPLOY.md`.

## Run it on your computer

1. Install Python from https://www.python.org (tick "Add Python to PATH").
2. Unzip the folder and double-click `start.bat` (or run `python app.py`).
3. On the computer open http://localhost:8000
4. On a phone connected to the same WiFi, open the address printed in the black window,
   then use the browser menu > **Add to Home screen**.
   If Windows asks about the firewall, allow access on **Private networks**.

`preview.html` is an offline demo: open it in any browser to see the screens. It does not save data.

## Demo logins

| Portal  | Username | Password   |
|---------|----------|------------|
| Admin   | admin    | admin123   |
| Teacher | teacher1 | teacher123 |
| Parent  | parent1  | parent123  |
| Student | ali      | student123 |

The demo parent has six children (ali, bilal, hamza, usman, ayesha, fatima).

## Before real use

* Start with no sample data: delete the `data` folder, then run `python app.py --empty`.
  Only the `admin` account is created. **Change its password immediately** (Account page).
* Order: Staff page (add classes, then teachers), then Students page (admit students and parents).
* On your own computer the app uses plain HTTP, which is fine only on a trusted WiFi.
  For use over the internet, follow `DEPLOY.md` (HTTPS).
* Back up `data/school.db` regularly.

## What each portal does

* **Admin:** admit / edit / delete students, link brothers and sisters to one parent, add teachers
  and classes, reset passwords, monthly fees, WhatsApp fee reminders, holiday and function announcements.
* **Teacher:** assignments, homework, projects, auto-marked quizzes, grading, attendance, results,
  student records (only for assigned classes).
* **Parent:** all own children, search by name or class, attendance, results, work, fees, announcements.
* **Student:** see and submit work, take quizzes, attendance, results, fees, announcements.

## WhatsApp

The "Send fee message" button opens WhatsApp with the message already written; you press **Send**.
Fully automatic sending needs the paid WhatsApp Business API.
The country code is set in `web.py` (`COUNTRY_CODE = "92"`). The school name is there too (`SCHOOL_NAME`).

## Announcements

They appear at the top of every page when a user opens or refreshes the app.
There are no phone push notifications. The News page also has a WhatsApp button for each parent.

## Files

| File | Purpose |
|------|---------|
| app.py | Server |
| views.py | All portal pages |
| web.py | Routing, design, settings |
| db.py | Database and sample data |
| test_app.py | Tests (`python -m unittest`) |
| make_preview.py | Rebuilds preview.html |
