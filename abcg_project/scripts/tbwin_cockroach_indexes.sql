-- CockroachDB / PostgreSQL Indexes for Real-Time Step 8 TB-WIN Lookup
-- Run after importing tables into CockroachDB Cloud (Free 10 GB) or PostgreSQL.

-- 1. Beneficiary Registration lookups (2.43 crore rows)
CREATE INDEX IF NOT EXISTS idx_tbwin_reg_ben_ref_id
    ON tbwin_beneficiary_registration_prod_latest (beneficiary_reference_id);

CREATE INDEX IF NOT EXISTS idx_tbwin_reg_ben_id
    ON tbwin_beneficiary_registration_prod_latest (beneficiary_id);

CREATE INDEX IF NOT EXISTS idx_tbwin_reg_mobile
    ON tbwin_beneficiary_registration_prod_latest (ben_mobile_number);

CREATE INDEX IF NOT EXISTS idx_tbwin_reg_pincode
    ON tbwin_beneficiary_registration_prod_latest (pincode);

CREATE INDEX IF NOT EXISTS idx_tbwin_reg_lower_name
    ON tbwin_beneficiary_registration_prod_latest ((LOWER(first_name)), (LOWER(last_name)));

CREATE INDEX IF NOT EXISTS idx_tbwin_reg_pincode_lower_first
    ON tbwin_beneficiary_registration_prod_latest (pincode, (LOWER(first_name)));

-- 2. Vaccination table join (1.14 crore rows)
CREATE INDEX IF NOT EXISTS idx_tbwin_vacc_ben_ref_id
    ON tbwin_vaccination_prod (beneficiary_reference_id);

-- 3. Cold chain / facility name join (37,267 rows)
CREATE INDEX IF NOT EXISTS idx_m_cold_chain_site_id
    ON m_cold_chain_point (site_id);
