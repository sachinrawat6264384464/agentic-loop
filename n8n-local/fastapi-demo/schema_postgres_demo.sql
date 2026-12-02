-- Run ONLY after creating/choosing a dedicated demo database on PostgreSQL (port 5433)
-- Never run against production or unrelated databases without confirming first.

CREATE TABLE IF NOT EXISTS demo_users (
    user_id UUID PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    role VARCHAR(40) NOT NULL DEFAULT 'learner',
    company VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Verification query for n8n Postgres node (after confirming DB & table exist):
SELECT user_id, full_name, email, role, company, created_at
FROM demo_users
ORDER BY created_at DESC
LIMIT 10;
