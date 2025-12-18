-- Migration to add participants support

CREATE TABLE IF NOT EXISTS public.participants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id UUID REFERENCES public.groups(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    user_id BIGINT REFERENCES public.profiles(id), -- Optional, for binding to Telegram users
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Enable RLS for participants
ALTER TABLE public.participants ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Allow all for authenticated users" ON public.participants FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));

-- Update EXPENSES table to reference participants instead of profiles
-- First, clear existing expenses as they are incompatible with the new flow (OR migrate them if needed, but for dev we'll clear)
TRUNCATE public.expenses CASCADE;
TRUNCATE public.expense_splits CASCADE;

ALTER TABLE public.expenses ADD COLUMN participant_id UUID REFERENCES public.participants(id) ON DELETE CASCADE;
ALTER TABLE public.expenses DROP COLUMN payer_id;
