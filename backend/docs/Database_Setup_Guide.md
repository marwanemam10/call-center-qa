# Database Setup Guide

This guide explains how to set up the PostgreSQL database locally and apply the database migrations using Alembic.

## Prerequisites

Make sure you have PostgreSQL installed

## 1. Create a Virtual Environment

From the project root:

```powershell
python -m venv .venv
```

Activate the virtual environment:

```powershell
.venv\Scripts\activate
```

## 2. Install Backend Dependencies

```bash
pip install -r backend/requirements.txt
```

## 3. Install and Configure PostgreSQL

If PostgreSQL is not installed, download and install it from:

https://www.postgresql.org/download/windows/

During installation, remember the following:

- PostgreSQL port (default: `5432`).
- PostgreSQL username (default: `postgres`).
- Password configured during installation.

Make sure the PostgreSQL service is running.

## 4. Create a Local Database

Open pgAdmin or PostgreSQL SQL Shell (psql).

Create a database named:

```sql
CREATE DATABASE raqeeb_db;
```

## 5. Configure Environment Variables

In the project root, copy `.env.example` to `.env`.

Update the database connection string with your local PostgreSQL credentials.

Example:

```env
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/raqeeb_db
```

Replace `your_password` with the password configured during PostgreSQL installation.

## 6. Apply Database Migrations

Navigate to the backend directory:

```powershell
cd backend
```

Run:

```bash
python -m alembic upgrade head
```

This command applies all existing migrations and creates the required tables, relationships, indexes, and constraints in your local database.

## 7. Verify the Database Setup

Check the current migration version:

```bash
python -m alembic current
```

You can also open pgAdmin and verify that the database contains the expected tables.

---
