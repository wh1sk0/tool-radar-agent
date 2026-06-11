-- Tool Radar Agent -- Supabase Schema
-- Run this in the Supabase SQL editor to set up your database.

-- Enable pgvector for semantic search
create extension if not exists vector;

-- Main vendors/tools table
create table if not exists vendors (
  id                     uuid default gen_random_uuid() primary key,
  title                  text not null,
  vendor_name            text,
  tool_name              text,
  category               text,                        -- TTS, voice cloning, music gen, audio production, ad tech, etc.
  source                 text not null,
  source_url             text not null unique,
  date_published         date,
  date_ingested          timestamptz default now(),

  -- What's new
  what_changed           text,
  capabilities           text[],

  -- SR relevance
  sr_relevance_score     integer check (sr_relevance_score between 1 and 5),
  sr_angle               text,

  -- Recommendation
  recommendation         text check (recommendation in ('integrate', 'evaluate', 'watch', 'ignore')),
  recommendation_rationale text,

  -- Maturity and pricing
  maturity               text check (maturity in ('research', 'beta', 'production', 'enterprise', 'unknown')),
  pricing_model          text check (pricing_model in ('free', 'freemium', 'subscription', 'usage-based', 'enterprise', 'unknown')),

  -- Financial health
  funding_stage          text check (funding_stage in ('bootstrapped', 'pre-seed', 'seed', 'series-a', 'series-b', 'series-c+', 'public', 'acquired', 'unknown')),
  total_funding_known    text,                        -- e.g. "$20M" or "unknown"
  last_funding_date      text,                        -- YYYY-MM or "unknown"
  key_investors          text[],
  viability_score        integer check (viability_score between 1 and 5),  -- 5 = stable/well-funded
  vendor_risk            text check (vendor_risk in ('low', 'medium', 'high', 'unknown')),
  vendor_risk_rationale  text,

  tags                   text[],
  embedding              vector(1536),               -- populated in Phase 2
  raw_content            text
);

-- Indexes
create index if not exists vendors_date_idx          on vendors (date_ingested desc);
create index if not exists vendors_relevance_idx     on vendors (sr_relevance_score desc);
create index if not exists vendors_category_idx      on vendors (category);
create index if not exists vendors_recommendation_idx on vendors (recommendation);
create index if not exists vendors_risk_idx          on vendors (vendor_risk);
create index if not exists vendors_vendor_idx        on vendors (vendor_name);

-- Vector index -- only enable once you have 1000+ rows
-- create index vendors_embedding_idx on vendors
--   using ivfflat (embedding vector_cosine_ops) with (lists = 100);

-- Note: the watchlist used to live in this database but was migrated to a
-- Google Sheet (`Tool Radar -- Watchlist`) so non-technical contributors
-- can edit it. See README "Watchlist Sheet" section. The Supabase
-- `watchlist` table was dropped after the migration.
