---
name: db-migrate
description: Run database migrations for this project safely. Use when the user asks to migrate, roll back, or check migration status.
---

1. Run scripts/migrate.sh status to see pending migrations.
2. Back up the target database with scripts/backup.sh before applying.
3. Apply with scripts/migrate.sh up and check the exit code.
4. If it fails, roll back with scripts/migrate.sh down and report the error.
