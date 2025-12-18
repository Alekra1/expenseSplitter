-- Initial schema for Expense Splitter Bot

-- Profiles Table
CREATE TABLE IF NOT EXISTS public.profiles (
    id BIGINT PRIMARY KEY, -- Telegram User ID
    username TEXT,
    first_name TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Groups Table
CREATE TABLE IF NOT EXISTS public.groups (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    created_by BIGINT REFERENCES public.profiles(id),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Group Members Table
CREATE TABLE IF NOT EXISTS public.group_members (
    group_id UUID REFERENCES public.groups(id) ON DELETE CASCADE,
    user_id BIGINT REFERENCES public.profiles(id) ON DELETE CASCADE,
    PRIMARY KEY (group_id, user_id)
);

-- Expenses Table
CREATE TABLE IF NOT EXISTS public.expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id UUID REFERENCES public.groups(id) ON DELETE CASCADE,
    description TEXT,
    total_amount NUMERIC NOT NULL,
    payer_id BIGINT REFERENCES public.profiles(id),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Expense Splits Table
CREATE TABLE IF NOT EXISTS public.expense_splits (
    expense_id UUID REFERENCES public.expenses(id) ON DELETE CASCADE,
    user_id BIGINT REFERENCES public.profiles(id) ON DELETE CASCADE,
    amount NUMERIC NOT NULL,
    PRIMARY KEY (expense_id, user_id)
);

-- Enable RLS (Optional, but good practice for Supabase)
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.expense_splits ENABLE ROW LEVEL SECURITY;

-- Simple RLS policies: Allow authenticated access for now, or just leave it for admin access if the bot uses a master key.
-- Since the bot will use the service_role or a dedicated key, we might not need complex RLS for the bot itself.
-- But let's allow service_role to do anything.
CREATE POLICY "Allow all for authenticated users" ON public.profiles FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));
CREATE POLICY "Allow all for authenticated users" ON public.groups FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));
CREATE POLICY "Allow all for authenticated users" ON public.group_members FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));
CREATE POLICY "Allow all for authenticated users" ON public.expenses FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));
CREATE POLICY "Allow all for authenticated users" ON public.expense_splits FOR ALL USING (auth.jwt() ->> 'role' IN ('service_role', 'anon'));

