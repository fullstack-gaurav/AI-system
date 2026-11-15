CREATE TABLE IF NOT EXISTS user_login (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status VARCHAR(255) NOT NULL DEFAULT 'active' CHECK (
        status IN ('active', 'non-active')),
    role VARCHAR(255) NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS agent_session (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    session_id VARCHAR(32) UNIQUE NOT NULL,
    request_type VARCHAR(32) NOT NULL CHECK (
        request_type IN ('queued', 'started', 'completed' ,'cancelled')
    ),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agent_conversation (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    conversation_id VARCHAR(32) UNIQUE NOT NULL,
    request_type VARCHAR(32) NOT NULL CHECK (
        request_type IN ('question', 'answer')
    ),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agent_run (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    conversation_id VARCHAR(32) NOT NULL,
    run_id VARCHAR(32) UNIQUE NOT NULL,
    request_type VARCHAR(32) NOT NULL DEFAULT 'agent_call',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agent_checkpoint (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    session_id VARCHAR(32) NOT NULL,
    conversation_id VARCHAR(32) NOT NULL,
    run_id VARCHAR(32) NOT NULL,
    checkpoint_id VARCHAR(32) UNIQUE NOT NULL,
    request_type VARCHAR(32) NOT NULL DEFAULT 'agent_call',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);


-- CREATE TABLE IF NOT EXISTS agentrun_checkpoints (
--     run_id INTEGER NOT NULL,
--     seq INTEGER NOT NULL,
--     phase VARCHAR(32) NOT NULL,
--     checkpoint JSONB NOT NULL,
--     created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
--     PRIMARY KEY (run_id, seq)
-- );


CREATE INDEX IF NOT EXISTS user_login_user_id_idx
    ON user_login (user_id);

CREATE INDEX IF NOT EXISTS agent_session_session_id_idx
    ON agent_session (session_id);

CREATE INDEX IF NOT EXISTS agent_conversation_conversation_id_idx
    ON agent_conversation (conversation_id);
