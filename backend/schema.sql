-- VoiceCloser Supabase schema
-- Run this in your Supabase SQL editor before first deploy.

-- calls table
CREATE TABLE IF NOT EXISTS public.calls (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    language          TEXT NOT NULL DEFAULT 'en',
    consent_given     BOOLEAN NOT NULL DEFAULT FALSE,
    consent_at        TIMESTAMPTZ,
    duration_seconds  DOUBLE PRECISION,
    status            TEXT,
    summary           TEXT,
    requirements      JSONB DEFAULT '[]'::jsonb,
    objections        JSONB DEFAULT '[]'::jsonb,
    next_steps        JSONB DEFAULT '[]'::jsonb,
    recording_url     TEXT
);

-- messages table
CREATE TABLE IF NOT EXISTS public.messages (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    call_id     UUID NOT NULL REFERENCES public.calls(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('bot', 'customer')),
    text        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast call history queries
CREATE INDEX IF NOT EXISTS idx_messages_call_id ON public.messages(call_id);
CREATE INDEX IF NOT EXISTS idx_calls_created_at ON public.calls(created_at DESC);

-- Storage bucket (run via Supabase dashboard or CLI)
-- INSERT INTO storage.buckets (id, name, public) VALUES ('recordings', 'recordings', true);

-- RLS: enable if needed (disable for service key usage)
-- ALTER TABLE public.calls ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
