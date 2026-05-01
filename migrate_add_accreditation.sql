-- Add accreditation columns to producers table
ALTER TABLE producers
  ADD COLUMN IF NOT EXISTS is_organic         BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS fsai_cert_path     TEXT,
  ADD COLUMN IF NOT EXISTS organic_cert_path  TEXT;
